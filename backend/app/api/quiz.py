"""小测出卷、从已核验题库组卷，以及按题面快照判分。"""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from random import sample
from string import ascii_uppercase
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status

from app.deps import get_question_store

from app.schemas.quiz import (
    QuizGenerateRequest,
    QuizQuestion,
    QuizResponse,
    QuizReviewContext,
    QuizReviewRequest,
    QuizResultItem,
    QuizSubmitRequest,
    QuizSubmitResponse,
)

router = APIRouter(prefix="/api", tags=["quiz"])

BACKEND_ROOT = Path(__file__).resolve().parents[2]
QUIZ_CATALOG_PATH = BACKEND_ROOT / "data" / "quiz_catalog.json"
GENERATED_QUIZ_DIR = Path(os.environ.get("GENERATED_QUIZ_DIR", BACKEND_ROOT / ".local" / "quizzes"))
GENERATED_ID = re.compile(r"bank-(?:ds|co|os|cn)-[0-9a-f]{32}")
SUBJECT_NAMES = {
    "ds": "数据结构",
    "co": "计算机组成原理",
    "os": "操作系统",
    "cn": "计算机网络",
}
SNAPSHOT_FIELDS = {"question_id", "stem", "options", "answer", "solution", "source_ref"}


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
    questions = [
        QuizQuestion(
            question_id=q["question_id"],
            stem=q["stem"],
            options=q["options"],
            source_ref=q["source_ref"],
        )
        for q in snapshot["questions"]
    ]
    return QuizResponse(
        quiz_id=quiz_id,
        version=version,
        title=snapshot["title"],
        questions=questions,
    )


@router.post("/quiz/generate", response_model=QuizResponse, status_code=status.HTTP_201_CREATED)
def generate_quiz(payload: QuizGenerateRequest) -> QuizResponse:
    subject = SUBJECT_NAMES[payload.subject]
    eligible = {
        q.question_id: q
        for q in get_question_store().questions
        if q.subject == subject and q.is_verified() and q.question_type == "single_choice"
        and 2 <= len(q.options) <= len(ascii_uppercase)
        and q.answer.strip() in list(ascii_uppercase[:len(q.options)])
        and q.solution.strip()
    }
    if len(eligible) < payload.question_count:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "quiz_insufficient_questions", "message": "该科符合条件的题目不足，请减少题数。"},
        )
    selected = sample(list(eligible.values()), payload.question_count)
    snapshot = {
        "title": f"{subject}小测",
        "questions": [question.model_dump(include=SNAPSHOT_FIELDS) for question in selected],
    }
    quiz_id = f"bank-{payload.subject}-{uuid4().hex}"
    version = "1"
    saved = {"current_version": version, "versions": {version: snapshot}}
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
