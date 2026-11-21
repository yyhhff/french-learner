"""TASK-0084 标准发音基线测试（TASK-0085 于 2026-11-21 按校准后阈值重校断言）：
TTS 标准音频 → faster-whisper tiny → pron_coach 三维评分。

回答的问题：标准发音喂进评分管线，content / fluency / stability 各得多少分？

数据来源（侦察结论，2026-11-21）：
- 音频：data/cache/content_pipeline/audio/<text_id>/<seq>.mp3（v2.3 内容工厂批量线，
  edge-tts fr-FR-DeniseNeural 标准 1.0x 语速）。
  注意：pron_coach_focus.json 难点句库（f001-f100）没有预生成音频——发音教练页的
  目标句示范音走 /tts 实时合成（同一音色 Denise）。因此本基线选语料库音频代表
  「用户听到的标准发音」，难/中/易各一（A1 4 词 / A2 8 词 / B1 12 词）。
- 语速变体：仓库无 0.75x 预生成音频（MASTER_PLAN 的 0.75/1.0/1.25 是前端
  playbackRate 变速播放，不是独立音频文件；v3.1 的 _v1/_v2 是男声/缩略形变体）。
  本测试用 ffmpeg atempo=0.75 从同一段标准音频本地派生 0.75x 版本（音高不变、
  时长 ×4/3，等价于客户端 0.75x 变速），写进 tempfile 目录，测试结束自动删除，不入库。

ASR 口径：进程内 faster-whisper tiny，逐参数镜像 asr_service/server.py 发音教练路径
（word_ts=1 时：tiny / cpu / int8 / beam_size=2 / vad_filter=True /
condition_on_previous_text=False / temperature=0 / hotwords=目标句 / 默认场景
initial_prompt），词级时间戳 → pron_coach.score_pronunciation 纯函数。
HF_HUB_OFFLINE=1 强制离线（模型已在 HF 缓存，零网络零计费）。

断言口径（TASK-0085 校准后定稿，2026-11-21；不因实测迁就）：
- 锚点：content ≥ 95（撇号合并后 s'il 类词命中，TASK-0084 实测 85 的缺口即撇号漏命中）、
  stability ≥ 75（新口径：剔首末词 CV×40，实测 80–96）、fluency ≥ 90（178–235 wpm 落
  新舒适带 90–260 无语速罚，实测 100），且 wpm 本身落在 90–260 带内。
  若实测不满足 → 测试如实失败，报告给出数据。
- 区分度（TASK-0085 复测口径）：0.75x wpm < 1.0x 且仍落带内（实测 132–179 ≈ 0.75×wpm10，
  其中 medium 132 低于设计预估 164–179，但仍 ≥90 带内）→ 两版语速罚均为 0，
  fluency 差 ≤ 12（至多 1 次停顿噪声）；旧 90–160 带下 1.0x 被罚、0.75x 反落带内的
  「慢读反加分」消除。

运行（须用 ASR venv，faster-whisper 装在 .venv-asr）：
  cd tools/french-learner/backend
  ../.venv-asr/Scripts/python.exe -m unittest tests.test_baseline_audio -v
与 247 单测基线无关，独立运行。
"""
from __future__ import annotations

import json
import math
import os
import shutil
import statistics
import subprocess
import tempfile
import unittest
from pathlib import Path

# 强制离线：tiny 模型已在 HF 缓存（models--Systran--faster-whisper-tiny），零网络请求
os.environ.setdefault("HF_HUB_OFFLINE", "1")

ROOT = Path(__file__).resolve().parent.parent.parent          # tools/french-learner
AUDIO_ROOT = ROOT / "data" / "cache" / "content_pipeline" / "audio"
TEXTS_FILE = ROOT / "data" / "input" / "texts.json"

try:
    import pron_coach as pc
    HAS_PRON_COACH = True
except ImportError:  # noqa: F401 — 非 backend cwd 运行时优雅跳过
    HAS_PRON_COACH = False

try:
    import numpy as np
    from faster_whisper import WhisperModel
    HAS_FASTER_WHISPER = True
except ImportError:  # noqa: F401 — 非 ASR venv 运行时优雅跳过
    HAS_FASTER_WHISPER = False

HAS_FFMPEG = shutil.which("ffmpeg") is not None

# 难/中/易三句（texts.json 语料 + 已缓存标准音频；词数 4 / 8 / 12，等级 A1 / A2 / B1）
CASES = [
    {"case": "easy", "text_id": "inp_a1_005", "seq": 2},
    {"case": "medium", "text_id": "inp_a2_003", "seq": 1},
    {"case": "hard", "text_id": "gen_b1_006", "seq": 3},
]

# 逐字镜像 asr_service/server.py 的默认场景热词（教练路径 context="" → initial_prompt=此串）
SCENE_INITIAL_PROMPT = (
    "Conversation en français dans un café ou à la gare. "
    "Je voudrais un café, un thé bien chaud, s'il vous plaît. "
    "Le train arrive en gare. Bonjour, vous désirez ?"
)


def load_sentence(text_id: str, seq: int) -> str:
    """从 texts.json 按主键取句子原文（目标文本与音频同源，杜绝硬编码漂移）。"""
    data = json.loads(TEXTS_FILE.read_text(encoding="utf-8"))
    for text in data.get("texts", []):
        if text.get("id") == text_id:
            for line in text.get("lines", []):
                if line.get("seq") == seq:
                    fr = (line.get("fr") or "").strip()
                    if fr:
                        return fr
    raise LookupError(f"texts.json 中找不到 {text_id}/{seq}")


def decode_audio_16k(path: Path):
    """镜像 asr_service/server.py decode_with_ffmpeg：任意音频 → 16kHz 单声道 float32。"""
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as wav_tmp:
        wav_path = wav_tmp.name
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(path),
             "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", wav_path],
            check=True, capture_output=True, timeout=60,
        )
        import wave
        with wave.open(wav_path, "rb") as wf:
            raw = wf.readframes(wf.getnframes())
        return np.frombuffer(raw, dtype=np.int16).astype("float32") / 32768.0
    finally:
        try:
            os.unlink(wav_path)
        except OSError:
            pass


_MODEL = None


def get_tiny_model():
    """进程内懒加载 tiny 模型（镜像教练路径：cpu / int8，全测试共享一份）。"""
    global _MODEL
    if _MODEL is None:
        _MODEL = WhisperModel("tiny", device="cpu", compute_type="int8")
    return _MODEL


def transcribe_coach(audio_path: Path, target_text: str) -> dict:
    """镜像 server.py 教练路径转写（word_ts=1），返回词级数组 + 三道门控置信。"""
    model = get_tiny_model()
    audio_array = decode_audio_16k(audio_path)
    segments, info = model.transcribe(
        audio_array,
        language="fr",
        beam_size=2,                       # COACH_BEAM_SIZE
        vad_filter=True,
        condition_on_previous_text=False,
        initial_prompt=SCENE_INITIAL_PROMPT,
        hotwords=target_text[:200],        # 教练路由把目标句作 hints 热词
        temperature=0,
        no_speech_threshold=0.6,
        compression_ratio_threshold=2.4,
        word_timestamps=True,
    )
    segs = list(segments)
    raw_text = "".join(seg.text for seg in segs).strip()
    words = []
    for seg in segs:
        for w in getattr(seg, "words", None) or []:
            words.append({
                "word": getattr(w, "word", "") or "",
                "start": round(float(getattr(w, "start", 0.0) or 0.0), 3),
                "end": round(float(getattr(w, "end", 0.0) or 0.0), 3),
                "probability": round(float(getattr(w, "probability", 0.0) or 0.0), 3),
            })
    # 镜像 server.py compute_confidence 的三道门控（OR）
    if segs:
        avg_logprob = statistics.fmean(s.avg_logprob for s in segs)
        no_speech = statistics.fmean(s.no_speech_prob for s in segs)
        comp_ratio = statistics.fmean(s.compression_ratio for s in segs)
        low_confidence = avg_logprob <= -1.0 or no_speech > 0.6 or comp_ratio > 2.4
    else:
        avg_logprob = no_speech = comp_ratio = None
        low_confidence = True
    return {
        "raw_text": raw_text,
        "words": words,
        "low_confidence": low_confidence,
        "avg_logprob": avg_logprob,
        "no_speech_prob": no_speech,
        "compression_ratio": comp_ratio,
        "duration": info.duration,
    }


def make_tempo_variant(src: Path, out_dir: str, tempo: float) -> Path:
    """ffmpeg atempo 派生语速变体（音高不变），落临时目录不入库。"""
    out = Path(out_dir) / f"{src.stem}_x{int(tempo * 100)}.mp3"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
         "-filter:a", f"atempo={tempo}", "-c:a", "libmp3lame", str(out)],
        check=True, capture_output=True, timeout=60,
    )
    return out


def run_case(case: dict, audio_path: Path, tempo: float = 1.0) -> dict:
    """一条音频 → 转写 → 评分 → 汇总基线数据行。"""
    fr = load_sentence(case["text_id"], case["seq"])
    asr = transcribe_coach(audio_path, fr)
    score = pc.score_pronunciation(fr, asr["words"], low_confidence=asr["low_confidence"])
    timing = score.get("timing") or {}
    try:
        audio_label = str(audio_path.relative_to(ROOT))
    except ValueError:  # 临时语速变体在系统 temp 目录，落库时只记文件名
        audio_label = f"<temp>/{audio_path.name}"
    return {
        "case": case["case"],
        "tempo": tempo,
        "audio": audio_label,
        "target": fr,
        "transcript": asr["raw_text"],
        "low_confidence": asr["low_confidence"],
        "avg_logprob": asr["avg_logprob"],
        "wpm": timing.get("wpm"),
        "pauses": timing.get("pauses"),
        "scores": score.get("scores"),
        "overall": score.get("overall"),
        "band": score.get("band"),
        "missing": score.get("missing_words"),
        "n_words_asr": len(asr["words"]),
    }


def fmt_row(r: dict) -> str:
    s = r["scores"] or {}
    return (
        f"| {r['case']} | x{r['tempo']} | {r['target'][:34]} | {r['transcript'][:34]} "
        f"| {r['wpm']} | {r['pauses']} | {s.get('content')} | {s.get('fluency')} "
        f"| {s.get('stability')} | {r['overall']} | {r['band']} |"
    )


TABLE_HEADER = (
    "| 句 | 语速 | 目标句 | 转写 | wpm | 停顿 | content | fluency | stability"
    " | overall | band |\n"
    "|---|---|---|---|---|---|---|---|---|---|---|"
)


@unittest.skipUnless(HAS_PRON_COACH, "pron_coach 不可导入（须在 backend 目录下运行）")
@unittest.skipUnless(HAS_FASTER_WHISPER, "faster-whisper 不可导入（须用 .venv-asr）")
@unittest.skipUnless(HAS_FFMPEG, "ffmpeg 不在 PATH")
@unittest.skipUnless(
    all((AUDIO_ROOT / c["text_id"] / f"{c['seq']}.mp3").is_file() for c in CASES),
    "标准音频缓存缺失",
)
class TestStandardAudioBaseline(unittest.TestCase):
    """标准 TTS 音频 → ASR → 评分的实测锚点 + 语速区分度。"""

    @classmethod
    def setUpClass(cls):
        get_tiny_model()  # 模型只加载一次

    def test_standard_audio_anchor_scores(self):
        """锚点（TASK-0085 校准）：标准 1.0x 音频 content≥95 / stability≥75 / fluency≥90，
        且 wpm 落新舒适带 90-260（TASK-0084 实测 178-235，旧上界 160 误判过快）。"""
        print("\n[TASK-0085 基线数据表：标准 1.0x 音频]")
        print(TABLE_HEADER)
        for case in CASES:
            with self.subTest(case=case["case"]):
                audio = AUDIO_ROOT / case["text_id"] / f"{case['seq']}.mp3"
                row = run_case(case, audio)
                print(fmt_row(row))
                print(f"    avg_logprob={row['avg_logprob']} "
                      f"low_confidence={row['low_confidence']} "
                      f"missing={row['missing']}")
                if row["band"] == "UNSURE" or row["scores"] is None:
                    self.fail(
                        f"标准音频被判 UNSURE（low_confidence={row['low_confidence']}）——"
                        "低置信门控把标准发音挡在评分之外，属产品发现，须校准"
                    )
                self.assertGreaterEqual(
                    row["scores"]["content"], 95,
                    f"content 锚点未达（撇号合并后标准音频应近全命中）："
                    f"{row['target']} → {row['transcript']}")
                self.assertGreaterEqual(
                    row["scores"]["stability"], 75,
                    f"stability 锚点未达（新口径剔首末 CV×40）：wpm={row['wpm']}")
                self.assertGreaterEqual(
                    row["scores"]["fluency"], 90,
                    f"fluency 锚点未达：wpm={row['wpm']} pauses={row['pauses']}")
                self.assertGreaterEqual(
                    row["wpm"], 90,
                    f"标准 1.0x 语速跌出舒适带下界：wpm={row['wpm']}")
                self.assertLessEqual(
                    row["wpm"], 260,
                    f"标准 1.0x 语速超出舒适带上界 260：wpm={row['wpm']}")

    def test_speed_variant_discrimination(self):
        """区分度（TASK-0085 复测口径）：0.75x wpm 下降且仍落带内 → 两版语速罚均 0，
        fluency 差 ≤12（至多 1 次停顿噪声）——旧 90-160 带下「慢读反加分」消除。"""
        print("\n[TASK-0085 区分度：同句 0.75x vs 1.0x]")
        print(TABLE_HEADER)
        for case in CASES:
            with self.subTest(case=case["case"]):
                audio = AUDIO_ROOT / case["text_id"] / f"{case['seq']}.mp3"
                row10 = run_case(case, audio, tempo=1.0)
                with tempfile.TemporaryDirectory(prefix="yaya_baseline_0084_") as tmp:
                    audio075 = make_tempo_variant(audio, tmp, 0.75)
                    row075 = run_case(case, audio075, tempo=0.75)
                print(fmt_row(row10))
                print(fmt_row(row075))
                if row10["band"] == "UNSURE" or row075["band"] == "UNSURE":
                    self.fail("语速变体出现 UNSURE，锚点前提不成立，先看 test_standard_audio_anchor_scores")
                self.assertLess(
                    row075["wpm"], row10["wpm"],
                    "0.75x 变速未反映到 wpm——atempo 派生或转写环节异常")
                wpm075 = row075["wpm"]
                # 新舒适带 90-260：0.75x 慢读（实测 132-179 ≈ 0.75×wpm10）应仍落带内，无语速罚
                self.assertGreaterEqual(
                    wpm075, 90,
                    "0.75x 语速跌出舒适带下界 90——区分度过头或转写环节异常")
                self.assertLessEqual(
                    wpm075, 260,
                    f"0.75x 语速超出舒适带上界 260：wpm={wpm075}——异常")
                f10 = row10["scores"]["fluency"]
                f075 = row075["scores"]["fluency"]
                self.assertLessEqual(
                    abs(f10 - f075), 12,
                    f"「慢读反加分」未消除：0.75x fluency={f075} vs 1.0x fluency={f10}，"
                    "差异超过 1 次停顿噪声（12 分）——语速带或停顿阈值需复查")


if __name__ == "__main__":
    unittest.main(verbosity=2)
