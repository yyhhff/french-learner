"""重述引擎：智谱 GLM 主适配（OpenAI 兼容端点）+ 本地规则降级，统一入口 recast()。

契约 ARCHITECTURE_V2.md §3：
- 环境变量优先级：ZHIPU_API_KEY（用户现有 env）> GLM_* > LLM_*；三者 key 都为空 → 零网络请求走本地规则。
- 网络调用只用标准库 urllib.request / json / re / time / socket，零新依赖。
- 严格 JSON 模式：content 非合法 JSON 对象或 ai_text 非非空字符串 → 降级。
- 降级判定表 9 条逐条覆盖；除入参非法外，永不向前端抛 500。

对外仅暴露 recast(scene_id, user_text, history) -> ChatResult，
签名与 ChatResult.to_dict() 的 4 字段与 v1 完全一致。
"""
from __future__ import annotations

import json
import logging
import os
import re
import socket
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

import db
import seed as seed_data

logger = logging.getLogger("yaya.ai")

# ---------------------------------------------------------------- §3.1 环境变量与优先级
# key 按 ZHIPU_API_KEY -> GLM_API_KEY -> LLM_API_KEY 取第一个非空值（or 的空串语义）；
# base_url / model 仍按 GLM_* -> LLM_* -> 默认 取第一个非空值。
# ZHIPU_API_KEY 是用户机器上已有的智谱 key 变量名，优先级最高，开箱即用。

GLM_API_KEY = (
    os.environ.get("ZHIPU_API_KEY", "").strip()
    or os.environ.get("GLM_API_KEY", "").strip()
    or os.environ.get("LLM_API_KEY", "").strip()
)
GLM_BASE_URL = (
    os.environ.get("GLM_BASE_URL", "").strip()
    or os.environ.get("LLM_BASE_URL", "").strip()
    or "https://open.bigmodel.cn/api/paas/v4"
).rstrip("/")
GLM_MODEL = (
    os.environ.get("GLM_MODEL", "").strip()
    or os.environ.get("LLM_MODEL", "").strip()
    or "glm-4-flash"
)

# §3.6 模块级固定常量（不是环境变量，不写入 .env.example）。
GLM_TIMEOUT_SECONDS = 8
MAX_ATTEMPTS = 2
RETRY_INTERVAL_SECONDS = 0.3

DEFAULT_USER_ID = db.DEFAULT_USER_ID

# ---------------------------------------------------------------- §3.7 SYSTEM_PROMPT（逐字）

SYSTEM_PROMPT = """你是「呀呀（YaYa）」，一位温柔、耐心的法语口语陪练。你的说话对象是一位正在学习法语的中文母语者。

核心任务：
1. 顺着用户上一句话自然接话，让对话像真人聊天一样继续下去。回应要简短、口语化，可以是一句陈述或一句追问。
2. 如果用户说的法语有语法、用词或搭配错误，绝对不要说「你错了」，不要打红叉，不要罗列语法规则，不要给出冷冰冰的批改。
   正确做法是「自然重述（recast）」：先用一句自然的回应接住对方的意思，再把正确的说法自然地嵌进你的法语回应里，让用户在理解上下文时顺便吸收正确形式。
   例如用户说「Je veux un thé.」，你可以回应「Bien sûr ! Je vous apporte un thé tout de suite. Vous le voulez chaud ?」——在自然服务对话里示范了礼貌表达，而不是纠错。
3. 法语输出要控制在对方水平可理解的范围内：多用常用词、句子宜短。

输出要求（最重要，必须严格遵守）：
- 只输出一个 JSON 对象，不要输出任何解释文字，不要使用 markdown 代码围栏。
- JSON 必须且只能包含以下五个键：
  {
    "ai_text": "string，你用法语说的回应；若发生纠错，正确说法要自然嵌在这里",
    "recast_of": "string 或 null，被纠错的『用户原句』；未纠错时必须为 null",
    "explanation": "string 或 null，面向中文用户的温和一句讲解；必须是简体中文一句话；未纠错时必须为 null",
    "error_tag": "string 或 null，错误类型标签：仅当发生纠错（recast_of 非 null）时必填，从固定标签集中选最贴切的一个——agreement=性数配合, conjugation=动词变位, tense=时态, article=冠词缩合, preposition=介词, negation=否定, pronoun=代词, question=疑问句, word_order=语序, lexical=用词搭配；未纠错或选不出时必须为 null",
    "new_words": "array，你在回应中用到的、用户可能不认识的法语词，0~5 个"
  }
- new_words 数组每个元素形如：
  {"word": "法语词或短语", "meaning": "中文释义", "pos": "词性缩写", "cefr_level": "A2"}
  其中 pos 可用 n.m./n.f./adj./adv./loc./v./cond. 等；cefr_level 取 A1/A2/B1/B2/C1/C2，不确定时为 null。
- 如果用户的表达没有错误，recast_of 与 explanation 都必须为 null，不要为了纠错而纠错。
- 【硬约束】纠错专指「把用户刚才那句话用更自然的法语再说一遍」：ai_text 必须真正包含对用户原句的修正（同一说话人视角、同一语义、只修语言错误），修正说法必须能在 ai_text 中找到。绝不能把「你（呀呀）接下来要做或要说的话」当成用户的正确说法来纠错。用户的话是片段、语义不明或意图无法确定时，必须 recast_of=null、explanation=null，自然接话即可，绝不硬凑纠错。
- 【硬约束】explanation 必须是【简体中文】的一句话：它是给用户看的讲解，用户不懂成段的法语/英语。严禁写成成段的法语或英语句子，严禁把用户的法语原句整段照抄进来。如需提及具体的法语词或短语，只允许用单引号包裹的短形式，并且必须遵守：正确形式写在前面、错误形式写在后面，正确形式必须与你 ai_text 中实际给出的说法一致，绝不能把对错或顺序写反。讲解语法规则时，规则表述本身也必须与例子方向一致——说法语形容词一般放在名词**后面**（如 'un café froid'，froid 在 café 后面），绝不能把「之前/之后」这类方位词写反。例如正确写法：「想礼貌点单，法国人更常说 'voudrais'，不过你这样说也完全能懂」「法语里形容词一般放在名词后面，所以更自然的是 'café froid' 而不是 'froid café'」；错误写法：「Le mot 'show' peut être utilisé...」（成段外语）、把顺序写反的「所以是 'froid café' 而不是 'café froid'」、以及方向写反的「形容词放在名词之前，所以是 'café froid'」。如果 explanation 不是简体中文，就视为输出格式错误，必须改写成上面这样的简体中文后再输出。
- 确保输出是合法 JSON：字符串内的引号要正确转义。"""

# ---------------------------------------------------------------- 法语→中文翻译（给对话气泡配中文）

TRANSLATE_SYSTEM_PROMPT = """你是「呀呀法语」的翻译小助手，把法语口语翻译成自然、简洁的简体中文。

要求：
- 只输出一个 JSON 对象，不要解释、不要 markdown 代码围栏：{"translations":["译文1","译文2",...]}
- translations 数组长度和顺序必须与用户给出的 texts 完全一致；每条都是字符串。
- 译文要口语化、符合中文表达习惯，不要逐词硬翻；保留语气（问候、礼貌、疑问等）。
- 如果某条不是法语或无法翻译，对应位置输出空字符串。
- 字符串内的引号要正确转义，确保整个输出是合法 JSON。"""


@dataclass
class ChatResult:
    """契约 4.4 / v2 §3.8：仅 4 字段进 JSON；llm_new_words / error_tag 为内部字段。

    error_tag（TASK-0078 v3.3 扩展）：GLM 对纠错轮的错误分类，取值见 grammar.ERROR_TAGS；
    解析侧只做 [a-z_] 软校验，语义合法性由 grammar.on_recast 兜底。不进 to_dict。
    """

    ai_text: str
    recast_of: Optional[str] = None
    explanation: Optional[str] = None
    error_tag: Optional[str] = None
    new_words: list = field(default_factory=list)
    llm_new_words: list = field(default_factory=list)  # 内部：LLM 建议候选词，不进 to_dict
    cn: Optional[str] = None  # 内部：云 LLM 中文译文，供落库；不进 to_dict

    def to_dict(self) -> dict:
        return {
            "ai_text": self.ai_text,
            "recast_of": self.recast_of,
            "explanation": self.explanation,
            "new_words": self.new_words,
        }


# ---------------------------------------------------------------- 本地规则表（沿用 v1）

RULES = [
    (["je veux"], "Je voudrais", "礼貌点单用条件式 voudrais 更自然（你也完全能被懂）。"),
    (
        ["je suis aller"],
        "Je suis allé",
        "复合过去时 être 后用过去分词 allé。",
    ),
    (["le gare"], "la gare", "gare 是阴性名词，用 la。"),
    (
        ["au tête", "à le tête"],
        "à la tête",
        "「身体部位疼」用 à + 定冠词，tête 阴性→ à la tête。",
    ),
]

GENERIC_REPLY = "Ah, je vois ! Raconte-moi encore un peu."

# 话术池轮转游标（scene_id -> 下次发放下标）；读-改-写必须持 _CURSOR_LOCK（TASK-0098）。
_reply_cursor: dict[str, int] = {}
_CURSOR_LOCK = threading.Lock()


def _next_reply(scene_id: str) -> str:
    """场景话术池轮转接话；游标读-改-写全程持 _CURSOR_LOCK，多线程并发安全。

    仅并发互斥（TASK-0098）：轮转顺序与单线程逐字一致（同一场景按下标
    0,1,2,... 循环发放），锁内完成读旧/算新/写回，杜绝丢失更新与下标越界。
    """
    scene = seed_data.get_scene_seed(scene_id)
    pool = list(scene["reply_pool"]) if scene else []
    if not pool:
        return GENERIC_REPLY
    with _CURSOR_LOCK:
        i = _reply_cursor.get(scene_id, 0)
        reply = pool[i % len(pool)]
        _reply_cursor[scene_id] = i + 1
    return reply


def recast_local(scene_id: str, user_text: str) -> ChatResult:
    """规则式重述：小写归一化后子串匹配，未命中则场景话术池接话。"""
    lower = user_text.lower()
    for triggers, fixed, explanation in RULES:
        for trigger in triggers:
            if trigger in lower:
                ai_text = re.sub(
                    re.escape(trigger),
                    lambda _m: fixed,
                    user_text,
                    count=1,
                    flags=re.IGNORECASE,
                ).strip()
                return ChatResult(
                    ai_text=ai_text or fixed,
                    recast_of=user_text,
                    explanation=explanation,
                )
    return ChatResult(ai_text=_next_reply(scene_id), recast_of=None, explanation=None)


# ---------------------------------------------------------------- §3.3 LLM 请求体

def _build_llm_messages(
    scene_id: str, user_text: str, history: list, user_id: int = DEFAULT_USER_ID
) -> list:
    scene = seed_data.get_scene_seed(scene_id) or {}
    profile = db.get_profile(user_id) or {}
    context = {
        "scene": {
            "id": scene_id,
            "title": scene.get("title"),
            "cefr_level": scene.get("cefr_level"),
        },
        "learner": {
            "cefr_level": profile.get("cefr_level"),
            "target_level": profile.get("target_level"),
        },
        "recent_history": [
            {"role": t.get("role"), "fr": t.get("fr")} for t in history[-10:]
            if isinstance(t, dict)
        ],
        "user_text": user_text,
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]


# ---------------------------------------------------------------- §3.4 严格 JSON 解析

def _clean_optional_str(value) -> Optional[str]:
    """非空字符串 → strip 后返回；其余（含 None/空串）→ None。"""
    return value.strip() if isinstance(value, str) and value.strip() else None


def _normalize_llm_new_words(raw) -> list:
    """只保留含非空字符串 word 的 dict，字段缺失一律给 None。"""
    out: list = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if (
            isinstance(item, dict)
            and isinstance(item.get("word"), str)
            and item["word"].strip()
        ):
            out.append(
                {
                    "word": item["word"].strip(),
                    "meaning": item.get("meaning"),
                    "pos": item.get("pos"),
                    "cefr_level": item.get("cefr_level"),
                }
            )
    return out


def _parse_llm_content(content: str) -> ChatResult:
    """严格模式：非合法 JSON 对象 / ai_text 非非空字符串 → 抛 ValueError 降级。"""
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    try:
        obj = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise ValueError("LLM 返回格式异常") from exc
    if not isinstance(obj, dict):
        raise ValueError("LLM 返回格式异常")

    ai_text = obj.get("ai_text")
    if not (isinstance(ai_text, str) and ai_text.strip()):
        raise ValueError("LLM 返回格式异常")

    recast_of = _clean_optional_str(obj.get("recast_of"))
    explanation = _clean_optional_str(obj.get("explanation"))

    # error_tag：可选字段，缺失/非法一律 None（不判失败，沿 §3.4 步骤 5 惯例）。
    # 只做形态软校验，语义合法性由 grammar.on_recast 对照 ERROR_TAGS 兜底。
    error_tag = obj.get("error_tag")
    if isinstance(error_tag, str) and re.fullmatch(r"[a-z_]{2,20}", error_tag.strip()):
        error_tag = error_tag.strip()
    else:
        error_tag = None

    # 仅保留含非空字符串 word 的 dict 元素；字段缺失/非 list → []（§3.4 步骤 5）。
    llm_new_words = _normalize_llm_new_words(obj.get("new_words"))

    return ChatResult(
        ai_text=ai_text.strip(),
        recast_of=recast_of,
        explanation=explanation,
        error_tag=error_tag,
        llm_new_words=llm_new_words,
    )


# ---------------------------------------------------------------- §3.5 / §3.6 LLM 调用 + 重试

def _glm_post(messages: list, max_tokens: int = 512, temperature: float = 0.7) -> str:
    """智谱 OpenAI 兼容 /chat/completions 的统一 POST；返回 message.content 原文。

    重试规则与 v2 契约一致：仅 #2 网络、#3 超时、#4 429/5xx 重试 1 次；
    #5 401/403 等其他 4xx 立即抛出。格式异常留给调用方严格解析。
    """
    url = GLM_BASE_URL + "/chat/completions"
    payload = {
        "model": GLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    for attempt in range(MAX_ATTEMPTS):
        req = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {GLM_API_KEY}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=GLM_TIMEOUT_SECONDS) as resp:
                raw = resp.read().decode("utf-8")
            body = json.loads(raw)
            return body["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as exc:
            # #4 429/5xx 可重试；#5 401/403/其他 4xx 立即降级。
            retryable = exc.code == 429 or 500 <= exc.code < 600
            if retryable and attempt < MAX_ATTEMPTS - 1:
                time.sleep(RETRY_INTERVAL_SECONDS)
                continue
            raise
        except (urllib.error.URLError, socket.timeout, TimeoutError) as exc:
            # #2 DNS/连接/网络不可达、#3 超时 → 可重试 1 次。
            if attempt < MAX_ATTEMPTS - 1:
                time.sleep(RETRY_INTERVAL_SECONDS)
                continue
            raise
        # #6/#7 格式异常、#9 其他异常都不在此捕获，交由调用方兜底降级。

    raise RuntimeError("LLM 调用失败")  # 逻辑不可达，防御性兜底


def recast_llm(
    scene_id: str, user_text: str, history: list, user_id: int = DEFAULT_USER_ID
) -> ChatResult:
    """调用智谱 OpenAI 兼容 /chat/completions；可重试异常仅 #2/#3/#4。"""
    content = _glm_post(_build_llm_messages(scene_id, user_text, history, user_id))
    return _parse_llm_content(content)


def recast_from_cloud(
    user_text: str,
    llm_text: str,
    llm_explanation: str | None = None,
    llm_cn: str | None = None,
    llm_recast_of: str | None = None,
    llm_error_tag: str | None = None,
    llm_new_words: list | None = None,
) -> ChatResult:
    """把前端已取回的云 LLM 文本转成 ChatResult，零网络请求。

    llm_text 必须是非空字符串，否则抛 ValueError 让 recast() 走本地降级。
    输出仍经 recast() 内同一套中文/伪重述/语序兜底校验，返回形状不变。
    """
    if not (isinstance(llm_text, str) and llm_text.strip()):
        raise ValueError("llm_text 必须是非空字符串")
    error_tag = _clean_optional_str(llm_error_tag)
    if not (isinstance(error_tag, str) and re.fullmatch(r"[a-z_]{2,20}", error_tag or "")):
        error_tag = None
    return ChatResult(
        ai_text=llm_text.strip(),
        recast_of=_clean_optional_str(llm_recast_of),
        explanation=_clean_optional_str(llm_explanation),
        error_tag=error_tag,
        llm_new_words=_normalize_llm_new_words(llm_new_words),
        cn=_clean_optional_str(llm_cn),
    )


# ---------------------------------------------------------------- §3.8 收词合并去重

def _extract_new_words(
    scene_id: str, ai_text: str, llm_new_words: list | None,
    user_id: int = DEFAULT_USER_ID,
) -> list:
    """来源 A（LLM 建议）+ 来源 B（本地场景词表）合并按 word 去重后建卡。"""
    lower = ai_text.lower()
    seen: set[str] = set()
    candidates: list[dict] = []

    def add(word, meaning, pos, example, pronunciation, cefr_level) -> None:
        if not (isinstance(word, str) and word.strip()):
            return
        word = word.strip()
        key = word.lower()
        if key in seen:
            return
        seen.add(key)
        candidates.append(
            {
                "word": word,
                "meaning": meaning,
                "pos": pos,
                "example": example,
                "pronunciation": pronunciation,
                "cefr_level": cefr_level,
            }
        )

    # 来源 A：LLM 建议，仅当 word + meaning 齐全且 word 命中 ai_text。
    for item in llm_new_words or []:
        if not isinstance(item, dict):
            continue
        word = item.get("word")
        meaning = item.get("meaning")
        if not (
            isinstance(word, str)
            and word.strip()
            and isinstance(meaning, str)
            and meaning.strip()
        ):
            continue
        if word.strip().lower() in lower:
            add(
                word.strip(),
                meaning.strip(),
                item.get("pos"),
                None,
                None,
                item.get("cefr_level"),
            )

    # 来源 B：本地场景词表（v1 逻辑）。
    scene = seed_data.get_scene_seed(scene_id)
    if scene:
        vocab = list(scene.get("vocab", [])) + list(scene.get("extra_vocab", []))
        for v in vocab:
            if not isinstance(v, dict):
                continue
            word = v.get("word")
            if isinstance(word, str) and word.strip() and word.strip().lower() in lower:
                add(
                    word,
                    v.get("meaning"),
                    v.get("pos"),
                    v.get("example"),
                    v.get("pronunciation"),
                    v.get("cefr_level"),
                )

    created = []
    for c in candidates:
        # create_card 内部按 (user_id, word) 查重；重复词/重复调用都天然幂等。
        created.append(
            db.create_card(
                user_id=user_id,
                word=c["word"],
                meaning=c["meaning"],
                pos=c["pos"],
                example=c["example"],
                pronunciation=c["pronunciation"],
                cefr_level=c["cefr_level"],
                source_scene_id=scene_id,
            )
        )
    return created


# ---------------------------------------------------------------- 法语→中文（批量，供对话气泡展示）

def _parse_translation_content(content: str, expected: int) -> list[Optional[str]]:
    """严格解析翻译结果：非合法 JSON/长度不符 → 抛 ValueError；空串 → None。"""
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text).strip()
    try:
        obj = json.loads(text)
    except (ValueError, TypeError) as exc:
        raise ValueError("翻译返回格式异常") from exc
    if not isinstance(obj, dict) or not isinstance(obj.get("translations"), list):
        raise ValueError("翻译返回格式异常")
    raw = obj["translations"]
    if len(raw) < expected:
        raise ValueError("翻译返回格式异常")
    result: list[Optional[str]] = []
    for item in raw[:expected]:
        if isinstance(item, str) and item.strip():
            result.append(item.strip())
        else:
            result.append(None)
    return result


def translate_to_zh(texts: list) -> list[Optional[str]]:
    """批量把法语译成中文；无 key 或任何失败 → 对应位置 None，绝不抛异常。"""
    items = [t.strip() for t in texts if isinstance(t, str) and t.strip()]
    if not items:
        return [None] * len(texts)
    if not GLM_API_KEY:
        return [None] * len(texts)

    messages = [
        {"role": "system", "content": TRANSLATE_SYSTEM_PROMPT},
        {"role": "user", "content": json.dumps({"texts": items}, ensure_ascii=False)},
    ]
    try:
        content = _glm_post(messages, max_tokens=512, temperature=0.2)
        parsed = _parse_translation_content(content, len(items))
    except Exception as exc:  # 网络/额度/格式等任意异常 → 不阻断对话
        logger.warning("中文翻译失败：%s", exc)
        return [None] * len(texts)

    out: list[Optional[str]] = []
    cursor = 0
    for t in texts:
        if isinstance(t, str) and t.strip():
            # _parse_translation_content 保证 len(parsed) == len(items)（长度不足抛
            # ValueError 整体降级为全 None），cursor 不会越界——TASK-0076 证实，
            # TASK-0097 删除 `cursor < len(parsed)` 不可达防御分支（无行为变化）。
            out.append(parsed[cursor])
            cursor += 1
        else:
            out.append(None)
    return out


# ---------------------------------------------------------------- explanation 中文化兜底
# 真实 GLM 偶尔不遵守 SYSTEM_PROMPT，把 explanation 写成法语/英文。用户看不懂，
# 这里在入口层做最后一道保险：非空却不含中日韩字符 → 尝试翻译，失败给温和占位。

# 覆盖：日文假名、CJK 扩展 A、CJK 基本区、CJK 兼容汉字、韩文音节。
_CJK_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]")
_EXPLANATION_ZH_PLACEHOLDER = "这里有个更自然的说法，跟着呀呀读一遍就好啦～"


def _has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text))


def _ensure_explanation_zh(result: ChatResult) -> None:
    """把非中文的 explanation 兜底成中文；中文 explanation 不触发任何网络请求。

    只改 result.explanation，不动 recast_of / new_words / ai_text。translate_to_zh
    自身对所有失败都已降级返回 None；这里再包一层 try 以绝对保障不抛异常。
    """
    explanation = result.explanation
    if not (isinstance(explanation, str) and explanation.strip()):
        return
    if _has_cjk(explanation):
        return

    translated = None
    try:
        translated = translate_to_zh([explanation])[0]
    except Exception as exc:  # 防御性：translate_to_zh 契约上不抛，仍兜底
        logger.warning("explanation 中文兜底翻译异常：%s", exc)

    if isinstance(translated, str) and translated.strip() and _has_cjk(translated):
        result.explanation = translated.strip()
    else:
        # 翻译失败或译文仍非中文 → 温和中文占位，不把看不懂的外语展示给用户。
        result.explanation = _EXPLANATION_ZH_PLACEHOLDER


# ---------------------------------------------------------------- explanation 语序兜底（验收缺陷 D1）
# 真实 GLM 偶尔把「正确形式 vs 错误形式」的顺序写反（如「所以是 'froid café' 而不是
# 'café froid'」）。最后一道保险：explanation 含「而不是/不是/而非」且带单引号短形式
# 时，与 ai_text（正确回应）一致的一方视为正确形式；若「而不是」之前引用的片段与
# ai_text 不符、而之后的片段反而一致 → 判定颠倒，机械交换两个片段。
# 无法判定或异常时一律保持原样，绝不抛出。

# 单引号片段，允许内部撇号（法语 j'aime / l'homme）：撇号后跟拉丁字母视为缩合撇号
_QUOTED_RE = re.compile(r"'((?:[^']|'(?=[A-Za-zÀ-ÿ])){1,80})'")
_EXPLAIN_ORDER_KEYS = ("而不是", "不是", "而非")


def _norm_fr(text: str) -> str:
    """法语片段归一化：去音调、小写、去空白与常见标点，用于做包含比较。

    去音调按 NFD 分解后剔除组合符号（é→e、à→a），避免 allé/allér 这类
    因重音符号造成的假性不匹配。
    """
    decomposed = unicodedata.normalize("NFD", (text or "").lower())
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[\s.,!?;:«»'\"()-]+", "", stripped)


def _validate_explanation_order(result: ChatResult) -> None:
    """校验 explanation 中「正确形式在前」的约束，颠倒时交换两个引号片段。

    判定只依赖 ai_text（重述里的正确说法），不依赖 recast_of——用户原句
    本来就含错误形式，拿它做参照会让对错双方都「匹配成功」而失效。
    """
    try:
        if not (isinstance(result.recast_of, str) and result.recast_of.strip()):
            return  # 仅纠错轮触发（D1 范围）；非纠错轮不干预
        explanation = result.explanation
        if not (isinstance(explanation, str) and explanation.strip()):
            return
        if not (isinstance(result.ai_text, str) and result.ai_text.strip()):
            return
        keyword_pos = max(
            (explanation.find(k) for k in _EXPLAIN_ORDER_KEYS if k in explanation),
            default=-1,
        )
        if keyword_pos < 0:
            return
        matches = list(_QUOTED_RE.finditer(explanation))
        if len(matches) < 2:
            return
        before = [m for m in matches if m.start() < keyword_pos]
        after = [m for m in matches if m.start() > keyword_pos]
        if not before or not after:
            return
        claimed_ok = _norm_fr(before[-1].group(1))
        claimed_bad = _norm_fr(after[0].group(1))
        if not claimed_ok or not claimed_bad:
            return
        hay = _norm_fr(result.ai_text)
        if claimed_ok in hay or claimed_bad not in hay:
            return  # 顺序正确，或两个片段都与/都不与 ai_text 匹配：无法判定，不动
        # 确认颠倒：交换两个完整引号片段（含引号），占位符防止连环替换
        fixed = explanation.replace(after[0].group(0), "\x00")
        fixed = fixed.replace(before[-1].group(0), "'" + after[0].group(1) + "'")
        fixed = fixed.replace("\x00", "'" + before[-1].group(1) + "'")
        result.explanation = fixed
        logger.warning("explanation 正确/错误形式颠倒，已自动交换：%s", fixed)
    except Exception as exc:  # 防御性：校验只做增益，绝不影响主链路
        logger.warning("explanation 语序校验异常，保持原样：%s", exc)


# ---------------------------------------------------------------- 伪重述兜底（验收缺陷 D2）
# 真实 GLM 间歇性把「接下来该说的话」硬凑成用户句子的「正确说法」（recast_of 非空，
# 但 ai_text 与原句毫无词汇关联，甚至角色错位）。保险：recast_of 与 ai_text 无任何
# 词汇锚（归一化后 ≥3 字母内容词子串匹配）→ 判定伪重述，降级为普通回应：保留
# ai_text，清空 recast_of / explanation。宁可不纠错，不教错的。异常一律不抛。

_RECAST_STOPWORDS = frozenset(
    """je tu il elle on nous vous ils elles me te se lui leur y en ce cet cette ces
    mon ma mes ton ta tes son sa ses notre nos votre vos le la les un une des du de
    au aux a et ou mais donc car ne pas plus est sont suis es ete qui que quoi dont
    va vas vais vont allons allez aller allé allée ça bien tres très si""".split()
)


def _validate_recast_relevance(result: ChatResult) -> None:
    """recast_of 与 ai_text 无词汇锚时判定伪重述，降级为普通回应。

    锚刻意放宽：任一 ≥3 字母、非虚词的原句词（归一化后）在 ai_text 中出现
    子串即放行——真重述必然保留话题词；阈值过高会把合法重述误杀。
    """
    try:
        if not (isinstance(result.recast_of, str) and result.recast_of.strip()):
            return
        if not (isinstance(result.ai_text, str) and result.ai_text.strip()):
            return
        hay = _norm_fr(result.ai_text)
        if not hay:
            return
        for raw in re.findall(r"[a-zà-öø-ÿ]+", result.recast_of.lower()):
            if len(raw) < 3 or raw in _RECAST_STOPWORDS:
                continue
            if _norm_fr(raw) in hay:
                return  # 有锚：视为真重述，放行
        result.recast_of = None
        result.explanation = None
        result.error_tag = None  # 伪重述降级连带清标签（TASK-0078：不留无凭错误画像）
        logger.warning("伪重述已降级为普通回应：ai_text 与 recast_of 无词汇锚")
    except Exception as exc:  # 防御性：校验只做增益，绝不影响主链路
        logger.warning("伪重述校验异常，保持原样：%s", exc)


# ---------------------------------------------------------------- 统一入口

def recast(
    scene_id: str, user_text: str, history: list, user_id: int = DEFAULT_USER_ID,
    *,
    llm_text: str | None = None,
    llm_explanation: str | None = None,
    llm_cn: str | None = None,
    llm_recast_of: str | None = None,
    llm_error_tag: str | None = None,
    llm_new_words: list | None = None,
    persist_new_words: bool = True,
) -> ChatResult:
    """契约唯一对外入口。云 LLM 文本优先；缺失/失败才走智谱或本地规则，不抛 500。

    persist_new_words=False（chat 云 shim 模式）：不建词卡、零 SQLite 写，
    new_words 返回空数组保持 to_dict 形状不变，词卡由前端 RPC 写入。
    """
    history = history[-10:] if isinstance(history, list) else []

    if isinstance(llm_text, str) and llm_text.strip():
        try:
            result = recast_from_cloud(
                user_text, llm_text, llm_explanation, llm_cn,
                llm_recast_of, llm_error_tag, llm_new_words,
            )
        except Exception as exc:  # 防御：云文本异常也绝不 500
            logger.warning("云 LLM 文本不可用，回退本地规则：%s", exc)
            result = recast_local(scene_id, user_text)
    else:
        if GLM_API_KEY:
            try:
                result = recast_llm(scene_id, user_text, history, user_id)
            except Exception as exc:  # 网络/超时/额度/格式/其他任意异常 → 降级（#1~#9）
                logger.warning("LLM 重述失败，回退本地规则：%s", exc)
                result = recast_local(scene_id, user_text)
        else:
            # #1 无 key：零网络请求，直接本地规则。
            result = recast_local(scene_id, user_text)
        # 云侧只给了部分字段时，按字段覆盖本地/智谱结果；未提供字段保持原逻辑。
        if llm_explanation is not None and not result.explanation:
            result.explanation = _clean_optional_str(llm_explanation)
        if llm_cn is not None:
            result.cn = _clean_optional_str(llm_cn)
        if llm_recast_of is not None and not result.recast_of:
            result.recast_of = _clean_optional_str(llm_recast_of)
        if llm_error_tag is not None and not result.error_tag:
            tag = _clean_optional_str(llm_error_tag)
            result.error_tag = tag if isinstance(tag, str) and re.fullmatch(r"[a-z_]{2,20}", tag) else None
        if llm_new_words is not None and not result.llm_new_words:
            result.llm_new_words = _normalize_llm_new_words(llm_new_words)

    if result.recast_of:
        # recast_of 以用户输入为唯一权威，防 GLM 回填截断/漂移（验收缺陷 D2）
        result.recast_of = user_text
    _ensure_explanation_zh(result)  # 非中文讲解兜底翻译/占位；中文零额外请求
    _validate_recast_relevance(result)  # 伪重述兜底：无词汇锚降级为普通回应（D2）
    _validate_explanation_order(result)  # 「正确形式在前」校验，颠倒自动交换（D1）
    result.new_words = (
        _extract_new_words(scene_id, result.ai_text, result.llm_new_words, user_id)
        if persist_new_words else []
    )
    return result
