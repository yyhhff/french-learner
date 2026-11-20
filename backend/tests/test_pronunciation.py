"""TASK-0083 夜班 OP-08：pronunciation.py（读音规则数据底座）单测（测试批 4）。

运行（单文件）：cd tools/french-learner/backend && python -m unittest tests.test_pronunciation -v
合并回归：cd tools/french-learner/backend && python -X utf8 -m unittest discover -s tests -t . -p "test_*.py" -v

硬约束（夜班章程 + TASK-0083 红线）：
- data/input/pronunciation_rules.json 只读（仅断言，不写不删）；降级/校验类用例一律
  mock INPUT_FILE 指向 tempfile 临时文件，真实规则库零写入。
- 进程内缓存 _RULES_CACHE 逐用例重置、用后恢复，避免污染同进程其他测试模块。
- 只新增本测试文件，不改产品代码；契约偏差只记录不修。
- 零网络、零 GLM、零新增依赖（unittest 标准库）。

覆盖对照（pronunciation.py 实际签名 → 用例）：
  真实规则库加载结构（TASK-0027 基线 39 条 / 8 分组）  → TestRealRulesFile
  _nonempty_str / _validate_rule 单条校验（缺字段/空 pattern）→ TestNonemptyStr / TestValidateRule
  文件缺失 / 损坏 JSON / 结构非法 → 降级为空不抛异常      → TestLoadRulesDegradation
  单条非法跳过 + 严格投影 + version 键忽略             → TestLoadRulesDegradation / TestStrictProjection
  进程内缓存幂等（不重读文件，list/get 共享）           → TestCacheBehavior
  list_rules 摘要投影 / 分组精确过滤                    → TestListRules
  get_rule 详情查找                                     → TestGetRule

说明：pronunciation.py 无独立"规则匹配函数"（patterns 仅作数据字段透传，拼读匹配
在 pron_coach 车道实现），故本文件测试 patterns 的透传与校验，不测匹配优先级。
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_BACKEND = str(Path(__file__).resolve().parents[1])
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

import pronunciation  # noqa: E402

# TASK-0027 数据底座基线（只读真题库的当前事实；数据资产变更时需连同用例一起评审）
BASELINE_RULE_COUNT = 39
BASELINE_FOCUS_COUNT = 38  # 恰 1 条无 focus 扩展字段
BASELINE_FIRST_ID = "ph_alpha_01"


# ---------------------------------------------------------------- 构造器

def mk_rule(rule_id="ph_ut_01", **overrides):
    """构造一条合法规则（契约 §2.2 全字段 + v1.1 可选 focus/patterns）。"""
    rule = {
        "id": rule_id,
        "group": "基础元音",
        "title": "测试规则",
        "description_zh": "测试描述",
        "examples": [
            {"word_fr": f"mot{i}", "meaning_zh": f"意思{i}", "note_zh": "备注", "phonetic": "/a/"}
            for i in range(1, 5)
        ],
        "audio_text": "audio, texte",
        "shadow_text_fr": "ombre",
        "shadow_mode": "word",
        "tier": "starter",
        "tags": ["测试"],
        "focus": "o",
        "patterns": ["o"],
    }
    rule.update(overrides)
    return rule


class PronTestBase(unittest.TestCase):
    """公共底座：进程内缓存逐用例重置；INPUT_FILE 可重定向到 tempfile。"""

    def setUp(self):
        patcher = mock.patch.object(pronunciation, "_RULES_CACHE", None)
        patcher.start()
        self.addCleanup(patcher.stop)

    def make_tmp(self, prefix="yaya_pron_ut_"):
        tmpdir = tempfile.TemporaryDirectory(prefix=prefix)
        self.addCleanup(tmpdir.cleanup)
        return Path(tmpdir.name)

    def write_rules(self, tmp, payload, name="rules.json"):
        """把 payload 序列化写入临时文件（只写 tmp，绝不碰真实规则库）。"""
        path = tmp / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    def patch_input(self, path):
        patcher = mock.patch.object(pronunciation, "INPUT_FILE", path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def load_from_payload(self, payload):
        """写临时文件 → 重定向 INPUT_FILE → load_rules 的捷径。"""
        tmp = self.make_tmp()
        self.patch_input(self.write_rules(tmp, payload))
        return pronunciation.load_rules()


# ---------------------------------------------------------------- 真实规则库（只读真题库）

class TestRealRulesFile(PronTestBase):
    """真实 pronunciation_rules.json 加载后的结构断言（TASK-0027 数据底座回归护栏）。"""

    def setUp(self):
        super().setUp()
        self.rules = pronunciation.load_rules()

    def test_baseline_count_39(self):
        # 基线：39 条合法规则（数据资产若增删，此数应有意更新而非顺手放过）
        self.assertEqual(len(self.rules), BASELINE_RULE_COUNT)

    def test_all_groups_legal_and_covered(self):
        # 8 个纯分组全部出现，且没有分组外的野值
        self.assertEqual({r["group"] for r in self.rules}, set(pronunciation.GROUPS))

    def test_enum_fields_legal_and_ids_unique(self):
        ids = [r["id"] for r in self.rules]
        self.assertEqual(len(ids), len(set(ids)))  # id 全局唯一
        for r in self.rules:
            self.assertIn(r["tier"], pronunciation.TIERS)
            self.assertIn(r["shadow_mode"], pronunciation.SHADOW_MODES)

    def test_detail_fields_complete_no_extra(self):
        # 详情字段：必填 10 字段全在；出现过的键 ⊆ 契约字段集（绝不多下发）
        required = set(pronunciation.RULE_FIELDS) - set(pronunciation.OPTIONAL_RULE_FIELDS)
        for r in self.rules:
            self.assertTrue(required.issubset(r.keys()))
            self.assertTrue(set(r.keys()).issubset(set(pronunciation.RULE_FIELDS)))

    def test_optional_extension_coverage_baseline(self):
        # v1.1 可选扩展基线：patterns 39/39 全覆盖，focus 38/39
        self.assertEqual(sum(1 for r in self.rules if "patterns" in r), BASELINE_RULE_COUNT)
        self.assertEqual(sum(1 for r in self.rules if "focus" in r), BASELINE_FOCUS_COUNT)
        for r in self.rules:
            self.assertIsInstance(r["patterns"], list)
            self.assertTrue(all(isinstance(p, str) for p in r["patterns"]))

    def test_examples_exactly_4_with_contract_fields(self):
        for r in self.rules:
            self.assertEqual(len(r["examples"]), 4)  # ★裁决①：恰好 4 条
            for ex in r["examples"]:
                self.assertEqual(set(ex.keys()), set(pronunciation.EXAMPLE_FIELDS))
                for value in ex.values():
                    self.assertIsInstance(value, str)
                    self.assertTrue(value.strip())


# ---------------------------------------------------------------- 私有校验函数

class TestNonemptyStr(unittest.TestCase):
    """_nonempty_str：非空字符串判定（strip 后非空）。"""

    def test_cases(self):
        self.assertTrue(pronunciation._nonempty_str("x"))
        self.assertTrue(pronunciation._nonempty_str("  x  "))  # 空白包裹仍算非空
        self.assertFalse(pronunciation._nonempty_str(""))
        self.assertFalse(pronunciation._nonempty_str("   "))
        self.assertFalse(pronunciation._nonempty_str(None))
        self.assertFalse(pronunciation._nonempty_str(5))
        self.assertFalse(pronunciation._nonempty_str(["a"]))


class TestValidateRule(unittest.TestCase):
    """_validate_rule 单条校验：合法返回 None，非法返回跳过原因（契约 §2.2/§4.2）。"""

    def test_valid_rule_passes(self):
        self.assertIsNone(pronunciation._validate_rule(mk_rule(), set()))

    def test_reject_non_dict(self):
        for bad in (None, [], "rule", 42):
            self.assertIsNotNone(pronunciation._validate_rule(bad, set()))

    def test_reject_missing_or_blank_id(self):
        for bad_id in (None, "", "   "):
            rule = mk_rule()
            rule.pop("id", None) if bad_id is None else rule.update(id=bad_id)
            self.assertIsNotNone(pronunciation._validate_rule(rule, set()))

    def test_reject_duplicate_id(self):
        reason = pronunciation._validate_rule(mk_rule("dup"), {"dup"})
        self.assertIsNotNone(reason)
        self.assertIn("id 重复", reason)

    def test_reject_illegal_enum_fields(self):
        self.assertEqual(pronunciation._validate_rule(mk_rule(group="坏分组"), set()), "group 非法")
        self.assertEqual(pronunciation._validate_rule(mk_rule(tier="advanced"), set()), "tier 非法")
        self.assertEqual(pronunciation._validate_rule(mk_rule(shadow_mode="sentence"), set()), "shadow_mode 非法")

    def test_reject_blank_required_text(self):
        # title/description_zh/audio_text/shadow_text_fr 逐字段：缺失与纯空白都拒绝
        for field in ("title", "description_zh", "audio_text", "shadow_text_fr"):
            rule = mk_rule()
            rule.pop(field)
            self.assertIsNotNone(pronunciation._validate_rule(rule, set()), field)
            self.assertIsNotNone(pronunciation._validate_rule(mk_rule(**{field: "  "}), set()), field)

    def test_reject_examples_wrong_count(self):
        # ★裁决①：examples 必须恰好 4 条（0/3/5 都拒绝）
        def exs(n):
            return [{"word_fr": f"mot{i}", "meaning_zh": "意思", "note_zh": "备注", "phonetic": "/a/"}
                    for i in range(n)]
        for n in (0, 3, 5):
            self.assertIsNotNone(
                pronunciation._validate_rule(mk_rule(examples=exs(n)), set()), f"examples={n}")

    def test_reject_example_element_not_dict(self):
        rule = mk_rule()
        rule["examples"][1] = "不是对象"
        self.assertIsNotNone(pronunciation._validate_rule(rule, set()))

    def test_reject_example_missing_or_blank_field(self):
        rule = mk_rule()
        rule["examples"][0].pop("phonetic")
        self.assertIsNotNone(pronunciation._validate_rule(rule, set()))
        rule2 = mk_rule()
        rule2["examples"][2]["meaning_zh"] = ""
        self.assertIsNotNone(pronunciation._validate_rule(rule2, set()))

    def test_reject_tags_illegal(self):
        self.assertIsNotNone(pronunciation._validate_rule(mk_rule(tags="不是列表"), set()))
        self.assertIsNotNone(pronunciation._validate_rule(mk_rule(tags=["ok", ""]), set()))
        self.assertIsNotNone(pronunciation._validate_rule(mk_rule(tags=["ok", 7]), set()))

    def test_focus_optional_but_must_be_nonempty(self):
        # v1.1 可选：缺省/None 都放行；出现则必须非空字符串
        self.assertIsNone(pronunciation._validate_rule(mk_rule(), set()))
        no_focus = mk_rule()
        no_focus.pop("focus")
        self.assertIsNone(pronunciation._validate_rule(no_focus, set()))
        self.assertIsNone(pronunciation._validate_rule(mk_rule(focus=None), set()))
        self.assertIsNotNone(pronunciation._validate_rule(mk_rule(focus=""), set()))
        self.assertIsNotNone(pronunciation._validate_rule(mk_rule(focus="  "), set()))

    def test_patterns_optional_but_validated(self):
        # v1.1 可选：缺省/None 放行；非列表或含空元素拒绝（空 pattern 单测点）
        no_pat = mk_rule()
        no_pat.pop("patterns")
        self.assertIsNone(pronunciation._validate_rule(no_pat, set()))
        self.assertIsNone(pronunciation._validate_rule(mk_rule(patterns=None), set()))
        self.assertIsNone(pronunciation._validate_rule(mk_rule(patterns=["oi", "an"]), set()))
        self.assertIsNotNone(pronunciation._validate_rule(mk_rule(patterns="oi"), set()))
        self.assertIsNotNone(pronunciation._validate_rule(mk_rule(patterns=["oi", ""]), set()))
        self.assertIsNotNone(pronunciation._validate_rule(mk_rule(patterns=[None]), set()))


# ---------------------------------------------------------------- 加载降级（INPUT_FILE → tmp）

class TestLoadRulesDegradation(PronTestBase):
    """文件缺失/损坏/结构非法 → 降级为空表不抛异常；单条非法只跳过该条。"""

    def test_missing_file_degrades_to_empty_with_warning(self):
        tmp = self.make_tmp()
        self.patch_input(tmp / "nope.json")
        with self.assertLogs("yaya.pronunciation", level="WARNING") as logs:
            self.assertEqual(pronunciation.load_rules(), [])
        self.assertTrue(any("不存在" in msg for msg in logs.output))

    def test_broken_json_degrades_to_empty(self):
        tmp = self.make_tmp()
        path = tmp / "broken.json"
        path.write_text('{"rules": [oops', encoding="utf-8")
        self.patch_input(path)
        self.assertEqual(pronunciation.load_rules(), [])

    def test_top_level_list_degrades_to_empty(self):
        # 顶层不是对象（直接给数组）→ rules 字段取不到 → 降级为空
        self.assertEqual(self.load_from_payload([mk_rule()]), [])

    def test_rules_key_missing_degrades_to_empty(self):
        self.assertEqual(self.load_from_payload({"version": "1.1"}), [])

    def test_rules_not_list_degrades_to_empty(self):
        self.assertEqual(self.load_from_payload({"rules": {"id": "x"}}), [])

    def test_invalid_rule_skipped_valid_kept(self):
        # 单条非法只跳过 + warning，不影响其余规则（契约 §4.2）
        payload = {"rules": [mk_rule(group="坏分组"), mk_rule("ph_ut_02")]}
        with self.assertLogs("yaya.pronunciation", level="WARNING") as logs:
            rules = self.load_from_payload(payload)
        self.assertEqual([r["id"] for r in rules], ["ph_ut_02"])
        self.assertTrue(any("跳过" in msg for msg in logs.output))

    def test_all_invalid_returns_empty(self):
        payload = {"rules": [mk_rule(tier=None), mk_rule("ph_ut_02", group=None)]}
        self.assertEqual(self.load_from_payload(payload), [])

    def test_version_key_ignored(self):
        # ★裁决⑦：顶层 version 元信息键只被忽略，rules 正常加载
        payload = {"version": "9.9.9", "rules": [mk_rule()]}
        rules = self.load_from_payload(payload)
        self.assertEqual([r["id"] for r in rules], ["ph_ut_01"])

    def test_degradation_result_is_cached(self):
        # 降级空表同样进缓存：二次调用返回同一对象，不再读文件
        tmp = self.make_tmp()
        self.patch_input(tmp / "nope.json")
        first = pronunciation.load_rules()
        self.assertIs(pronunciation.load_rules(), first)


# ---------------------------------------------------------------- 严格投影 / 缓存

class TestStrictProjection(PronTestBase):
    """加载后的严格投影：绝不多下发任何字段；可选字段缺失则不产出键。"""

    def test_extra_source_fields_not_propagated(self):
        dirty = mk_rule()
        dirty["extra_key"] = "不该出现"
        dirty["internal_score"] = 99
        rules = self.load_from_payload({"rules": [dirty]})
        self.assertNotIn("extra_key", rules[0])
        self.assertNotIn("internal_score", rules[0])
        self.assertEqual(set(rules[0].keys()), set(pronunciation.RULE_FIELDS))

    def test_optional_fields_absent_keys_when_absent_in_source(self):
        # v1.1 修复点回归：源文件缺 focus/patterns → 出参不含该键（不是 None）
        bare = mk_rule()
        bare.pop("focus")
        bare.pop("patterns")
        rules = self.load_from_payload({"rules": [bare]})
        self.assertNotIn("focus", rules[0])
        self.assertNotIn("patterns", rules[0])

    def test_detail_key_order_follows_contract(self):
        # 出参键顺序逐字按契约 §6 的 RULE_FIELDS 序（含可选扩展时 12 键全在）
        rules = self.load_from_payload({"rules": [mk_rule()]})
        self.assertEqual(list(rules[0].keys()), list(pronunciation.RULE_FIELDS))

    def test_examples_projected_to_example_fields_only(self):
        # 例词元素同样严格投影：源数据多余字段不下发
        dirty = mk_rule()
        dirty["examples"][0]["synonym"] = "多余字段"
        rules = self.load_from_payload({"rules": [dirty]})
        self.assertEqual(set(rules[0]["examples"][0].keys()), set(pronunciation.EXAMPLE_FIELDS))
        self.assertEqual(rules[0]["examples"][0]["word_fr"], "mot1")


class TestCacheBehavior(PronTestBase):
    """进程内缓存：幂等、不重读文件、list_rules/get_rule 共享同一份缓存。"""

    def test_load_rules_idempotent_identity(self):
        tmp = self.make_tmp()
        self.patch_input(self.write_rules(tmp, {"rules": [mk_rule()]}))
        first = pronunciation.load_rules()
        self.assertIs(pronunciation.load_rules(), first)

    def test_cache_not_reread_after_file_change(self):
        tmp = self.make_tmp()
        path = self.write_rules(tmp, {"rules": [mk_rule()]})
        self.patch_input(path)
        self.assertEqual(len(pronunciation.load_rules()), 1)
        # 文件被覆盖为 2 条 → 仍返回缓存的 1 条（运行时零文件 IO 的前提）
        self.write_rules(tmp, {"rules": [mk_rule("ph_ut_02"), mk_rule("ph_ut_03")]})
        self.assertEqual(len(pronunciation.load_rules()), 1)

    def test_list_and_get_share_cache(self):
        tmp = self.make_tmp()
        self.write_rules(tmp, {"rules": [mk_rule("ph_ut_01")]})
        self.patch_input(tmp / "rules.json")
        pronunciation.list_rules()
        # 换文件后 get_rule 仍命中旧缓存，且查不到新文件的规则
        self.write_rules(tmp, {"rules": [mk_rule("ph_ut_02")]})
        self.assertIsNotNone(pronunciation.get_rule("ph_ut_01"))
        self.assertIsNone(pronunciation.get_rule("ph_ut_02"))


# ---------------------------------------------------------------- 查询函数（tmp 数据）

class TestListRules(PronTestBase):
    """list_rules：摘要四字段投影、文件顺序、group 精确匹配。"""

    def _seed_two_groups(self):
        payload = {"rules": [mk_rule("ph_ut_01", group="基础元音"),
                             mk_rule("ph_ut_02", group="鼻化元音")]}
        return self.load_from_payload(payload)

    def test_summary_fields_exact_and_file_order(self):
        self._seed_two_groups()
        summaries = pronunciation.list_rules()
        self.assertEqual([s["id"] for s in summaries], ["ph_ut_01", "ph_ut_02"])
        for s in summaries:
            self.assertEqual(set(s.keys()), set(pronunciation.SUMMARY_FIELDS))

    def test_group_filter_exact_match(self):
        self._seed_two_groups()
        rows = pronunciation.list_rules(group="鼻化元音")
        self.assertEqual([r["id"] for r in rows], ["ph_ut_02"])
        self.assertEqual(rows[0]["group"], "鼻化元音")

    def test_unknown_group_returns_empty(self):
        self._seed_two_groups()
        self.assertEqual(pronunciation.list_rules(group="不存在的组"), [])

    def test_real_file_group_filter(self):
        # 真题库分组过滤：鼻化元音基线 4 条，摘要字段齐全
        rules = pronunciation.list_rules(group="鼻化元音")
        self.assertEqual(len(rules), 4)
        for r in rules:
            self.assertEqual(r["group"], "鼻化元音")
            self.assertEqual(set(r.keys()), set(pronunciation.SUMMARY_FIELDS))


class TestGetRule(PronTestBase):
    """get_rule：按 id 查详情，命中返回完整投影，未命中返回 None。"""

    def test_found_returns_detail(self):
        self.load_from_payload({"rules": [mk_rule("ph_ut_01")]})
        detail = pronunciation.get_rule("ph_ut_01")
        self.assertIsNotNone(detail)
        self.assertEqual(detail["id"], "ph_ut_01")
        self.assertEqual(set(detail.keys()), set(pronunciation.RULE_FIELDS))

    def test_missing_returns_none(self):
        self.load_from_payload({"rules": [mk_rule()]})
        self.assertIsNone(pronunciation.get_rule("ph_ut_404"))

    def test_real_file_first_rule_lookup(self):
        # 真题库冒烟：首条规则可按 id 查回，且分组归属正确
        detail = pronunciation.get_rule(BASELINE_FIRST_ID)
        self.assertIsNotNone(detail)
        self.assertEqual(detail["group"], "字母表与读音概念")
        self.assertEqual(len(detail["examples"]), 4)


if __name__ == "__main__":
    unittest.main()
