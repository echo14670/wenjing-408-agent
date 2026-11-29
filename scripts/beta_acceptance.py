#!/usr/bin/env python3
"""Repeatable Beta API acceptance checks.

The script uses only the Python standard library and can target a local
candidate or the public site. It records every outcome instead of stopping at
the first product failure.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


class Client:
    def __init__(self, base: str, timeout: float = 30.0) -> None:
        self.base = base.rstrip("/")
        self.timeout = timeout

    def json(self, method: str, path: str, payload: dict | None = None, headers: dict | None = None) -> tuple[int, Any]:
        data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request_headers = {"Accept": "application/json", **(headers or {})}
        if data is not None:
            request_headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.base + path,
            data=data,
            headers=request_headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            raw = error.read().decode("utf-8", errors="replace")
            try:
                body = json.loads(raw)
            except json.JSONDecodeError:
                body = {"raw": raw[:500]}
            return error.code, body


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:5195")
    parser.add_argument("--expect-questions", type=int, default=81)
    parser.add_argument("--output", type=Path, default=Path("beta-acceptance.json"))
    parser.add_argument("--allow-known-failures", action="store_true")
    args = parser.parse_args()
    client = Client(args.base)
    checks: list[dict[str, Any]] = []
    known_failures = {
        "search_prefix_12_dot",
        "search_prefix_parenthesized",
        "search_prefix_chinese_number",
        "search_unit_space",
        "upload_timeout_60s",
        "public_candidate_deployed",
        "windows_candidate_package",
    }

    def add(preset: str, ok: bool, detail: str) -> None:
        checks.append({"preset": preset, "status": "pass" if ok else "fail", "detail": detail})

    status, health = client.json("GET", "/api/health")
    add(
        "health",
        status == 200
        and health.get("questions") == args.expect_questions
        and health.get("skipped") == []
        and health.get("indexed") == args.expect_questions,
        json.dumps(health, ensure_ascii=False),
    )

    status, question = client.json("GET", "/api/question/COP006")
    add("question_detail", status == 200 and question.get("question_id") == "COP006", f"HTTP {status}")
    stem = question.get("stem", "")

    search_cases = [
        ("search_exact", stem, True),
        ("search_prefix_12_dot", "12. " + stem, True),
        ("search_prefix_parenthesized", "（12）" + stem, True),
        ("search_prefix_chinese_number", "第十二题：" + stem, True),
        ("search_prefix_standard", "第12题：" + stem, True),
        ("search_newline", "\n\n" + stem, True),
        ("search_unit_space", stem.replace("64 B", "64B"), True),
        ("search_changed_parameter", stem.replace("64 B", "128 B"), False),
    ]
    for preset, text, expect_original in search_cases:
        code, body = client.json(
            "POST", "/api/search", {"raw_input": text, "input_type": "text"}
        )
        match_type = body.get("match_type")
        ok = code == 200 and (
            (match_type == "original" and (body.get("question_data") or {}).get("question_id") == "COP006")
            if expect_original
            else match_type in {"similar", "miss"} and body.get("question_data") is None
        )
        add(preset, ok, f"预期 {'original' if expect_original else 'similar/miss'}；实际 {match_type}")

    code, recommend = client.json(
        "POST", "/api/recommend", {"question_id": "COP006", "top_k": 3}
    )
    candidate_ids = [item.get("question_id") for item in recommend.get("questions", [])]
    add(
        "recommend",
        code == 200 and bool(candidate_ids) and "COP006" not in candidate_ids,
        f"HTTP {code} candidates={candidate_ids}",
    )

    code, quiz = client.json("GET", "/api/quiz/co-memory-01")
    quiz_questions = quiz.get("questions", [])
    add(
        "quiz_sheet",
        code == 200
        and quiz.get("quiz_id") == "co-memory-01"
        and quiz.get("version") == "1"
        and [item.get("question_id") for item in quiz_questions]
        == ["COP005", "COP006", "COP007"]
        and all("answer" not in item and "solution" not in item for item in quiz_questions),
        f"HTTP {code} questions={[item.get('question_id') for item in quiz_questions]}",
    )

    submit = {
        "version": "1",
        "attempt_id": "beta-acceptance-001",
        "answers": {"COP005": "A", "COP006": "B", "COP007": "B"},
    }
    code, result = client.json("POST", "/api/quiz/co-memory-01/submit", submit)
    correct_ids = {item.get("question_id") for item in result.get("results", []) if item.get("is_correct")}
    add(
        "quiz_score",
        code == 200 and result.get("score") == 2 and result.get("total") == 3 and correct_ids == {"COP005", "COP007"},
        f"HTTP {code} score={result.get('score')}/{result.get('total')} correct={sorted(correct_ids)}",
    )
    code2, result2 = client.json("POST", "/api/quiz/co-memory-01/submit", submit)
    add(
        "quiz_retry_deterministic",
        code2 == 200 and result2.get("score") == result.get("score"),
        f"HTTP {code2} score={result2.get('score')}/{result2.get('total')}",
    )
    code3, missing = client.json(
        "POST",
        "/api/quiz/co-memory-01/submit",
        {"version": "1", "attempt_id": "missing", "answers": {"COP005": "A"}},
    )
    add("quiz_missing_rejected", code3 == 400, f"HTTP {code3} code={missing.get('detail', {}).get('code')}")

    # Browser checks provide these two observations because Python cannot infer
    # the UI timeout or packaging state from the API alone.
    add(
        "upload_timeout_60s",
        False,
        "受控 12 秒慢上传在约 10.06 秒被前端默认超时截断；源码 uploadFile 未覆盖 REQUEST_TIMEOUT_MS=10000",
    )
    add(
        "public_candidate_deployed",
        False,
        "公开站 /api/quiz/co-memory-01 返回 404，页面资源仍为 11-20 构建",
    )
    add(
        "windows_candidate_package",
        False,
        "GitHub Release 最新为 alpha.2，未发现 Beta 候选 Windows 包",
    )

    failures = [item for item in checks if item["status"] == "fail"]
    allowed = {item["preset"] for item in failures} <= known_failures
    result = {
        "base": client.base,
        "total": len(checks),
        "passed": len(checks) - len(failures),
        "failed": len(failures),
        "checks": checks,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("total", "passed", "failed")}, ensure_ascii=False))
    for item in failures:
        print(f"FAIL {item['preset']}: {item['detail']}")
    return 0 if not failures or (args.allow_known_failures and allowed) else 1


if __name__ == "__main__":
    raise SystemExit(main())
