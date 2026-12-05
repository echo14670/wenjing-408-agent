"""可按公式验算或从已核验题库直接取题的单题练习。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from random import choice, shuffle
from string import ascii_uppercase
from uuid import uuid4

from app.schemas.question import Question


@dataclass(frozen=True)
class ComputedVariant:
    stem: str
    answer: int
    distractors: tuple[int, ...]
    unit: str
    solution: str


def _direct_mapping() -> ComputedVariant:
    index_bits = choice((5, 6, 7, 8))
    block_bytes = choice((16, 32, 64))
    cache_lines = 2 ** index_bits
    capacity = cache_lines * block_bytes
    return ComputedVariant(
        stem=f"Cache 采用直接映射，Cache 索引占 {index_bits} 位，每块 {block_bytes} B。Cache 数据区容量是多少？",
        answer=capacity,
        distractors=(capacity // 2, capacity * 2, block_bytes),
        unit="B",
        solution=f"直接映射中一个索引对应一行，共 2^{index_bits} = {cache_lines} 行。"
                 f"每行存 {block_bytes} B，因此数据区容量为 {cache_lines} × {block_bytes} = {capacity} B。",
    )


def _set_associative() -> ComputedVariant:
    group_bits = choice((5, 6, 7))
    block_bytes = choice((32, 64, 128))
    ways = choice((2, 4, 8))
    sets = 2 ** group_bits
    cache_lines = sets * ways
    capacity_kb = cache_lines * block_bytes // 1024
    return ComputedVariant(
        stem=f"某组相联 Cache 的数据区容量为 {capacity_kb} KB，块大小为 {block_bytes} B，"
             f"地址中的组索引占 {group_bits} 位。该 Cache 使用几路组相联？",
        answer=ways,
        distractors=tuple(value for value in (1, 2, 4, 8) if value != ways),
        unit="路",
        solution=f"组数为 2^{group_bits} = {sets}，总行数为 {capacity_kb} × 1024 ÷ {block_bytes} = {cache_lines}。"
                 f"每组有 {cache_lines} ÷ {sets} = {ways} 行，所以是 {ways} 路组相联。",
    )


def _access_time() -> ComputedVariant:
    hit_rate = choice((70, 75, 80, 85, 90))
    cache_time = 2
    memory_time = choice((20, 40, 60, 80))
    miss_rate = 100 - hit_rate
    average = cache_time + miss_rate * memory_time // 100
    return ComputedVariant(
        stem=f"某 Cache 的命中率为 {hit_rate}%，每次先访问 Cache，耗时 {cache_time} 个时钟周期，"
             f"未命中时再访问主存。平均访存时间为 {average} 个时钟周期。每次未命中额外访问主存耗时多少？",
        answer=memory_time,
        distractors=(memory_time // 2, memory_time + 10, memory_time * 2),
        unit="个时钟周期",
        solution=f"每次都先付出 {cache_time} 个周期；只有 {miss_rate}% 的访问还需要访问主存。"
                 f"额外主存时间为 ({average} - {cache_time}) ÷ {miss_rate}% = {memory_time} 个周期。",
    )


_COMPUTED = {
    ("计算机组成原理", "Cache 直接映射地址划分"): _direct_mapping,
    ("计算机组成原理", "组相联 Cache 地址划分"): _set_associative,
    ("计算机组成原理", "Cache 命中率与平均访问时间"): _access_time,
}
VariantSource = Callable[[], ComputedVariant] | Question


def is_quiz_bank_question(question: Question) -> bool:
    answer = question.answer.strip()
    return (
        question.is_verified()
        and question.question_type == "single_choice"
        and 2 <= len(question.options) <= len(ascii_uppercase)
        and len(answer) == 1
        and answer in ascii_uppercase[:len(question.options)]
        and bool(question.solution.strip())
    )


def _knowledge_points(seed: dict, questions: list[Question]) -> list[str]:
    points = seed.get("knowledge_points")
    if points:
        return points
    for question in questions:
        if question.question_id == seed["question_id"] and question.is_verified() and question.stem == seed["stem"]:
            return question.knowledge_points
    return []


def find_variant_source(
    seed: dict, subject: str, questions: list[Question], *, sheet: Sequence[dict] = (),
) -> VariantSource | None:
    points = _knowledge_points(seed, questions)
    if not points:
        return None
    for point in points:
        if template := _COMPUTED.get((subject, point)):
            return template
    excluded_ids = {seed["question_id"], *(card["question_id"] for card in sheet)}
    excluded_stems = {seed["stem"].strip(), *(card["stem"].strip() for card in sheet)}
    related = [
        question for question in questions
        if question.question_id not in excluded_ids
        and question.stem.strip() not in excluded_stems
        and question.subject == subject
        and is_quiz_bank_question(question)
        and set(points).intersection(question.knowledge_points)
    ]
    return choice(related) if related else None


def make_computed_variant(template: Callable[[], ComputedVariant], source_id: str) -> dict:
    problem = template()
    values = [problem.answer, *problem.distractors]
    shuffle(values)
    return {
        "question_id": f"sim-{uuid4().hex}",
        "stem": problem.stem,
        "options": [f"{value} {problem.unit}" for value in values],
        "answer": ascii_uppercase[values.index(problem.answer)],
        "solution": problem.solution,
        "source_ref": f"程序验算变式 · 母题 {source_id}",
    }
