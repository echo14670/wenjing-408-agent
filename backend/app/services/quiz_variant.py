"""按当前小测题目生成一道变式，并以独立请求盲解复核。"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from uuid import uuid4

from app.services.agent import LLMClient

_LETTERS = "ABCD"
_GENERATE = (
    "为 408 考研学生写一道独立的练习单选题。从给定学科和考点出发，应用指定的出题角度。"
    "如果附有参考题面，只借鉴它考查的规则，不能沿用原设问或只换数字。"
    "写全独立作答所需条件；先自行计算或推理，再写一个正确项和三个干扰项。"
    "只返回一个 JSON 对象。stem 是题干，options 是按顺序对应 A、B、C、D 的四条选项，answer 是实际正确的字母。"
)
_ANGLES = (
    "新场景中给出一项变化，让学生判断哪个结论成立。只考一个核心关系，避免直接问一组位数。",
    "从一个给定结果反推条件，或比较两种配置并找出差异。重新设计设问与选项。",
)
_REVIEW = (
    "独立审查 variant 这一道 408 单选题。只依据 variant 的题面与选项解题；source 仅用于核对考点。"
    "先判定条件是否完整且自洽。如果需要舍弃、补充或改写任何条件才能作答，well_posed 必须为 false。"
    "只有恰好一个选项在全部给定条件下成立时，unique_answer 才能为 true。"
    "只返回一个 JSON 对象。same_concept、well_posed、unique_answer 是按上述规则判断的布尔值。"
    "answer 是实际求出的选项字母，不能确认时留空；solution 只写变式的关键依据或缺陷，最多三句话。"
)


class VariantRejected(Exception):
    """生成结果不满足变式练习的最低质量要求。"""


def _model_object(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```") and text.endswith("```") and "\n" in text:
        text = text.split("\n", 1)[1][:-3].strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _skeleton(stem: str) -> str:
    normalized = re.sub(r"\d+(?:\.\d+)?", "#", stem.lower())
    return re.sub(r"[^\w#]", "", normalized)


def _candidate(data: dict, source_stem: str) -> tuple[str, list[str], str] | None:
    stem, options, answer = data.get("stem"), data.get("options"), data.get("answer")
    if not isinstance(stem, str) or not 16 <= len(stem.strip()) <= 1600:
        return None
    if not isinstance(options, list) or len(options) != len(_LETTERS):
        return None
    if any(not isinstance(option, str) or not 1 <= len(option.strip()) <= 400 for option in options):
        return None
    choices = [re.sub(r"^[A-Da-d]\s*[.．、:：]\s*", "", option.strip()) for option in options]
    if any(not choice for choice in choices) or len({re.sub(r"\s+", "", c).casefold() for c in choices}) != len(choices):
        return None
    if answer not in tuple(_LETTERS) or SequenceMatcher(None, _skeleton(source_stem), _skeleton(stem)).ratio() >= 0.78:
        return None
    return stem.strip(), choices, answer


async def generate_variant(client: LLMClient, seed: dict, subject: str) -> dict:
    source_stem = seed["stem"]
    source = {"subject": subject, "knowledge_points": seed.get("knowledge_points", [])}
    if not source["knowledge_points"]:
        source["stem"] = source_stem
    feedback = ""
    for angle in _ANGLES:
        raw = await client.complete(system=_GENERATE, messages=[{
            "role": "user",
            "content": json.dumps(
                {"source": source, "angle": angle, "retry_feedback": feedback}, ensure_ascii=False,
            ),
        }])
        candidate = _candidate(_model_object(raw), source_stem)
        if candidate is None:
            feedback = "题面、选项或变式幅度未通过校验，请重写。"
            continue
        stem, options, answer = candidate
        raw = await client.complete(system=_REVIEW, messages=[{
            "role": "user",
            "content": json.dumps({"source": source, "variant": {"stem": stem, "options": options}}, ensure_ascii=False),
        }])
        review = _model_object(raw)
        solution = review.get("solution")
        if (
            review.get("same_concept") is True
            and review.get("well_posed") is True
            and review.get("unique_answer") is True
            and review.get("answer") == answer
            and isinstance(solution, str)
            and 12 <= len(solution.strip()) <= 2000
        ):
            return {
                "question_id": f"sim-{uuid4().hex}",
                "stem": stem,
                "options": options,
                "answer": answer,
                "solution": solution.strip(),
                "knowledge_points": source["knowledge_points"],
                "source_ref": f"AI 模拟变式 · 经模型盲解复核 · 母题 {seed['question_id']}",
            }
        feedback = "盲解未确认题面自洽、同考点且仅一项成立，请换一个更明确的设问。"
    raise VariantRejected("本次生成的变式未通过复核，原题作答已保留，可以重试。")
