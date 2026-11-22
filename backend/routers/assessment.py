import json
import logging
import os
import re
import string
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from fastapi import APIRouter, Request, Depends
from fastapi.responses import JSONResponse, Response

import ai
import assessment
import db
import exam
import pronunciation
import srs

from common import *  # noqa: F403 — Wave 0 原样搬运，保持原单文件作用域的名称可见性

router = APIRouter()


# ---------------------------------------------------------------- 阶段0 定级 API（先于静态 mount 声明）
# 契约 ARCHITECTURE_PLACEMENT.md v1.1 §3：取卷隐藏答案；交卷按 id 判分 + 幂等写回。

@router.get("/api/assessment/questions")
async def assessment_questions():
    """取卷：公开视图 5 字段，绝不下发 answer_idx / explanation_zh。"""
    public = assessment.public_questions(assessment.load_questions())
    return ok({"questions": public, "total": len(public)})


@router.post("/api/assessment/submit")
async def assessment_submit(request: Request, uid: int = Depends(current_uid)):
    """交卷判分：先校验 → 判分定级 → 幂等写回 → 返回 PlacementResult。"""
    questions = assessment.load_questions()
    if not questions:  # §6.1.3 先判题库，题库空返回 50001 而非答案数量错
        raise ApiError(50001, 500, "定级题库暂不可用，无法判分")

    body = await json_body(request)
    answers = body.get("answers")
    if not isinstance(answers, list) or not answers:
        raise ApiError(40001, 400, "answers 必须是非空数组")
    if len(answers) != len(questions):
        raise ApiError(40001, 400, "答案数量与题目数量不一致")

    question_ids = {q["id"] for q in questions}
    seen_ids: set = set()
    for item in answers:
        if not isinstance(item, dict):
            raise ApiError(40001, 400, "answers 元素必须是对象")
        answer_id = item.get("id")
        if not isinstance(answer_id, str) or not answer_id.strip():
            raise ApiError(40001, 400, "答案项 id 不能为空")
        if answer_id not in question_ids:
            raise ApiError(40001, 400, f"题目不存在：{answer_id}")
        if answer_id in seen_ids:
            raise ApiError(40001, 400, f"题目 id 重复：{answer_id}")
        seen_ids.add(answer_id)
        answer_idx = item.get("answer_idx")
        if not isinstance(answer_idx, int) or isinstance(answer_idx, bool):
            raise ApiError(40001, 400, "answer_idx 必须是整数")
        if not 0 <= answer_idx <= 3:
            raise ApiError(40001, 400, "答案索引超出范围")
    if seen_ids != question_ids:
        raise ApiError(40001, 400, "答案题目集合与题库不一致")

    total = len(questions)
    result = assessment.grade(answers, questions)
    interpretation = assessment.interpretation_zh(
        result["level"], result["weak_skill"], result["score"], total, result["rate"]
    )

    user_id = uid
    if db.get_latest_attempt(user_id, "placement") is not None:
        persisted = False  # §6.4 已定级：不写库、不更新 cefr_level，仍返回本次算分
    else:
        detail = {
            "total": total,
            "level": result["level"],
            "rate": result["rate"],
            "weighted_score": result["weighted_score"],
            "weak_skill": result["weak_skill"],
            "interpretation_zh": interpretation,
            "answers": result["correct_flags"],
        }
        db.add_attempt(user_id, "placement", result["score"], detail)
        db.set_user_cefr_level(user_id, result["level"])
        persisted = True
        # TASK-0055 定级锚点（强信号 α=0.80）：rate 映射 0-100，一次定级锚定全部 7 维基线
        _record_skill_events([
            (dim, round(result["rate"] * 100, 1), "placement", f"attempt:{result['level']}")
            for dim in db.SKILL_DIMS
        ], uid)

    return ok({
        "score": result["score"],
        "total": total,
        "weighted_score": result["weighted_score"],
        "level": result["level"],
        "interpretation_zh": interpretation,
        "persisted": persisted,
    })


# ---------------------------------------------------------------- TASK-0080 v4.0：CAT 自适应定级 API
# 无状态步进端点：每步全量重放 answers 轨迹（服务端按确定性规则出题，answer_key 不出服务端，
# 客户端无法跳题/挑题）。挂在既有 assessment router 上，app.py 装配行零改动
# （include_router 已覆盖本模块全部路由，无需新增装配）。

@router.post("/api/assessment/adaptive/step")
async def assessment_adaptive_step(request: Request, uid: int = Depends(current_uid)):
    """CAT 自适应定级步进：answers 为空 = 开始；随答案逐步出题；轨迹完整则返回定档结果。

    - 请求体 {"answers": [{"id", "answer_idx"}, ...]}；作答顺序必须与服务端出题一致。
    - 未定档 → {"finished": false, "next_question": 公开 5 字段, "progress": {...}}
    - 定档 → {"finished": true, "result": {level/trail/decisions/..., interpretation_zh,
      last_taken_at, next_retest_at, persisted}}
    - 持久化与 /submit 同一规则：已有 placement 记录则只算分不写库（幂等，不覆盖首次定级）。
    """
    questions = assessment.load_questions()
    if not questions:  # 与 /submit 同口径：题库空先判 50001
        raise ApiError(50001, 500, "定级题库暂不可用，无法定级")

    body = await json_body(request)
    answers = body.get("answers", [])
    if not isinstance(answers, list):
        raise ApiError(40001, 400, "answers 必须是数组")
    seen_ids: set = set()
    for item in answers:  # 逐项类型校验（同 /submit）；轨迹合法性由 cat_evaluate 重放校验
        if not isinstance(item, dict):
            raise ApiError(40001, 400, "answers 元素必须是对象")
        answer_id = item.get("id")
        if not isinstance(answer_id, str) or not answer_id.strip():
            raise ApiError(40001, 400, "答案项 id 不能为空")
        if answer_id in seen_ids:
            raise ApiError(40001, 400, f"题目 id 重复：{answer_id}")
        seen_ids.add(answer_id)
        answer_idx = item.get("answer_idx")
        if not isinstance(answer_idx, int) or isinstance(answer_idx, bool):
            raise ApiError(40001, 400, "answer_idx 必须是整数")
        if not 0 <= answer_idx <= 3:
            raise ApiError(40001, 400, "答案索引超出范围")

    try:
        state = assessment.cat_evaluate(questions, answers)
    except ValueError as exc:
        raise ApiError(40001, 400, str(exc)) from None

    if not state["finished"]:
        next_q = state["next_question"]
        return ok({
            "finished": False,
            "next_question": assessment.public_questions([next_q])[0] if next_q else None,
            "progress": {"asked": state["asked"], "current_level": state["level"]},
        })

    # 定档：中文解读（复用 §5 模板）+ 重测提醒 + 幂等持久化（与 /submit 同一"首次定级落库"规则）
    level = state["level"]
    interpretation = assessment.interpretation_zh(
        level, state["weak_skill"], state["correct"], state["asked"], state["rate"]
    )
    user_id = uid
    last = db.get_latest_attempt(user_id, "placement")
    last_taken_at = last["created_at"] if last else None
    if last is not None:
        persisted = False  # 已定级：不写库、不更新 cefr_level，仍返回本次自适应结果
    else:
        detail = {
            "mode": "adaptive",
            "total": state["asked"],
            "level": level,
            "rate": state["rate"],
            "weak_skill": state["weak_skill"],
            "interpretation_zh": interpretation,
            "trail": state["trail"],
            "decisions": state["decisions"],
        }
        db.add_attempt(user_id, "placement", state["correct"], detail)
        db.set_user_cefr_level(user_id, level)
        persisted = True
        # TASK-0055 定级锚点（强信号 α=0.80）：CAT 正确率同口径映射 0-100
        _record_skill_events([
            (dim, round(state["rate"] * 100, 1), "placement", f"attempt:{level}")
            for dim in db.SKILL_DIMS
        ], uid)

    return ok({
        "finished": True,
        "result": {
            "level": level,
            "asked": state["asked"],
            "correct": state["correct"],
            "rate": state["rate"],
            "weak_skill": state["weak_skill"],
            "start_level": state["start_level"],
            "trail": state["trail"],
            "decisions": state["decisions"],
            "level_counts": state["level_counts"],
            "rules_zh": state["rules_zh"],
            "interpretation_zh": interpretation,
            "persisted": persisted,
            "last_taken_at": last_taken_at,
            "next_retest_at": assessment.next_retest_at(last_taken_at),
        },
    })

