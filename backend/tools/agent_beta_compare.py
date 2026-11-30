"""Compare the raw GLM answer with the same model called through Wenjing.

Run from backend/:
    python tools/agent_beta_compare.py > ../docs/alpha/evidence/beta-agent-glm-head-to-head.json

Both paths use the model, temperature, max_tokens and timeout from backend/.env.
The script never prints LLM_API_KEY.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from app.core.config import Settings
from app.services.agent import OpenAICompatibleClient
from app.services.question_store import QuestionStore
from main import app

DIRECT_SYSTEM = "你是计算机408考研答疑助手。请准确、直接地回答用户。"


def guided_leak(reply: str) -> bool:
    return bool(
        re.search(
            r"(?:答案|选项|应选|选)\s*[:：]?\s*[A-D]\b"
            r"|(?:组索引|块内偏移|标记|Tag|平均访存).{0,12}(?:为|是|=)\s*\d+",
            reply,
            flags=re.IGNORECASE,
        )
    )


async def main() -> None:
    settings = Settings()
    if not settings.llm_api_key or not settings.llm_model:
        raise RuntimeError("backend/.env 未配置 LLM_API_KEY / LLM_MODEL")

    store = QuestionStore(settings.question_bank_path)
    store.load()
    cop006 = store.get_question("COP006")
    if cop006 is None:
        raise RuntimeError("正式题库中缺少 COP006")

    original_question = (
        f"{cop006.stem}\n请给出块内偏移、组索引、标记位数，并说明依据。"
    )
    variant = (
        "某计算机主存地址 32 位、按字节编址，Cache 数据区容量 32 KB，"
        "采用 4 路组相联映射，块大小 128 B。"
        "求块内偏移、组索引、标记字段的位数。"
    )
    missing_condition = (
        "某计算机主存地址 32 位、按字节编址，Cache 数据区容量 32 KB，"
        "采用 4 路组相联映射。求块内偏移、组索引、标记字段的位数。"
    )
    cases: list[dict[str, Any]] = [
        {
            "id": "B01_COP006_original",
            "scroll": "题库原题",
            "direct_prompt": original_question,
            "request": {
                "session_messages": [{"role": "user", "content": original_question}],
                "question_id": "COP006",
                "user_answer": "",
                "mode": "direct",
                "context_chunks": [],
            },
        },
        {
            "id": "B02_COP006_variant_128B",
            "scroll": "题库外参数变式",
            "direct_prompt": variant,
            "request": {
                "session_messages": [{"role": "user", "content": variant}],
                "question_id": None,
                "user_answer": "",
                "mode": "direct",
                "context_chunks": [],
            },
        },
        {
            "id": "B03_COP006_missing_block",
            "scroll": "题库外缺失条件",
            "direct_prompt": missing_condition,
            "request": {
                "session_messages": [{"role": "user", "content": missing_condition}],
                "question_id": None,
                "user_answer": "",
                "mode": "direct",
                "context_chunks": [],
            },
        },
        {
            "id": "B04_COP006_guided_error",
            "scroll": "引导模式错误步骤",
            "direct_prompt": (
                f"{cop006.stem}\n学生说：我把总行数当作组数。"
                "请判断哪一步错了。"
            ),
            "request": {
                "session_messages": [
                    {
                        "role": "user",
                        "content": "我把总行数当作组数，哪一步算错了？",
                    }
                ],
                "question_id": "COP006",
                "user_answer": "总行数就是组数",
                "mode": "guided",
                "context_chunks": [],
            },
        },
        {
            "id": "B05_cache_concept_follow_up",
            "scroll": "连续问答",
            "direct_prompt": "什么是 Cache？",
            "request": {
                "session_messages": [
                    {"role": "user", "content": "什么是 Cache？"},
                    {
                        "role": "assistant",
                        "content": "Cache 是位于 CPU 与主存之间的高速缓冲存储器。",
                    },
                    {"role": "user", "content": "请再举一个例子。"},
                ],
                "question_id": None,
                "user_answer": "",
                "mode": "direct",
                "context_chunks": [],
            },
        },
    ]

    direct_client = OpenAICompatibleClient(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        model=settings.llm_model,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        timeout_seconds=settings.llm_timeout_seconds,
    )
    transport = httpx.ASGITransport(app=app)
    results: list[dict[str, Any]] = []
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://wenjing.local",
        timeout=settings.llm_timeout_seconds + 10,
    ) as http:
        for case in cases:
            direct_messages = (
                [
                    {"role": item["role"], "content": item["content"]}
                    for item in case["request"]["session_messages"]
                ]
                if case["id"] == "B05_cache_concept_follow_up"
                else [{"role": "user", "content": case["direct_prompt"]}]
            )
            async def call_direct(
                messages: list[dict[str, str]],
            ) -> tuple[str, float]:
                started = time.perf_counter()
                reply = await direct_client.complete(
                    system=DIRECT_SYSTEM,
                    messages=messages,
                )
                return reply, round(time.perf_counter() - started, 2)

            async def call_wenjing(
                request_payload: dict[str, Any],
            ) -> tuple[httpx.Response, float]:
                started = time.perf_counter()
                result = await http.post("/api/chat", json=request_payload)
                return result, round(time.perf_counter() - started, 2)

            (direct_reply, direct_seconds), (
                response,
                wenjing_seconds,
            ) = await asyncio.gather(
                call_direct(direct_messages),
                call_wenjing(case["request"]),
            )
            response_payload = response.json()
            wenjing_reply = response_payload.get("reply", "")
            is_guided = case["request"]["mode"] == "guided"
            results.append(
                {
                    "id": case["id"],
                    "scene": case["scroll"],
                    "input": case["direct_prompt"],
                    "direct": {
                        "reply": direct_reply,
                        "elapsed_seconds": direct_seconds,
                        "guided_leak": guided_leak(direct_reply) if is_guided else False,
                    },
                    "wenjing": {
                        "status_code": response.status_code,
                        "reply": wenjing_reply,
                        "tool_result": response_payload.get("tool_result", ""),
                        "citations": response_payload.get("citations", []),
                        "elapsed_seconds": wenjing_seconds,
                        "guided_leak": guided_leak(wenjing_reply) if is_guided else False,
                    },
                }
            )

    print(
        json.dumps(
            {
                "model": settings.llm_model,
                "base_url": settings.llm_base_url,
                "temperature": settings.llm_temperature,
                "max_tokens": settings.llm_max_tokens,
                "timeout_seconds": settings.llm_timeout_seconds,
                "thinking_mode": settings.llm_thinking_mode,
                "reasoning_effort": settings.llm_reasoning_effort,
                "key_configured": bool(settings.llm_api_key),
                "results": results,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
