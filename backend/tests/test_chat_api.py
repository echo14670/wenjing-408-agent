"""POST /api/chat 契约、引导模式、工具核验与冲突展示测试。"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import BACKEND_ROOT, Settings
from app.deps import get_chat_service
from app.services.agent import AgentService, LLMUpstreamError
from app.services.question_store import QuestionStore
from main import app


class FakeLLM:
    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.replies: list[str] = []
        self.completed_turns: list[list[dict[str, str]]] = []
        self.stream_parts: list[str] = []
        self.interrupt_stream = False
        self.system = ""
        self.messages: list[dict[str, str]] = []
        self.api_keys: list[str] = []

    async def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, str]],
    ) -> str:
        self.system = system
        self.messages = messages
        self.completed_turns.append(messages)
        return self.replies.pop(0) if self.replies else self.reply

    async def stream(
        self, *, system: str, messages: list[dict[str, str]]
    ) -> AsyncIterator[str]:
        self.system = system
        self.messages = messages
        for part in self.stream_parts:
            yield part
        if self.interrupt_stream:
            raise LLMUpstreamError("模型回复中断。")


@pytest.fixture
def chat_client(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> Iterator[tuple[TestClient, FakeLLM]]:
    monkeypatch.setenv("LLM_API_KEY", "server-test-key")
    monkeypatch.setenv("LLM_MODEL", "deepseek-flash")
    bank = getattr(request, "param", "questions.sample.json")
    store = QuestionStore(BACKEND_ROOT / "data" / bank)
    store.load()
    fake = FakeLLM("建议先计算 Cache 行数，再计算组数和组索引位数。")
    service = AgentService(store=store, settings=Settings())
    service.set_client_factory(lambda api_key: fake)
    app.dependency_overrides[get_chat_service] = lambda: service
    with TestClient(app) as client:
        yield client, fake
    app.dependency_overrides.clear()


def chat_request(*, mode: str = "guided") -> dict:
    return {
        "session_messages": [
            {
                "role": "user",
                "content": "四路组相联 Cache 的组号为什么不是 2 位？",
            }
        ],
        "question_id": "Q001",
        "user_answer": "因为四路，所以组号占 2 位",
        "mode": mode,
        "context_chunks": ["Cache 行数 = 容量 ÷ 块大小。"],
    }


def user_variant_request(*turns: str, mode: str = "direct") -> dict:
    return {
        "session_messages": [{"role": "user", "content": turn} for turn in turns],
        "question_id": None,
        "mode": mode,
    }


@pytest.mark.parametrize("ways", ["0", "-4"])
def test_user_variant_rejects_nonpositive_associativity(chat_client, ways):
    client, fake = chat_client
    response = client.post("/api/chat", json=user_variant_request(
        f"主存地址32位，Cache容量32 KB，块大小64 B，{ways} 路组相联，求标记位数。",
    ))
    assert response.status_code == 200
    assert "相联路数" in response.json()["reply"]
    assert response.json()["tool_result"] == ""
    assert fake.completed_turns == []


def test_user_variant_tool_follows_explicit_missing_parameter(chat_client):
    client, _ = chat_client
    stem = "主存地址32位，cache容量32 KB，4路组相联，求块内偏移、组索引、标记位数。"
    response = client.post("/api/chat", json=user_variant_request(stem, "块大小是 128 B。"))
    assert response.status_code == 200
    assert "block_offset_bits: 7" in response.json()["tool_result"]


@pytest.mark.parametrize("follow_up", ["这一步为什么这么算？", "这个结果是怎么得出的？", "能详细解释一下吗？", "请再讲一遍。"])
def test_user_variant_keeps_calculation_for_contextual_follow_up(chat_client, follow_up):
    client, _ = chat_client
    stem = "主存地址32位，Cache容量32 KB，4路组相联，块大小64 B，求组索引位数。"
    payload = user_variant_request(stem, follow_up)
    payload["session_messages"].insert(1, {"role": "assistant", "content": "先算 Cache 的总行数。"})
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    assert "group_bits: 7" in response.json()["tool_result"]


@pytest.mark.parametrize("parameter_update", [
    "块大小改为 128 B。",
    "Cache 块大小改为 128 B。",
    "cache块大小改为128B",
    "如果 Cache 块大小改为 128 B 呢？",
    "块大小改为128B？",
])
def test_user_variant_recalculates_after_block_size_change(chat_client, parameter_update):
    client, _ = chat_client
    stem = "主存地址32位，Cache容量32 KB，4路组相联，块大小64 B，求组索引位数。"
    response = client.post("/api/chat", json=user_variant_request(stem, parameter_update))
    assert response.status_code == 200
    result = response.json()["tool_result"]
    assert "block_offset_bits: 7" in result
    assert "group_bits: 6" in result
    assert "tag_bits: 19" in result


@pytest.mark.parametrize("follow_up", [
    "Cache 和 TLB 有什么区别？",
    "能详细解释一下 TLB 吗？",
    "换个问题，Cache 的组数和 TLB 的表项数分别指什么？",
])
def test_user_variant_does_not_block_unrelated_follow_up(chat_client, follow_up):
    client, fake = chat_client
    stem = "主存地址32位，Cache容量32 KB，4路组相联，求标记位数。"
    response = client.post("/api/chat", json=user_variant_request(stem, follow_up))
    assert response.status_code == 200
    assert follow_up in fake.completed_turns[-1][-1]["content"]
    assert response.json()["tool_result"] == ""
    assert "用户原题（未在题库中核验）" not in response.json()["citations"]


@pytest.mark.parametrize("follow_up", ["我把总行数当组数，下一步呢？", "这一步为什么这么算？", "能详细解释一下吗？"])
def test_guided_variant_follow_up_still_hides_calculation_values(chat_client, follow_up):
    client, fake = chat_client
    fake.reply = "因此组索引为 7 位。"
    stem = "主存地址32位，Cache容量32 KB，4路组相联，块大小64 B，求组索引位数。"
    response = client.post("/api/chat", json=user_variant_request(
        stem, follow_up, mode="guided",
    ))
    assert response.status_code == 200
    assert "先不直接公布最终答案" in response.json()["reply"]
    assert response.json()["tool_result"] == ""


_LAYOUT_STEM = "主存地址32位，Cache容量32 KB，4路组相联，块大小64 B，求组索引位数。"


@pytest.mark.parametrize("mode", ["direct", "guided"])
def test_cache_explanation_follows_student_progress(chat_client, mode):
    client, fake = chat_client
    payload = user_variant_request(_LAYOUT_STEM, mode=mode)
    fake.reply = "先用容量除以块大小，得到 Cache 的总行数。"
    first = client.post("/api/chat", json=payload).json()
    payload["session_messages"].extend([
        {"role": "assistant", "content": first["reply"]},
        {"role": "user", "content": "我没听懂，能再讲一遍吗？"},
    ])
    fake.replies = ["因此组索引为 7 位。", "先找每组有几行，再想一想要怎么分组。"]

    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    body = response.json()
    if mode == "guided":
        assert body["reply"].endswith("先找每组有几行，再想一想要怎么分组。")
        assert body["tool_result"] == ""
    else:
        assert "group_bits: 7" in body["tool_result"]
    assert fake.messages[-2:] == payload["session_messages"][-2:]


def test_cache_changes_accumulate_and_survive_a_follow_up(chat_client):
    client, _ = chat_client
    payload = user_variant_request(
        _LAYOUT_STEM,
        "如果 Cache 块大小改为 128 B，组索引会变成多少位？",
    )
    first = client.post("/api/chat", json=payload)
    assert first.status_code == 200
    assert "group_bits: 6" in first.json()["tool_result"]
    payload["session_messages"].extend([
        {"role": "assistant", "content": first.json()["reply"]},
        {"role": "user", "content": "其他条件不变，Cache 容量改成 64 KB，相联路数改为 8 路。"},
    ])
    revised = client.post("/api/chat", json=payload)
    assert revised.status_code == 200
    result = revised.json()["tool_result"]
    assert "cache_lines: 512; sets: 64; group_bits: 6; associativity: 8;" in result
    assert "block_offset_bits: 7" in result
    payload["session_messages"].extend([
        {"role": "assistant", "content": revised.json()["reply"]},
        {"role": "user", "content": "我按你的分法算出了总行数，后面该怎么做？"},
    ])
    follow_up = client.post("/api/chat", json=payload)
    assert follow_up.status_code == 200
    assert follow_up.json()["tool_result"] == result


@pytest.mark.parametrize("opening_mapping, change", [
    ("直接映射", "如果改用 8 路组相联，组索引和标记位是多少？"),
    ("直接映射", "Cache 改用 8 路组相联，组索引和标记位是多少？"),
    ("全相联", "如果改用 8 路组相联，组索引和标记位是多少？"),
])
def test_cache_mapping_change_replaces_the_previous_layout(chat_client, opening_mapping, change):
    client, _ = chat_client
    stem = f"主存地址32位，Cache容量32 KB，块大小64 B，采用{opening_mapping}，求标记位。"
    response = client.post("/api/chat", json=user_variant_request(stem, change))
    assert response.status_code == 200
    tool_result = response.json()["tool_result"]
    assert "sets: 64; group_bits: 6; associativity: 8" in tool_result
    assert "tag_bits: 20" in tool_result
    assert "index_bits:" not in tool_result


def test_cache_mapping_can_change_back_to_direct(chat_client):
    client, _ = chat_client
    response = client.post("/api/chat", json=user_variant_request(
        _LAYOUT_STEM, "如果改用直接映射，索引和标记位是多少？",
    ))
    assert response.status_code == 200
    tool_result = response.json()["tool_result"]
    assert "index_bits: 9" in tool_result
    assert "tag_bits: 17" in tool_result
    assert "group_bits:" not in tool_result


def test_cache_follow_up_can_update_a_different_calculation_family(chat_client):
    client, _ = chat_client
    response = client.post("/api/chat", json=user_variant_request(
        "Cache 命中率 90%，Cache 访问时间 10 ns，未命中代价 100 ns，求平均访问时间。",
        "若命中率提高到 95%，其他条件不变，时间是多少？",
    ))
    assert response.status_code == 200
    assert "average_access_time_ns: 15;" in response.json()["tool_result"]


def test_cache_missing_block_size_accepts_an_unambiguous_short_answer(chat_client):
    client, _ = chat_client
    payload = user_variant_request("主存地址32位，Cache容量32 KB，4路组相联，求组索引。")
    first = client.post("/api/chat", json=payload)
    assert first.status_code == 200
    assert "缺少：块大小" in first.json()["reply"]
    payload["session_messages"].extend([
        {"role": "assistant", "content": first.json()["reply"]},
        {"role": "user", "content": "128 B"},
    ])
    second = client.post("/api/chat", json=payload)
    assert second.status_code == 200
    assert "group_bits: 6" in second.json()["tool_result"]


def test_cache_does_not_choose_between_conflicting_parameters(chat_client):
    client, fake = chat_client
    payload = user_variant_request(
        _LAYOUT_STEM, "块大小可能是 128 B 或 256 B，先用哪一个？",
    )
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    assert response.json()["tool_result"] == ""
    assert "缺少：块大小" in response.json()["reply"]
    assert fake.completed_turns == []
    payload["session_messages"].append({"role": "user", "content": "确定用 256 B。"})
    resolved = client.post("/api/chat", json=payload)
    assert resolved.status_code == 200
    assert "group_bits: 5" in resolved.json()["tool_result"]


def test_new_cache_problem_does_not_borrow_old_parameters(chat_client):
    client, fake = chat_client
    response = client.post("/api/chat", json=user_variant_request(
        _LAYOUT_STEM, "已知 Cache 容量为 16 KB，采用 2 路组相联，求组索引位数。",
    ))
    assert response.status_code == 200
    assert response.json()["tool_result"] == ""
    assert "缺少：块大小" in response.json()["reply"]
    assert fake.completed_turns == []


@pytest.mark.parametrize("new_topic", [
    "换道题吧，进程和线程怎么区分？",
    "能详细解释一下 TLB 吗？",
    "TCP 为什么要三次握手？",
    "已知页大小为 4 KB，虚拟地址 32 位，求页内偏移位数。",
])
def test_cache_topic_switch_stays_switched_after_an_elliptical_question(chat_client, new_topic):
    client, fake = chat_client
    payload = user_variant_request(_LAYOUT_STEM, new_topic, "那为什么要这样做？")
    payload["session_messages"].insert(1, {"role": "assistant", "content": "上道题的组索引是 7 位。"})
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    assert response.json()["tool_result"] == ""
    assert response.json()["citations"] == []
    assert fake.messages == payload["session_messages"][2:]


def test_older_cache_changes_are_available_to_the_guided_model(chat_client):
    client, fake = chat_client
    payload = user_variant_request(
        _LAYOUT_STEM, "块大小改为 128 B。", *["这个步骤我还是没弄明白。"] * 12,
        mode="guided",
    )
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    assert any("128 B" in message["content"] for message in fake.messages)
    assert "group_bits: 6" not in fake.system
    assert response.json()["tool_result"] == ""


def test_long_concept_follow_up_keeps_the_new_topic_in_model_history(chat_client):
    client, fake = chat_client
    new_topic = "进程和线程有什么区别？"
    payload = user_variant_request(
        _LAYOUT_STEM, new_topic, *["请把刚才那一步再说一遍。"] * 12,
    )
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    assert response.json()["tool_result"] == ""
    assert fake.messages[0]["content"] == new_topic
    assert all(message["content"] != _LAYOUT_STEM for message in fake.messages)


def test_cache_unknown_value_change_does_not_return_the_old_calculation(chat_client):
    client, fake = chat_client
    response = client.post("/api/chat", json=user_variant_request(
        _LAYOUT_STEM, "如果 Cache 容量增加，其余条件不变，还是这么算吗？",
    ))
    assert response.status_code == 200
    assert "缺少：Cache 容量" in response.json()["reply"]
    assert response.json()["tool_result"] == ""
    assert fake.completed_turns == []


def test_user_variant_asks_for_address_width_if_tag_is_requested(chat_client):
    client, fake = chat_client
    response = client.post("/api/chat", json=user_variant_request(
        "Cache容量32 KB，块大小64 B，4路组相联，求标记位数。",
    ))
    assert response.status_code == 200
    assert "主存地址位宽" in response.json()["reply"]
    assert response.json()["tool_result"] == ""
    assert fake.completed_turns == []


def test_user_variant_treats_explicit_miss_penalty_as_additional_time(chat_client):
    client, _ = chat_client
    response = client.post("/api/chat", json=user_variant_request(
        "Cache 命中率 90%，Cache 访问时间 10 ns，未命中代价 100 ns，求平均访问时间。",
    ))
    assert response.status_code == 200
    assert "average_access_time_ns: 20;" in response.json()["tool_result"]


def test_chat_response_matches_frozen_contract(
    chat_client: tuple[TestClient, FakeLLM],
) -> None:
    client, fake = chat_client
    response = client.post("/api/chat", json=chat_request(mode="direct"))

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"reply", "tool_result", "citations"}
    assert body["reply"] == fake.reply
    assert "group_bits: 8" in body["tool_result"]
    assert "题库题干：Q001" in body["citations"]
    assert any(item.startswith("确定性计算（cache_set_associative）") for item in body["citations"])
    assert "个人资料：用户提供的个人资料切片" in body["citations"]


def test_prompt_contains_question_answer_and_user_attempt(
    chat_client: tuple[TestClient, FakeLLM],
) -> None:
    client, fake = chat_client
    client.post("/api/chat", json=chat_request(mode="direct"))

    assert "题库答案：B" in fake.system
    assert "因为四路，所以组号占 2 位" in fake.system
    assert "Cache 行数 = 容量 ÷ 块大小" in fake.system


def test_guided_mode_hides_answer_from_prompt_and_output(
    chat_client: tuple[TestClient, FakeLLM],
) -> None:
    client, fake = chat_client
    fake.reply = "标准答案为 B，最终组号是 8 位。"
    response = client.post("/api/chat", json=chat_request(mode="guided"))

    assert response.status_code == 200
    assert "题库答案：B" not in fake.system
    assert "先不直接公布最终答案" in response.json()["reply"]
    assert "标准答案为 B" not in response.json()["reply"]


def test_explicit_reveal_allows_full_guided_answer(
    chat_client: tuple[TestClient, FakeLLM],
) -> None:
    client, fake = chat_client
    fake.reply = "标准答案为 B，组索引为 8 位。"
    payload = chat_request(mode="guided")
    payload["session_messages"].append(
        {
            "role": "user",
            "content": "我已主动选择查看答案，可以结合完整答案继续讲解。",
        }
    )
    response = client.post("/api/chat", json=payload)

    assert response.status_code == 200
    assert "题库答案：B" in fake.system
    assert "标准答案为 B" in response.json()["reply"]


def test_ai_bank_conflict_is_surfaced_in_reply(
    chat_client: tuple[TestClient, FakeLLM],
) -> None:
    client, fake = chat_client
    fake.reply = "答案：C。根据我的计算，组索引是 10 位。"
    response = client.post("/api/chat", json=chat_request(mode="direct"))

    assert response.status_code == 200
    reply = response.json()["reply"]
    assert "冲突提示" in reply
    assert "选项 C" in reply
    assert "题库答案 B" in reply


def test_miss_question_does_not_invent_bank_citation(
    chat_client: tuple[TestClient, FakeLLM],
) -> None:
    client, fake = chat_client
    fake.reply = "现有资料不足，请提供题干或补充个人资料。"
    payload = chat_request()
    payload["question_id"] = None
    payload["context_chunks"] = []
    payload["session_messages"] = [
        {"role": "user", "content": "一道完全未收录的概念题"}
    ]
    response = client.post("/api/chat", json=payload)

    assert response.status_code == 200
    assert response.json()["citations"] == []
    assert response.json()["tool_result"] == ""


def test_invalid_mode_rejected(chat_client: tuple[TestClient, FakeLLM]) -> None:
    client, _ = chat_client
    payload = chat_request()
    payload["mode"] = "lecture"
    assert client.post("/api/chat", json=payload).status_code == 422


def test_user_supplied_key_is_forwarded_to_factory(
    chat_client: tuple[TestClient, FakeLLM],
) -> None:
    client, _ = chat_client
    received: list[str] = []
    service = app.dependency_overrides[get_chat_service]()
    service.set_client_factory(
        lambda api_key: (
            received.append(api_key)
            or FakeLLM("已使用用户临时 Key 完成回答。")
        )
    )

    response = client.post(
        "/api/chat",
        headers={"X-User-LLM-Key": "user-key"},
        json=chat_request(mode="direct"),
    )

    assert response.status_code == 200
    assert received == ["user-key"]


@pytest.mark.parametrize(
    "reply",
    ["答案：C。", "正确答案为 B。", "因此组索引为 8 位。"],
)
def test_guided_response_hides_answers_and_tool_results(chat_client, reply):
    client, fake = chat_client
    fake.reply = reply
    response = client.post("/api/chat", json=chat_request(mode="guided"))
    assert response.status_code == 200
    body = response.json()
    assert body["tool_result"] == ""
    assert "先不直接公布最终答案" in body["reply"]
    assert "题库答案 B" not in body["reply"]
    assert "group_bits: 8" not in fake.system


def test_revealed_guided_response_keeps_tools_and_conflict(chat_client):
    client, fake = chat_client
    fake.reply = "答案：C。"
    payload = chat_request(mode="guided")
    payload["session_messages"].append({
        "role": "user", "content": "我已主动选择查看答案，可以结合完整答案继续讲解。"
    })
    body = client.post("/api/chat", json=payload).json()
    assert "group_bits: 8" in body["tool_result"]
    assert "题库答案 B" in body["reply"]


@pytest.mark.parametrize("answer_text", [
    "答案：C。",
    "### 结论\n\n答案：**C**。",
    "### 结论\n\n**C**。",
])
def test_direct_stream_sends_deltas_and_final_answer(chat_client, answer_text):
    client, fake = chat_client
    fake.stream_parts = [answer_text, "\n\n组号推导。"]
    response = client.post(
        "/api/chat", json=chat_request(mode="direct"),
        headers={"Accept": "application/x-ndjson"},
    )

    assert response.headers["content-type"].startswith("application/x-ndjson")
    deltas = [json.loads(line) for line in response.iter_lines()]
    assert [event["type"] for event in deltas] == ["delta", "delta", "done"]
    assert [event["text"] for event in deltas[:-1]] == [answer_text, "\n\n组号推导。"]
    final = deltas[-1]["response"]
    assert final["reply"].endswith(answer_text + "\n\n组号推导。")
    assert "冲突提示" in final["reply"]
    assert "group_bits: 8" in final["tool_result"]
    assert "题库题干：Q001" in final["citations"]
    assert "个人资料：用户提供的个人资料切片" in final["citations"]


def test_quiz_review_uses_graded_snapshot_and_selected_question(chat_client):
    client, fake = chat_client
    payload = user_variant_request("为什么组索引不是 8 位？")
    payload["context_chunks"] = ["与本次小测无关的个人资料"]
    payload["quiz_review"] = {
        "quiz_id": "co-memory-01", "version": "1", "attempt_id": "review-1",
        "question_id": "COP006", "answers": {"COP005": "A", "COP006": "B", "COP007": "B"},
    }
    fake.stream_parts = ["组索引是 7 位。"]
    response = client.post("/api/chat", json=payload, headers={"Accept": "application/x-ndjson"})

    assert response.status_code == 200
    events = [json.loads(line) for line in response.iter_lines()]
    assert events[0] == {"type": "delta", "text": "组索引是 7 位。"}
    assert "当前题：第 2 题（COP006）" in fake.system
    assert "本次得分：2 / 3" in fake.system
    assert "学生选择：B；正确选项：A" in fake.system
    assert "与本次小测无关的个人资料" not in fake.system
    assert fake.messages[-1]["content"] == "为什么组索引不是 8 位？"
    assert events[-1]["response"]["citations"] == ["小测题组：co-memory-01（版本 1）"]


def test_quiz_review_rejects_a_question_outside_the_sheet(chat_client):
    client, _ = chat_client
    payload = user_variant_request("为什么？")
    payload["quiz_review"] = {
        "quiz_id": "co-memory-01", "version": "1", "attempt_id": "review-1",
        "question_id": "DS001", "answers": {"COP005": "A", "COP006": "B", "COP007": "B"},
    }
    response = client.post("/api/chat", json=payload)
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "quiz_review_question"


def test_quiz_hint_uses_the_current_question_without_providing_its_key(chat_client):
    client, fake = chat_client
    fake.replies = ["标准答案为 A。", "先按块大小求块内偏移需要多少位。"]
    payload = {
        "mode": "guided",
        "session_messages": [{"role": "user", "content": "我暂选了 B，需要一个提示。"}],
        "quiz_hint": {"quiz_id": "co-memory-01", "version": "1", "question_id": "COP005"},
    }
    result = client.post("/api/chat", json=payload, headers={"Accept": "application/x-ndjson"})
    assert result.status_code == 200
    event, = [json.loads(line) for line in result.iter_lines()]
    assert event["type"] == "done"
    assert event["response"]["reply"] == "先按块大小求块内偏移需要多少位。"
    assert event["response"]["tool_result"] == ""
    assert "主存容量 1 GB" in fake.system
    assert "块内偏移 = log" not in fake.system
    assert "组相联映射" not in fake.system
    assert fake.messages[-1]["content"] == "我暂选了 B，需要一个提示。"
    payload["mode"] = "direct"
    assert client.post("/api/chat", json=payload).status_code == 422
    payload["mode"] = "guided"
    payload["quiz_hint"]["question_id"] = "DS001"
    assert client.post("/api/chat", json=payload).status_code == 404


def test_continue_stream_uses_partial_answer_and_preserves_its_prefix(chat_client):
    client, fake = chat_client
    payload = user_variant_request("请解释二叉树的前序遍历")
    prefix = "模型知识讲解：未命中题库，内容请结合教材核对。\n\n先访问根节点。"
    payload["continue_from"] = prefix
    suffix = "\n\n接着遍历左子树，然后遍历右子树。"
    fake.stream_parts = [suffix]

    response = client.post("/api/chat", json=payload, headers={"Accept": "application/x-ndjson"})

    assert response.status_code == 200
    delta, done = [json.loads(line) for line in response.iter_lines()]
    assert delta == {"type": "delta", "text": suffix}
    assert done["response"]["reply"] == prefix + suffix
    assert fake.messages[-2] == {"role": "assistant", "content": prefix}
    assert fake.messages[0]["content"] == payload["session_messages"][0]["content"]
    assert "只输出" in fake.system


def test_guided_stream_checks_answer_before_sending_chat(chat_client):
    client, fake = chat_client
    fake.reply = "标准答案为 B，最终组号是 8 位。"
    response = client.post(
        "/api/chat", json=chat_request(mode="guided"),
        headers={"Accept": "application/x-ndjson"},
    )

    events = [json.loads(line) for line in response.iter_lines()]
    assert [event["type"] for event in events] == ["done"]
    assert "标准答案为 B" not in events[0]["response"]["reply"]
    assert events[0]["response"]["tool_result"] == ""


def test_interrupted_stream_sends_error_without_final_answer(chat_client):
    client, fake = chat_client
    fake.stream_parts = ["暂时生成的内容"]
    fake.interrupt_stream = True
    response = client.post(
        "/api/chat", json=chat_request(mode="direct"),
        headers={"Accept": "application/x-ndjson"},
    )

    events = [json.loads(line) for line in response.iter_lines()]
    assert [event["type"] for event in events] == ["delta", "error"]
    assert events[-1]["status"] == 502
    assert events[-1]["detail"]["code"] == "llm_upstream_error"


def test_direct_solution_prompt_requires_a_visible_derivation(chat_client):
    client, fake = chat_client
    response = client.post("/api/chat", json=chat_request(mode="direct"))

    assert response.status_code == 200
    assert "### 结论" in fake.system
    assert "### 分步推导" in fake.system
    assert "### 校验与易错点" in fake.system
    assert "中间结果" in fake.system


@pytest.mark.parametrize(
    ("model_reply", "should_show"),
    [
        ("因此根节点是 `A`。你能用它把中序序列分成哪两段？", True),
        ("`A` 是根。它把中序序列分成了哪两段？", True),
        ("正确答案是 **A**。根节点是 `A`。", False),
        ("答案是（A）。", False),
        ("本题选 A，最后访问整棵树的根。", False),
        ("因此，选 A。", False),
        ("根据遍历规则，可以选 **A**。再核对左右子树。", False),
        ("选项 **A** 正确。", False),
        ("后序是 D → E → B → F → G → C → A。", False),
        ("遍历顺序为 DEBFGCA。根节点是 `A`。", False),
    ],
)
def test_guided_traversal_distinguishes_node_name_from_answer(
    chat_client, model_reply, should_show
):
    client, fake = chat_client
    fake.reply = model_reply
    payload = chat_request()
    payload["question_id"] = "Q007"
    payload["session_messages"] = [{"role": "user", "content": "我选择了 C，想知道下一步。"}]
    payload["user_answer"] = "C"
    payload["context_chunks"] = []

    response = client.post("/api/chat", json=payload)

    assert response.status_code == 200
    reply = response.json()["reply"]
    if should_show:
        assert reply.endswith(model_reply)
    else:
        assert "先不直接公布最终答案" in reply
        assert model_reply not in reply



@pytest.mark.parametrize("chat_client", ["questions.json"], indirect=True)
def test_guided_traversal_continues_after_student_splits_tree(chat_client):
    client, fake = chat_client
    first_hint = "取先序的第一个节点作根。它把中序分成了哪两段？"
    next_hint = (
        "**提示** 以 A 为界拆出的 DBE 和 CF 都正确。所以左子树的节点数是 3。\n\n"
        "**下一步** 从先序的根后数 3 个节点，哪一段属于左子树？"
    )
    fake.replies = [first_hint, next_hint]
    payload = {
        "mode": "guided",
        "question_id": "DS007",
        "user_answer": "C",
        "session_messages": [
            {"role": "user", "content": "求这棵二叉树的后序遍历。"},
            {"role": "user", "content": "先序遍历序列为 ABDECF，中序遍历序列为 DBEACF。先求出根节点"},
        ],
    }
    first = client.post("/api/chat", json=payload)
    assert first.status_code == 200
    assert first.json()["reply"].endswith(first_hint)
    current_step = {"role": "user", "content": "根是A。中序遍历中根左边是DBE，右边是CF"}
    payload["session_messages"].extend([
        {"role": "assistant", "content": first.json()["reply"]},
        current_step,
    ])

    second = client.post("/api/chat", json=payload)
    assert second.status_code == 200
    assert second.json()["reply"].endswith(next_hint)
    assert fake.messages[-1] == current_step
    assert fake.messages[-2] == payload["session_messages"][-2]
    assert len(fake.completed_turns) == 2


def test_blocked_guided_reply_recovers_from_the_current_step(chat_client):
    client, fake = chat_client
    next_hint = "你的行数算对了。现在用路数把这些行分组，应该做乘法还是除法？"
    fake.replies = ["标准答案为 B，组索引是 8 位。", next_hint]
    payload = chat_request()
    payload["session_messages"].extend([
        {"role": "assistant", "content": "先用容量除以块大小，你得到多少行？"},
        {"role": "user", "content": "有 1024 行。"},
    ])

    response = client.post("/api/chat", json=payload)
    assert response.status_code == 200
    assert response.json()["reply"] == next_hint
    assert response.json()["tool_result"] == ""
    assert fake.completed_turns == [payload["session_messages"], payload["session_messages"]]
