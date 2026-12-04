"""小测接口用例：出卷字段、按版本判分、错误与重复提交。"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from shutil import copyfile
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api import quiz
from app.deps import get_question_store
from main import app


@pytest.fixture
def quiz_catalog(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    deployed = tmp_path / "quiz_catalog.json"
    copyfile(quiz.QUIZ_CATALOG_PATH, deployed)
    monkeypatch.setattr(quiz, "QUIZ_CATALOG_PATH", deployed)
    monkeypatch.setattr(quiz, "GENERATED_QUIZ_DIR", tmp_path / "generated", raising=False)
    return deployed


@pytest.fixture
def client(quiz_catalog: Path) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def _submit(client: TestClient, **overrides):
    payload = {
        "version": "1",
        "attempt_id": "attempt-001",
        "answers": {"COP005": "A", "COP006": "B", "COP007": "B"},
    }
    payload.update(overrides)
    return client.post("/api/quiz/co-memory-01/submit", json=payload)


def test_get_quiz_returns_three_questions_without_answers(client: TestClient):
    resp = client.get("/api/quiz/co-memory-01")
    assert resp.status_code == 200
    body = resp.json()
    assert body["quiz_id"] == "co-memory-01"
    assert body["version"] == "1"
    assert [q["question_id"] for q in body["questions"]] == ["COP005", "COP006", "COP007"]
    for q in body["questions"]:
        assert "answer" not in q
        assert "solution" not in q
        assert q["stem"] and q["options"]


def test_submit_scores_abb_as_2_of_3(client: TestClient):
    resp = _submit(client)
    assert resp.status_code == 200
    body = resp.json()
    assert body["score"] == 2
    assert body["total"] == 3
    correct_ids = [r["question_id"] for r in body["results"] if r["is_correct"]]
    assert correct_ids == ["COP005", "COP007"]


def test_submit_same_answer_same_score(client: TestClient):
    assert _submit(client).json()["score"] == _submit(client).json()["score"]


def test_submit_missing_answer_rejected(client: TestClient):
    resp = _submit(client, answers={"COP005": "A", "COP006": "B"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "missing_answers"


def test_submit_unknown_question_rejected(client: TestClient):
    resp = _submit(client, answers={"COP005": "A", "COP006": "B", "COP007": "B", "COP999": "A"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unknown_question"


def test_submit_invalid_option_rejected(client: TestClient):
    resp = _submit(client, answers={"COP005": "E", "COP006": "B", "COP007": "B"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "invalid_option"


def test_submit_wrong_version_rejected(client: TestClient):
    resp = _submit(client, version="99")
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "version_mismatch"


def test_unknown_sheet_version_is_rejected(client: TestClient):
    response = client.get("/api/quiz/co-memory-01", params={"version": "99"})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "version_mismatch"


def test_unknown_quiz_not_found(client: TestClient):
    resp = client.get("/api/quiz/nope")
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "quiz_not_found"



def test_bank_correction_keeps_frozen_version_score(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    question = get_question_store().get_question("COP006")
    monkeypatch.setattr(question, "answer", "B")

    # 首次从干净目录出卷，活题库已经勘误。
    assert client.get("/api/quiz/co-memory-01").json()["version"] == "1"
    assert _submit(client).json()["score"] == 2


def test_new_deployment_still_accepts_old_sheet(client: TestClient, quiz_catalog: Path):
    catalog = json.loads(quiz_catalog.read_text(encoding="utf-8"))
    quiz_set = catalog["co-memory-01"]
    v2 = deepcopy(quiz_set["versions"]["1"])
    v2["questions"][1]["answer"] = "B"
    v2["questions"][1]["stem"] = "新版题干"
    quiz_set["versions"]["2"] = v2
    quiz_set["current_version"] = "2"
    quiz_catalog.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")

    assert client.get("/api/quiz/co-memory-01").json()["version"] == "2"
    old_sheet = client.get("/api/quiz/co-memory-01", params={"version": "1"})
    assert old_sheet.status_code == 200
    assert old_sheet.json()["version"] == "1"
    assert old_sheet.json()["questions"][1]["stem"] != "新版题干"
    assert all("answer" not in q and "solution" not in q for q in old_sheet.json()["questions"])
    assert _submit(client, version="2").json()["score"] == 3
    old = _submit(client)
    assert old.status_code == 200
    assert old.json()["version"] == "1"
    assert old.json()["score"] == 2


def test_clean_deployment_grades_from_catalog_without_loading_live_bank(
    client: TestClient, quiz_catalog: Path, monkeypatch: pytest.MonkeyPatch,
):
    before = quiz_catalog.read_bytes()

    def unavailable_bank():
        raise AssertionError("小测应从随版本发布的快照读取题目")

    monkeypatch.setitem(app.dependency_overrides, get_question_store, unavailable_bank)
    sheet = client.get("/api/quiz/co-memory-01")
    assert sheet.status_code == 200
    assert sheet.json()["version"] == "1"
    scored = _submit(client)
    assert scored.status_code == 200
    assert scored.json()["score"] == 2
    assert quiz_catalog.read_bytes() == before

@pytest.mark.parametrize(("subject", "name", "count"), [
    ("ds", "数据结构", 3), ("co", "计算机组成原理", 5),
    ("os", "操作系统", 3), ("cn", "计算机网络", 5),
])
def test_generate_quiz_uses_verified_subject_cards_and_freezes_sheet(client, monkeypatch, subject, name, count):
    response = client.post("/api/quiz/generate", json={"subject": subject, "question_count": count})

    assert response.status_code == 201
    sheet = response.json()
    cards = sheet["questions"]
    assert len({card["question_id"] for card in cards}) == count
    bank = get_question_store()
    picked = [bank.get_question(card["question_id"]) for card in cards]
    assert all(q and q.subject == name and q.is_verified() and q.question_type == "single_choice" for q in picked)
    assert all("answer" not in card and "solution" not in card for card in cards)
    answers = {q.question_id: q.answer for q in picked}
    monkeypatch.setattr(picked[0], "answer", "D" if picked[0].answer != "D" else "A")

    route = f"/api/quiz/{sheet['quiz_id']}"
    assert client.get(route, params={"version": sheet["version"]}).json() == sheet
    grade = client.post(route + "/submit", json={
        "version": sheet["version"], "attempt_id": "generated-attempt", "answers": answers,
    })
    assert grade.status_code == 200
    assert grade.json()["score"] == count


@pytest.mark.parametrize("payload", [
    {"subject": "unknown", "question_count": 3},
    {"subject": "ds", "question_count": 20},
])
def test_generate_quiz_rejects_unsupported_filters(client, payload):
    assert client.post("/api/quiz/generate", json=payload).status_code == 422


def test_quiz_solution_resolves_a_single_question_in_the_requested_version(client):
    base = "/api/quiz/co-memory-01/questions"
    response = client.get(base + "/COP005/solution", params={"version": "1"})
    assert response.status_code == 200
    assert response.json()["answer"] == "A"
    assert response.json()["solution"]
    assert client.get(base + "/DS001/solution", params={"version": "1"}).status_code == 404
    assert client.get(base + "/COP005/solution", params={"version": "99"}).status_code == 400


@pytest.fixture
def variant_model(monkeypatch):
    class FakeModel:
        def __init__(self):
            self.calls = []
            self.candidate = {
                "stem": "两个 Cache 地址的块内偏移相同，标记也相同，但索引不同。下列哪项成立？",
                "options": ["位于不同缓存组", "指向同一缓存行", "主存地址完全相同", "两个地址没有块内偏移"],
                "answer": "A",
            }
            self.review = {
                "same_concept": True, "well_posed": True, "unique_answer": True, "answer": "A",
                "solution": "索引直接选中缓存组，因此索引不同一定进入不同组。",
            }

        async def complete(self, *, system, messages):
            data = json.loads(messages[-1]["content"])
            self.calls.append(data)
            return json.dumps(self.review if "variant" in data else self.candidate, ensure_ascii=False)

    fake = FakeModel()
    monkeypatch.setattr(quiz.get_settings(), "llm_model", "fixture")
    monkeypatch.setattr(quiz.OpenAICompatibleClient, "from_settings", lambda *_args, **_kwargs: fake)
    return fake


def _create_variant(client):
    return client.post(
        "/api/quiz/co-memory-01/variant",
        json={"version": "1", "question_id": "COP005"},
        headers={"X-User-LLM-Key": "test"},
    )


def test_variant_reuses_persistent_quiz_sheet_and_grader(client, variant_model):
    response = _create_variant(client)
    assert response.status_code == 201
    sheet = response.json()
    assert sheet["quiz_id"].startswith("variant-co-")
    assert len(sheet["questions"]) == 1
    card = sheet["questions"][0]
    assert "answer" not in card and "solution" not in card
    review_input = variant_model.calls[1]
    assert "COP005" in card["source_ref"]
    assert set(review_input["variant"]) == {"stem", "options"}
    assert "answer" not in review_input["source"]
    route = f"/api/quiz/{sheet['quiz_id']}"
    assert client.get(route, params={"version": "1"}).json() == sheet
    payload = {"version": "1", "attempt_id": "variant-practice", "answers": {card["question_id"]: "A"}}
    grade = client.post(route + "/submit", json=payload)
    assert grade.status_code == 200
    assert grade.json()["score"] == 1
    assert grade.json()["results"][0]["solution"] == variant_model.review["solution"]
    payload["answers"]["COP005"] = "A"
    assert client.post(route + "/submit", json=payload).status_code == 400


@pytest.mark.parametrize("change", [{"answer": "B"}, {"same_concept": False}, {"unique_answer": False}])
def test_variant_rejects_failed_blind_review(client, variant_model, change):
    variant_model.review.update(change)
    response = _create_variant(client)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "quiz_variant_rejected"
    assert len(variant_model.calls) == 4
    assert not quiz.GENERATED_QUIZ_DIR.exists()

def test_variant_uses_bank_concept_without_passing_source_questions_to_model(client, variant_model):
    response = _create_variant(client)
    assert response.status_code == 201
    generation, review = variant_model.calls
    assert generation["source"]["knowledge_points"] == ["Cache 直接映射地址划分"]
    assert "stem" not in generation["source"]
    assert "options" not in generation["source"]
    assert review["source"] == generation["source"]
    assert set(review["variant"]) == {"stem", "options"}


def test_variant_retries_with_a_new_angle_without_reviewing_a_number_swap(client, variant_model):
    original_complete = variant_model.complete
    copied = {
        "stem": (
            "某计算机主存容量 2 GB、按字节编址，Cache 数据区容量 32 KB，块大小 32 B，"
            "采用直接映射。主存地址中块内偏移、Cache 块号、标记字段的位数依次为（　）。"
        ),
        "options": ["5、10、16", "6、10、15", "5、9、17", "5、11、15"],
        "answer": "A",
    }

    async def complete(*, system, messages):
        if not variant_model.calls:
            variant_model.calls.append(json.loads(messages[-1]["content"]))
            return json.dumps(copied, ensure_ascii=False)
        return await original_complete(system=system, messages=messages)

    variant_model.complete = complete
    assert _create_variant(client).status_code == 201
    first, retry, review = variant_model.calls
    assert first["angle"] != retry["angle"]
    assert retry["retry_feedback"]
    assert review["variant"]["stem"] == variant_model.candidate["stem"]


def test_variant_rejects_self_contradictory_conditions_even_if_answer_matches(client, variant_model):
    variant_model.review.update({
        "well_posed": False,
        "solution": "题干设定索引位数不变，但组数翻倍后又要求增加索引位数，两个条件无法同时成立。",
    })
    response = _create_variant(client)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "quiz_variant_rejected"
    assert not quiz.GENERATED_QUIZ_DIR.exists()
