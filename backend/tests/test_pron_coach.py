"""TASK-0067 v3.2 发音教练单测：词级对齐三维评分 + 选句器 + 路线 B 占位。

运行：cd backend && python -m unittest tests.test_pron_coach -v
零新增依赖（unittest 标准库）。
"""
import json
import unittest
from pathlib import Path

import pron_coach as pc

INPUT_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "input"


def words_from(tokens, gap=0.25, dur=0.2):
    """构造词级时间戳序列。"""
    out = []
    for i, w in enumerate(tokens):
        out.append({
            "word": w,
            "start": round(i * gap, 3),
            "end": round(i * gap + dur, 3),
            "probability": 0.95,
        })
    return out


class TestScoring(unittest.TestCase):
    TARGET = "Je vais au magasin"

    def test_good_all_hit(self):
        r = pc.score_pronunciation(self.TARGET, words_from(["je", "vais", "au", "magasin"]))
        self.assertEqual(r["band"], "good")
        self.assertEqual(r["scores"]["content"], 100)
        self.assertEqual(r["missing_words"], [])

    def test_mid_missing_one(self):
        r = pc.score_pronunciation(self.TARGET, words_from(["je", "vais", "magasin"]))
        self.assertEqual(r["band"], "mid")
        self.assertIn("au", r["missing_words"])

    def test_poor_mostly_wrong(self):
        r = pc.score_pronunciation(self.TARGET, words_from(["je", "va", "maison"]))
        self.assertEqual(r["band"], "poor")
        self.assertGreaterEqual(r["scores"]["content"], 0)

    def test_three_bands_distinct(self):
        good = pc.score_pronunciation(self.TARGET, words_from(["je", "vais", "au", "magasin"]))["overall"]
        mid = pc.score_pronunciation(self.TARGET, words_from(["je", "vais", "magasin"]))["overall"]
        poor = pc.score_pronunciation(self.TARGET, words_from(["je", "va", "maison"]))["overall"]
        self.assertGreater(good, mid)
        self.assertGreater(mid, poor)

    def test_low_confidence_unsure(self):
        r = pc.score_pronunciation(self.TARGET, words_from(["je", "vais", "au", "magasin"]), low_confidence=True)
        self.assertEqual(r["band"], "UNSURE")
        self.assertIsNone(r["overall"])
        self.assertIsNone(r["scores"])

    def test_empty_is_unsure(self):
        r = pc.score_pronunciation(self.TARGET, [])
        self.assertEqual(r["band"], "UNSURE")
        self.assertEqual(r["reason"], "empty_text")

    def test_no_timestamps_neutral_dims(self):
        r = pc.score_pronunciation(self.TARGET, [{"word": w} for w in ["je", "vais", "au", "magasin"]])
        self.assertEqual(r["scores"]["fluency"], 60)
        self.assertEqual(r["scores"]["stability"], 60)

    def test_normalize_accents_and_apostrophe(self):
        self.assertEqual(pc.normalize_words("J'aime l'école !"), ["jaime", "lecole"])
        self.assertEqual(pc.normalize_words("Ça va très bien"), ["ca", "va", "tres", "bien"])

    def test_align_lcs(self):
        a = pc.align_words(["je", "vais", "au"], ["je", "va", "au"])
        self.assertEqual(a["matched"], 2)
        self.assertEqual(a["missing"], ["vais"])


class TestCalibration0085(unittest.TestCase):
    """TASK-0085 阈值校准（2026-11-21 标准 TTS 基线实测）行为用例。

    校准依据见 pron_coach.py 模块 docstring：舒适带 90–260 / 停顿 gap>0.5s /
    稳定度剔首末词 CV×40 / 撇号词合并。用例语义不变：仍逐维验证单一因素。
    """

    @staticmethod
    def _words_custom(tokens, dur, gaps):
        """按词长 dur（统一）与词间隙序列 gaps 构造词级时间戳（末词后无间隙）。"""
        t = 0.0
        out = []
        for i, w in enumerate(tokens):
            out.append({
                "word": w,
                "start": round(t, 3),
                "end": round(t + dur, 3),
                "probability": 0.95,
            })
            t += dur + (gaps[i] if i < len(gaps) else 0.0)
        return out

    def test_speed_upper_band_260(self):
        # words_from 网格 4 词 span 0.95s → wpm≈253：旧上界 160 判过快（罚 15），
        # 新带内（<260）0 罚 → fluency 100
        r = pc.score_pronunciation("Je vais au magasin", words_from(["je", "vais", "au", "magasin"]))
        self.assertEqual(r["timing"]["wpm"], 253)
        self.assertEqual(r["scores"]["fluency"], 100)

    def test_speed_above_260_penalised(self):
        # 8 词 span 1.15s → wpm≈417 → (417-260)/6=26 罚 → fluency 74；词间隙 0.05s 无停顿
        r = pc.score_pronunciation(
            "Je vais au magasin ce matin tres vite",
            words_from(["je", "vais", "au", "magasin", "ce", "matin", "tres", "vite"], gap=0.15, dur=0.1))
        self.assertEqual(r["timing"]["wpm"], 417)
        self.assertEqual(r["timing"]["pauses"], 0)
        self.assertEqual(r["scores"]["fluency"], 74)

    def test_pause_threshold_05(self):
        # gap 0.4s 不计停顿（旧阈值 0.35 会计）；稳定语速 wpm=120 带内 → fluency 100
        r = pc.score_pronunciation(
            "Je vais au magasin",
            self._words_custom(["je", "vais", "au", "magasin"], 0.2, [0.4, 0.4, 0.4]))
        self.assertEqual(r["timing"]["pauses"], 0)
        self.assertEqual(r["scores"]["fluency"], 100)
        # gap 0.55s 计一次停顿（扣 12）；wpm≈155 仍带内 → fluency 88
        r2 = pc.score_pronunciation(
            "Je vais au magasin",
            self._words_custom(["je", "vais", "au", "magasin"], 0.2, [0.55, 0.1, 0.1]))
        self.assertEqual(r2["timing"]["pauses"], 1)
        self.assertEqual(r2["scores"]["fluency"], 88)

    def test_stability_excludes_first_last(self):
        # 首末词被 ASR 边界拉爆（2.0s），中间词均匀 0.3s：剔首末后 CV=0 → 100；
        # 旧口径（全词 CV×60）会得 CV≈1.35 → 稳定度≈19，边界噪声绑架整句评分
        w = self._words_custom(["je", "vais", "au", "magasin", "bien"], 0.3, [0.1, 0.1, 0.1, 0.1])
        w[0]["end"] = w[0]["start"] + 2.0
        w[4]["end"] = w[4]["start"] + 2.0
        r2 = pc.score_pronunciation("Je vais au magasin bien", w)
        self.assertEqual(r2["scores"]["stability"], 100)

    def test_stability_middle_lt2_neutral_50(self):
        # 3 词 → 中间词仅 1 个 → 中性 50（不参与 CV 计算）
        r = pc.score_pronunciation("Je vais au", words_from(["je", "vais", "au"]))
        self.assertEqual(r["scores"]["stability"], 50)

    def test_apostrophe_merge_sil(self):
        # ASR 把 s'il 拆成 s + il 两个 token：合并预处理后应命中 → content 100 无缺失
        r = pc.score_pronunciation("S'il vous plaît", words_from(["s", "il", "vous", "plait"]))
        self.assertEqual(r["scores"]["content"], 100)
        self.assertEqual(r["missing_words"], [])
        # 已合并单 token 的正常路径不受影响
        r2 = pc.score_pronunciation("S'il vous plaît", words_from(["s'il", "vous", "plait"]))
        self.assertEqual(r2["scores"]["content"], 100)

    def test_merge_elision_tokens_helper(self):
        vocab = {"sil", "vous", "plait"}
        self.assertEqual(
            pc._merge_elision_tokens(["s", "il", "vous", "plait"], vocab),
            ["sil", "vous", "plait"])
        # 最长命中优先：3 token 拼接（aujourd'hui → aujourdhui）
        self.assertEqual(
            pc._merge_elision_tokens(["au", "jour", "dhui"], {"aujourdhui"}),
            ["aujourdhui"])
        # 拼接不命中目标词表 → 原样保留（不误伤正常序列）
        self.assertEqual(
            pc._merge_elision_tokens(["je", "vais", "au"], {"je", "vais", "au"}),
            ["je", "vais", "au"])
        self.assertEqual(pc._merge_elision_tokens([], vocab), [])
        self.assertEqual(pc._merge_elision_tokens(["s", "il"], set()), ["s", "il"])


class TestGopPlaceholder(unittest.TestCase):
    def test_gop_not_implemented(self):
        r = pc.score_gop()
        self.assertFalse(r["implemented"])
        self.assertEqual(r["band"], "UNSURE")


class TestSelector(unittest.TestCase):
    def test_focus_pool_100_valid(self):
        pool = pc._load_focus_pool()
        self.assertEqual(len(pool), 100)
        valid = {"y_vs_u", "nasal", "r", "elision", "liaison"}
        for s in pool:
            self.assertTrue(s["id"] and s["fr"])
            for tag in s["tags"]:
                self.assertIn(tag, valid)

    def test_select_all_focus_tags(self):
        for tag in ("y_vs_u", "nasal", "r", "elision", "liaison"):
            s = pc.select_sentence(focus_tag=tag, seed=7)
            self.assertIsNotNone(s)
            self.assertIn(tag, s["tags"])
            self.assertEqual(s["source"], "focus")

    def test_select_corpus_pool(self):
        s = pc.select_sentence(level="B2", seed=3)
        self.assertIsNotNone(s)
        self.assertIn(s["source"], ("focus", "corpus", "card"))

    def test_exclude_ids(self):
        first = pc.select_sentence(focus_tag="nasal", seed=1)
        second = pc.select_sentence(focus_tag="nasal", exclude_ids=[first["id"]], seed=1)
        self.assertNotEqual(first["id"], second["id"])

    def test_card_pool_dedup(self):
        cards = [{"id": 1, "example": "Je vais au magasin", "meaning": "我去商店",
                  "cefr_level": "A2", "word": "magasin"}]
        pool = pc._card_pool(cards)
        self.assertEqual(len(pool), 1)
        self.assertEqual(pool[0]["source"], "card")


if __name__ == "__main__":
    unittest.main()
