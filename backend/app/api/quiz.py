"""小测出卷、单题帮助、模拟变式与按题面快照判分。"""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from random import randrange, sample, shuffle
from string import ascii_uppercase
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status

from app.deps import get_question_store
from app.schemas.question import Question

from app.schemas.quiz import (
    QuizGenerateRequest,
    QuizHintRequest,
    QuizQuestion,
    QuizQuestionRef,
    QuizResponse,
    QuizReviewContext,
    QuizReviewRequest,
    QuizResultItem,
    QuizSolution,
    QuizSubmitRequest,
    QuizSubmitResponse,
)
from app.services.quiz_variant import find_variant_source, is_quiz_bank_question, make_computed_variant

router = APIRouter(prefix="/api", tags=["quiz"])

BACKEND_ROOT = Path(__file__).resolve().parents[2]
QUIZ_CATALOG_PATH = BACKEND_ROOT / "data" / "quiz_catalog.json"
GENERATED_QUIZ_DIR = Path(os.environ.get("GENERATED_QUIZ_DIR", BACKEND_ROOT / ".local" / "quizzes"))
GENERATED_ID = re.compile(r"(?:bank|variant)-(ds|co|os|cn)-[0-9a-f]{32}")
SUBJECT_NAMES = {
    "ds": "数据结构",
    "co": "计算机组成原理",
    "os": "操作系统",
    "cn": "计算机网络",
}
SNAPSHOT_FIELDS = {"question_id", "stem", "options", "answer", "solution", "source_ref", "knowledge_points"}


@lru_cache(maxsize=1)
def _load_catalog(path: Path) -> dict[str, dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def _get_quiz(quiz_id: str) -> dict:
    quiz = _load_catalog(QUIZ_CATALOG_PATH).get(quiz_id)
    if quiz is None and GENERATED_ID.fullmatch(quiz_id):
        try:
            quiz = json.loads((GENERATED_QUIZ_DIR / f"{quiz_id}.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={"code": "quiz_read_failed", "message": "暂时无法读取这套小测，请稍后重试。"},
            ) from error
    if quiz is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "quiz_not_found", "message": f"题组不存在：{quiz_id}"},
        )
    if quiz_id.startswith("variant-") and quiz.get("verified_variant") is not True:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={"code": "quiz_variant_expired", "message": "旧模拟题已停用。可返回原题，重新打开同考点练习。"},
        )
    return quiz


def _get_snapshot(quiz: dict, version: str) -> dict:
    snapshot = quiz["versions"].get(version)
    if snapshot is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "version_mismatch",
                "message": f"题组版本不存在或已不可用：{version}",
            },
        )
    return snapshot


def _question_sheet(quiz_id: str, version: str, snapshot: dict) -> QuizResponse:
    variant_sheet = quiz_id.startswith("variant-")
    bank = [] if variant_sheet else get_question_store().questions
    subject = SUBJECT_NAMES[_subject_id(quiz_id)]
    questions = []
    cards = snapshot["questions"]
    for question in cards:
        source = None if variant_sheet else find_variant_source(question, subject, bank, sheet=cards)
        variant_kind = "bank" if isinstance(source, Question) else "computed" if source else None
        questions.append(QuizQuestion(
            question_id=question["question_id"],
            stem=question["stem"],
            options=question["options"],
            source_ref=question["source_ref"],
            variant_kind=variant_kind,
        ))
    return QuizResponse(
        quiz_id=quiz_id,
        version=version,
        title=snapshot["title"],
        questions=questions,
    )


def _ensure_variant_available(cards: list[dict], pool: list[dict], subject: str, bank: list[Question]) -> list[dict]:
    # 保留已有可练题的随机卷。补题时优先保留卷内可作为母题的题目。
    if any(find_variant_source(card, subject, bank, sheet=cards) for card in cards):
        return cards
    selected = cards[:]
    other_cards = [card for card in pool if card not in cards]
    shuffle(selected)
    shuffle(other_cards)
    for seed in selected + other_cards:
        source = find_variant_source(seed, subject, bank)
        if source is None:
            continue
        if isinstance(source, Question):
            allowed = [
                card for card in pool
                if card["question_id"] != source.question_id and card["stem"].strip() != source.stem.strip()
            ]
        else:
            allowed = pool
        if len(allowed) < len(cards):
            continue
        revised = [card for card in cards if card in allowed]
        if seed not in revised:
            if len(revised) == len(cards):
                revised[randrange(len(revised))] = seed
            else:
                revised.append(seed)
        available = [card for card in allowed if card not in revised]
        shuffle(available)
        return revised + available[:len(cards) - len(revised)]
    return cards


@router.post("/quiz/generate", response_model=QuizResponse, status_code=status.HTTP_201_CREATED)
def generate_quiz(payload: QuizGenerateRequest) -> QuizResponse:
    subject = SUBJECT_NAMES[payload.subject]
    bank = get_question_store().questions
    eligible = {
        q.question_id: q
        for q in bank
        if q.subject == subject and is_quiz_bank_question(q)
    }
    if len(eligible) < payload.question_count:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "quiz_insufficient_questions", "message": "该科符合条件的题目不足，请减少题数。"},
        )
    selected = sample(list(eligible.values()), payload.question_count)
    cards = [question.model_dump(include=SNAPSHOT_FIELDS) for question in selected]
    pool = [question.model_dump(include=SNAPSHOT_FIELDS) for question in eligible.values()]
    snapshot = {
        "title": f"{subject}小测",
        "questions": _ensure_variant_available(cards, pool, subject, bank),
    }
    return _save_generated(f"bank-{payload.subject}-{uuid4().hex}", snapshot)


def _save_generated(quiz_id: str, snapshot: dict, *, verified_variant: bool = False) -> QuizResponse:
    version = "1"
    saved = {"current_version": version, "versions": {version: snapshot}}
    if verified_variant:
        saved["verified_variant"] = True
    try:
        GENERATED_QUIZ_DIR.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="writing-", dir=GENERATED_QUIZ_DIR) as temp:
            prepared = Path(temp) / "sheet.json"
            prepared.write_text(json.dumps(saved, ensure_ascii=False), encoding="utf-8")
            prepared.replace(GENERATED_QUIZ_DIR / f"{quiz_id}.json")
    except OSError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "quiz_save_failed", "message": "暂时无法保存小测，请稍后重试。"},
        ) from error
    return _question_sheet(quiz_id, version, snapshot)


@router.get("/quiz/{quiz_id}", response_model=QuizResponse)
def get_quiz(quiz_id: str, version: str | None = None) -> QuizResponse:
    quiz = _get_quiz(quiz_id)
    version = quiz["current_version"] if version is None else version
    return _question_sheet(quiz_id, version, _get_snapshot(quiz, version))


def _find_question(quiz_id: str, version: str, question_id: str, *, snapshot: dict | None = None) -> dict:
    if snapshot is None:
        snapshot = _get_snapshot(_get_quiz(quiz_id), version)
    for question in snapshot["questions"]:
        if question["question_id"] == question_id:
            return question
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={"code": "quiz_question_not_found", "message": "这个题目不在指定题卷和版本中。"},
    )


def _subject_id(quiz_id: str) -> str:
    match = GENERATED_ID.fullmatch(quiz_id)
    return match.group(1) if match else "co"


@router.get("/quiz/{quiz_id}/questions/{question_id}/solution", response_model=QuizSolution)
def reveal_quiz_solution(quiz_id: str, question_id: str, version: str) -> QuizSolution:
    item = _find_question(quiz_id, version, question_id)
    return QuizSolution(answer=item["answer"], solution=item["solution"])


def build_quiz_hint(request: QuizHintRequest) -> QuizReviewContext:
    item = _find_question(request.quiz_id, request.version, request.question_id)
    subject = SUBJECT_NAMES[_subject_id(request.quiz_id)]
    question = Question(
        question_id=item["question_id"], subject=subject, stem=item["stem"],
        options=item["options"], answer=item["answer"],
    )
    lines = [f"科目：{subject}", f"题干：{question.stem}", "选项："]
    lines.extend(f"{letter}. {option}" for letter, option in zip(ascii_uppercase, question.options))
    return QuizReviewContext(
        prompt="\n".join(lines),
        citation=f"当前小测题面：{request.question_id}",
        hint_question=question,
    )


@router.post("/quiz/{quiz_id}/variant", response_model=QuizResponse, status_code=status.HTTP_201_CREATED)
def create_quiz_variant(quiz_id: str, payload: QuizQuestionRef) -> QuizResponse:
    snapshot = _get_snapshot(_get_quiz(quiz_id), payload.version)
    seed = _find_question(quiz_id, payload.version, payload.question_id, snapshot=snapshot)
    subject = _subject_id(quiz_id)
    subject_name = SUBJECT_NAMES[subject]
    source = None if quiz_id.startswith("variant-") else find_variant_source(
        seed, subject_name, get_question_store().questions, sheet=snapshot["questions"],
    )
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "quiz_variant_unavailable", "message": "这道题暂无可判分的同考点练习，原题作答已保留。"},
        )
    if isinstance(source, Question):
        question = source.model_dump(include=SNAPSHOT_FIELDS)
        title = f"{subject_name} · 同考点练习"
    else:
        question = make_computed_variant(source, seed["question_id"])
        title = f"{subject_name} · 同考点变式"
    return _save_generated(
        f"variant-{subject}-{uuid4().hex}", {"title": title, "questions": [question]}, verified_variant=True,
    )


def _grade_snapshot(questions: list[dict], answers: dict[str, str]) -> list[QuizResultItem]:
    expected = {q["question_id"] for q in questions}
    submitted = set(answers)
    missing = expected - submitted
    extra = submitted - expected
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "missing_answers", "message": f"未作答的题目：{sorted(missing)}"},
        )
    if extra:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "unknown_question", "message": f"题组外题号：{sorted(extra)}"},
        )

    results: list[QuizResultItem] = []
    for q in questions:
        qid = q["question_id"]
        selected = answers[qid]
        correct = (q["answer"] or "").strip()
        option_labels = [chr(ord("A") + i) for i in range(len(q["options"]))]
        if selected not in option_labels:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "invalid_option", "message": f"{qid} 的选项无效：{selected}"},
            )
        results.append(
            QuizResultItem(
                question_id=qid,
                selected=selected,
                correct=correct,
                is_correct=selected == correct,
                solution=q["solution"],
            )
        )

    return results


def build_quiz_review(request: QuizReviewRequest) -> QuizReviewContext:
    snapshot = _get_snapshot(_get_quiz(request.quiz_id), request.version)
    questions = snapshot["questions"]
    grades = _grade_snapshot(questions, request.answers)
    numbers = {question["question_id"]: index for index, question in enumerate(questions, start=1)}
    number = numbers.get(request.question_id)
    if number is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "quiz_review_question", "message": "复盘题目不在本次小测中。"},
        )

    lines = [
        f"题组：{snapshot['title']}（版本 {request.version}）",
        f"本次得分：{sum(item.is_correct for item in grades)} / {len(questions)}",
        f"当前题：第 {number} 题（{request.question_id}）",
    ]
    for question, grade in zip(questions, grades, strict=True):
        lines.extend([
            f"第 {numbers[grade.question_id]} 题（{grade.question_id}）：{question['stem']}",
            "选项：" + " | ".join(question["options"]),
            f"学生选择：{grade.selected}；正确选项：{grade.correct}",
            "判分解析：" + grade.solution,
        ])
    return QuizReviewContext(
        prompt="\n".join(lines),
        citation=f"小测题组：{request.quiz_id}（版本 {request.version}）",
    )


@router.post("/quiz/{quiz_id}/submit", response_model=QuizSubmitResponse)
def submit_quiz(quiz_id: str, payload: QuizSubmitRequest) -> QuizSubmitResponse:
    snapshot = _get_snapshot(_get_quiz(quiz_id), payload.version)
    results = _grade_snapshot(snapshot["questions"], payload.answers)
    return QuizSubmitResponse(
        quiz_id=quiz_id,
        version=payload.version,
        attempt_id=payload.attempt_id,
        score=sum(item.is_correct for item in results),
        total=len(snapshot["questions"]),
        results=results,
    )
