"""小测接口用例：出卷字段、按版本判分、错误与重复提交。"""

from __future__ import annotations

import json
import re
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


def _create_variant(client, question_id, quiz_id="co-memory-01"):
    return client.post(
        f"/api/quiz/{quiz_id}/variant",
        json={"version": "1", "question_id": question_id},
    )


@pytest.mark.parametrize("seed", ["COP005", "COP006", "COP007"])
def test_computed_variant_has_one_answer_and_keeps_its_snapshot(client, monkeypatch, seed):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    original = client.get("/api/quiz/co-memory-01").json()
    parent = next(card for card in original["questions"] if card["question_id"] == seed)

    response = _create_variant(client, seed)
    assert response.status_code == 201
    assert parent["variant_kind"] == "computed"
    sheet = response.json()
    assert sheet["quiz_id"].startswith("variant-co-")
    card, = sheet["questions"]
    assert "answer" not in card and "solution" not in card
    assert card["stem"] != parent["stem"]
    assert card["variant_kind"] is None

    # 按实际出卷的条件独立计算，避免测试复用出题服务的实现。
    values = [int(n) for n in re.findall(r"\d+", card["stem"])]
    if seed == "COP005":
        bits, block_bytes = values
        expected = (2 ** bits) * block_bytes
    elif seed == "COP006":
        capacity_kb, block_bytes, bits = values
        expected = capacity_kb * 1024 // block_bytes // (2 ** bits)
    else:
        hit_rate, cache_time, average = values
        expected = (average - cache_time) * 100 // (100 - hit_rate)

    options = [int(re.search(r"\d+", item).group()) for item in card["options"]]
    assert len(set(options)) == len(options) == 4
    assert options.count(expected) == 1

    route = f'/api/quiz/{sheet["quiz_id"]}'
    assert client.get(route, params={"version": "1"}).json() == sheet
    hint_answer = client.get(route + f'/questions/{card["question_id"]}/solution', params={"version": "1"}).json()
    for letter, value in zip("ABCD", options, strict=True):
        result = client.post(route + "/submit", json={
            "version": "1", "attempt_id": f"variant-{letter}", "answers": {card["question_id"]: letter},
        })
        assert result.status_code == 200
        assert result.json()["score"] == int(value == expected)
        assert len(result.json()["results"]) == 1
        if value == expected:
            assert hint_answer["answer"] == letter


def _write_test_snapshot(quiz_id, question):
    quiz.GENERATED_QUIZ_DIR.mkdir(exist_ok=True)
    snapshot = {"current_version": "1", "versions": {"1": {"title": "测试题组", "questions": [question]}}}
    (quiz.GENERATED_QUIZ_DIR / f"{quiz_id}.json").write_text(json.dumps(snapshot), encoding="utf-8")


def test_same_point_uses_verified_bank_card_without_changing_key(client):
    source = get_question_store().get_question("NET007")
    quiz_id = "bank-cn-" + "2" * 32
    _write_test_snapshot(quiz_id, source.model_dump())

    card, = client.get(f"/api/quiz/{quiz_id}").json()["questions"]
    assert card["variant_kind"] == "bank"
    result = _create_variant(client, source.question_id, quiz_id)
    assert result.status_code == 201
    sheet = result.json()
    related, = sheet["questions"]
    assert related["question_id"] == "NET021"
    assert related["stem"] != source.stem
    route = f'/api/quiz/{sheet["quiz_id"]}'
    solution = client.get(route + "/questions/NET021/solution", params={"version": "1"}).json()
    assert solution["answer"] == "A"
    assert "62" in solution["solution"]


def test_unsupported_question_cannot_be_scored_as_an_ai_variant(client):
    source = get_question_store().get_question("DS001")
    quiz_id = "bank-ds-" + "3" * 32
    _write_test_snapshot(quiz_id, source.model_dump())

    card, = client.get(f"/api/quiz/{quiz_id}").json()["questions"]
    assert card["variant_kind"] is None
    result = _create_variant(client, source.question_id, quiz_id)
    assert result.status_code == 422
    assert result.json()["detail"]["code"] == "quiz_variant_unavailable"
    assert not list(quiz.GENERATED_QUIZ_DIR.glob("variant-*.json"))


def test_old_model_variant_with_ambiguous_key_cannot_be_graded(client):
    quiz_id = "variant-co-" + "4" * 32
    question = {
        "question_id": "sim-invalid", "source_ref": "AI 模拟变式",
        "stem": "Cache 原有 4 组，每组 2 块，块大小 4 B，总容量 16 B；改为 8 组且其他参数不变。",
        "options": ["组索引多 1 位", "块内偏移不变", "组索引少 1 位", "标记多 2 位"],
        "answer": "B", "solution": "组索引多 1 位，同时块内偏移不变。",
    }
    _write_test_snapshot(quiz_id, question)
    route = f"/api/quiz/{quiz_id}"
    result = client.post(route + "/submit", json={
        "version": "1", "attempt_id": "old-model-variant", "answers": {question["question_id"]: "B"},
    })
    assert result.status_code == 410
    assert result.json()["detail"]["code"] == "quiz_variant_expired"
    assert client.get(route).status_code == 410
    assert client.get(route + f'/questions/{question["question_id"]}/solution', params={"version": "1"}).status_code == 410


@pytest.mark.parametrize(("subject", "name", "kind"), [
    ("co", "计算机组成原理", "computed"),
    ("cn", "计算机网络", "bank"),
    ("ds", "数据结构", None),
])
def test_generated_quiz_includes_a_variant_when_the_subject_has_one(client, monkeypatch, subject, name, kind):
    bank = get_question_store().questions
    without_variants = {
        q.question_id for q in bank if q.subject == name and not quiz.find_variant_source(
            q.model_dump(include=quiz.SNAPSHOT_FIELDS), name, bank,
        )
    }
    def sample_without_variants(questions, count):
        return sorted(questions, key=lambda q: q.question_id not in without_variants)[:count]

    monkeypatch.setattr(quiz, "sample", sample_without_variants)
    sheet = client.post("/api/quiz/generate", json={"subject": subject, "question_count": 3}).json()
    cards = sheet["questions"]
    assert len({q["question_id"] for q in cards}) == 3
    variants = [q for q in cards if q["variant_kind"]]
    if kind is None:
        assert variants == []
        return
    assert variants and variants[0]["variant_kind"] == kind
    variant = _create_variant(client, variants[0]["question_id"], sheet["quiz_id"])
    assert variant.status_code == 201
    variant_sheet = variant.json()
    assert variant_sheet["questions"][0]["variant_kind"] is None
    assert variant_sheet["questions"][0]["question_id"] != variants[0]["question_id"]



def test_frozen_network_quiz_excludes_all_questions_on_the_sheet(client):
    quiz_id = "bank-cn-" + "c" * 32
    bank = get_question_store()
    ids = ["NET007", "NET021", "NET001"]
    quiz._save_generated(quiz_id, {
        "title": "网络旧题卷",
        "questions": [bank.get_question(qid).model_dump(include=quiz.SNAPSHOT_FIELDS) for qid in ids],
    })
    sheet = client.get(f"/api/quiz/{quiz_id}").json()
    assert all(card["variant_kind"] is None for card in sheet["questions"])
    for qid in ids[:2]:
        response = _create_variant(client, qid, quiz_id)
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "quiz_variant_unavailable"


def test_generate_network_quiz_keeps_an_available_peer_outside_the_sheet(client, monkeypatch):
    priorities = {"NET007": 0, "NET021": 1, "NET001": 2}
    monkeypatch.setattr(quiz, "sample", lambda items, count: sorted(
        items, key=lambda item: priorities.get(item.question_id, 3)
    )[:count])

    response = client.post("/api/quiz/generate", json={"subject": "cn", "question_count": 3})
    assert response.status_code == 201
    sheet = response.json()
    ids = {question["question_id"] for question in sheet["questions"]}
    assert len(ids) == 3
    assert len(ids & {"NET007", "NET021"}) == 1
    seed = next(question for question in sheet["questions"] if question["variant_kind"] == "bank")
    variant = _create_variant(client, seed["question_id"], sheet["quiz_id"])
    assert variant.status_code == 201
    assert variant.json()["questions"][0]["question_id"] not in ids
