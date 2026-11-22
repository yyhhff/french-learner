"""v3.2 发音教练路由（TASK-0067）：选句 + 跟读打分。

新端点一律写独立 router（MASTER_PLAN §4 文件边界），不改公共 asr.py。

TASK-0086（P1 修复）：成功评分脱敏落库 pron_score_logs（本模块 init_tables 自建，
不动 db.py 公共区，listen/speaking 先例）。隐私红线（v3.2 口径不变）：
只存三维分/总分/档位与 [{start,end}] 数值对——绝不存音频、转写文本、法语词文本
（timings_json 由纯数值对组成，word 文本字段在提取时丢弃）；
UNSURE / low_confidence（scores=None）不落库。
口语体检（routers/speaking.py）读该表点亮流利度维度。
"""
import json
import math
import re
import urllib.error
import urllib.request

from fastapi import APIRouter, Request, Depends

import db
import gamify
import pron_coach
from common import ApiError, _parse_multipart, current_uid, logger, ok

router = APIRouter()

ASR_SERVICE_URL = __import__("os").environ.get("YAYA_ASR_URL", "http://127.0.0.1:8011").rstrip("/")


# ---------------------------------------------------------------- 脱敏落库（TASK-0086）

def init_tables() -> None:
    """幂等建 pron_score_logs（跟读评分脱敏数值表）；失败不阻断启动（评分端点照常返回）。

    隐私红线：只存数值与 [{start,end}] 数值对，绝无音频/转写/法语词文本字段；
    口语体检（routers/speaking.py）按 user_id 读回该表点亮流利度维度。
    """
    try:
        conn = db.get_conn()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS pron_score_logs (
                    id                INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id           INTEGER NOT NULL DEFAULT 1,
                    content           INTEGER,
                    fluency           INTEGER,
                    stability         INTEGER,
                    overall           INTEGER,
                    band              TEXT,
                    timings_json      TEXT NOT NULL,  -- 纯 [{start,end},…] 数值对，无词文本
                    target_word_count INTEGER,
                    created_at        TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pron_score_logs_user
                    ON pron_score_logs (user_id, created_at);
                """
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 — 评分日志是增益功能，不阻断启动
        logger.warning("pron_score_logs 建表异常（跟读脱敏落库将不可用）：%s", exc)


def _numeric_timings(words: list) -> list[dict]:
    """ASR words → [{start,end}] 纯数值对：只保留两端均可转有限数值的词。

    word 文本 / probability 字段在此丢弃（隐私红线：落库结构不含任何文本）；
    坏时间戳行（缺字段/非数值/nan·inf）直接跳过，不影响评分主流程。
    """
    out: list[dict] = []
    for w in words or []:
        try:
            s, e = float(w.get("start")), float(w.get("end"))
        except (TypeError, ValueError, AttributeError):
            continue
        if math.isfinite(s) and math.isfinite(e):
            out.append({"start": s, "end": e})
    return out


def _log_score(user_id: int, target_text: str, score: dict, timings: list[dict]) -> None:
    """成功评分写一条脱敏日志；失败只告警，绝不影响跟读评分返回。

    调用方保证仅 scores 非 None（UNSURE/low_confidence 不落库）时进入。
    """
    try:
        conn = db.get_conn()
        try:
            scores = score.get("scores") or {}
            conn.execute(
                "INSERT INTO pron_score_logs (user_id, content, fluency, stability, overall, "
                "band, timings_json, target_word_count, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    user_id,
                    scores.get("content"),
                    scores.get("fluency"),
                    scores.get("stability"),
                    score.get("overall"),
                    score.get("band"),
                    json.dumps(timings, ensure_ascii=False),
                    len(pron_coach.normalize_words(target_text)),
                    db.now_iso(),
                ),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:  # noqa: BLE001 — 落库是增益功能，评分照常返回
        logger.warning("pron_score_logs 写入失败（评分照常返回）：%s", exc)


@router.get("/api/pron-coach/sentences")
async def proncoach_sentences(
    level: str | None = None,
    focus: str | None = None,
    exclude: str | None = None,
    uid: int = Depends(current_uid),
):
    """按等级/发音难点选一句；exclude 为逗号分隔的已练 id。

    词卡池从 db.list_cards() 运行时注入；失败降级为空列表不影响选句。
    """
    exclude_ids = [x.strip() for x in (exclude or "").split(",") if x.strip()]
    try:
        cards = db.list_cards(user_id=uid)
    except Exception as exc:  # noqa: BLE001 - 词卡池是补充池，失败不阻断
        cards = []
    sentence = pron_coach.select_sentence(
        level=level, focus_tag=focus, exclude_ids=exclude_ids, cards=cards
    )
    return ok({
        "sentence": sentence,
        "tags_meta": {
            "y_vs_u": "/y/ 与 /u/（tu/tout）", "nasal": "鼻化元音（temps/vin）",
            "r": "小舌音 r（rue/très）", "elision": "省音（j'aime/l'école）",
            "liaison": "连诵（les amis）",
        },
    })


@router.get("/api/pron-coach/focus-tags")
async def proncoach_focus_tags():
    """返回难点标签元数据（前端筛选器用）。"""
    return ok({
        "tags": [
            {"key": "y_vs_u", "label": "u / ou 辨析"},
            {"key": "nasal", "label": "鼻化元音"},
            {"key": "r", "label": "小舌音 r"},
            {"key": "elision", "label": "省音"},
            {"key": "liaison", "label": "连诵"},
        ]
    })


@router.post("/api/pron-coach/evaluate")
async def proncoach_evaluate(request: Request, uid: int = Depends(current_uid)):
    """跟读打分：音频 → ASR（word_ts=1 词级时间戳）→ 三维评分 → 中文反馈。

    multipart 字段：
      file          音频（必填）
      target_text   目标法语句（必填）
      sentence_id   句 id（可选，用于中文反馈）
      level/focus   句子等级/标签（可选，透传不用于评分）
    """
    content_type = request.headers.get("content-type", "")
    body = await request.body()
    audio, filename, audio_ct = _parse_multipart(body, content_type)
    if not audio:
        raise ApiError(40001, 400, "空音频文件")

    def field(name: str) -> str:
        m = re.search(
            r'name="' + re.escape(name) + r'"\r\n\r\n([^\r\n]*)',
            body.decode("utf-8", "ignore"),
        )
        return m.group(1).strip() if m else ""

    target_text = field("target_text")
    if not target_text:
        raise ApiError(40001, 400, "缺少 target_text")
    sentence_id = field("sentence_id")

    # 目标句中文：从难点库/语料池按 id 查（仅用于反馈，非评分输入）
    sentence_cn = ""
    focus_word = ""
    for s in pron_coach._load_focus_pool() + pron_coach._load_texts_pool():
        if s["id"] == sentence_id:
            sentence_cn = s.get("cn", "")
            focus_word = s.get("focus_word", "")
            break

    # 转发到 ASR 服务，强制 word_ts=1（独立链路，绝不进聊天流）
    boundary = "----yayaPronCoachBoundary"

    def part(name: str, value: str) -> bytes:
        return (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n"
        ).encode("utf-8")

    forward = b"".join([
        part("language", "fr"),
        part("hints", target_text[:200]),   # 目标句作热词，提升近音识别
        part("context", ""),
        part("word_ts", "1"),
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {audio_ct or 'application/octet-stream'}\r\n\r\n".encode("utf-8"),
        audio,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ])
    req = urllib.request.Request(
        ASR_SERVICE_URL + "/transcribe",
        data=forward,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            asr = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ApiError(50001, 500, f"语音转写失败（ASR {exc.code}）")
    except Exception as exc:  # noqa: BLE001
        raise ApiError(40001, 400, "本地语音服务未启动，跟读先跳过～")

    if not asr.get("ok"):
        raise ApiError(50001, 500, asr.get("error", "转写失败"))

    score = pron_coach.score_pronunciation(
        target_text=target_text,
        words=asr.get("words") or [],
        low_confidence=bool(asr.get("low_confidence", False)),
    )
    sentence_meta = {"cn": sentence_cn, "focus_word": focus_word} if sentence_id else None
    feedback = pron_coach.build_feedback(score, sentence_meta)

    # TASK-0086：成功评分脱敏落库（UNSURE/low_confidence → scores=None 不落库）。
    # init_tables 幂等兜底（参照 speaking_report 先例）：启动钩子失败时数据不静默丢失。
    if score.get("scores") is not None:
        init_tables()
        _log_score(uid, target_text, score, _numeric_timings(asr.get("words")))

    # TASK-0070 v3.0：跟读 +5xp（只记 band 不记文本/音频，隐私红线不变）
    gamify.award("shadow", 5, detail=str(score.get("band", "")), user_id=uid)

    return ok({
        "band": score["band"],
        "scores": score["scores"],
        "overall": score["overall"],
        "hit_words": score["hit_words"],
        "missing_words": score["missing_words"],
        "feedback": feedback,
        "elapsed": asr.get("elapsed"),
        "low_confidence": bool(asr.get("low_confidence", False)),
    })
