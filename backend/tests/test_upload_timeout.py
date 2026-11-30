"""β 资料提取：60 秒超时、受控慢响应与测试钩子的用例。

为避免 pytest 真实等待 60 秒，这里通过 dependency override 把超时上限调小，
再用 X-Parse-Delay-Seconds（需开启 parse_test_hook_enabled）注入延迟：
- 延迟 < 超时：正常返回 200；
- 延迟 > 超时：返回 504 parse_timeout；
- 钩子关闭：请求头不生效，不被延迟。
真实 40s/60s 时长的浏览器实测见 docs/upload-api.md 与验收记录。
"""

from __future__ import annotations

from threading import BoundedSemaphore, Event

import pytest
from fastapi.testclient import TestClient

import app.api.upload as upload_route
from main import app
from app.core.config import Settings, get_settings


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


def _hook_settings(*, timeout: float, hook_enabled: bool) -> Settings:
    settings = Settings()
    settings.parse_timeout_seconds = timeout
    settings.parse_test_hook_enabled = hook_enabled
    return settings


def test_slow_response_within_timeout_succeeds(client: TestClient):
    # 超时 0.8s，注入 0.2s 延迟：应在窗口内完成并返回 200。
    settings = _hook_settings(timeout=0.8, hook_enabled=True)
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        resp = client.post(
            "/api/upload",
            files={"file": ("note.txt", "慢响应正文".encode(), "text/plain")},
            headers={"X-Parse-Delay-Seconds": "0.2"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert "慢响应正文" in body["extracted_text"]
        assert body["failure_details"] == []
    finally:
        app.dependency_overrides.clear()


def test_response_beyond_timeout_returns_504(client: TestClient):
    # 超时 0.3s，注入 0.8s 延迟：触发超时，返回 504 与 parse_timeout 业务码。
    settings = _hook_settings(timeout=0.3, hook_enabled=True)
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        resp = client.post(
            "/api/upload",
            files={"file": ("big.pdf", b"%PDF-1.4 dummy", "application/pdf")},
            headers={"X-Parse-Delay-Seconds": "0.8"},
        )
        assert resp.status_code == 504
        detail = resp.json()["detail"]
        assert detail["code"] == "parse_timeout"
        assert "重试" in detail["message"]
    finally:
        app.dependency_overrides.clear()


def test_disabled_hook_ignores_delay_header(client: TestClient):
    # 钩子关闭：即使带延迟头也不生效，请求立即处理。
    settings = _hook_settings(timeout=0.3, hook_enabled=False)
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        resp = client.post(
            "/api/upload",
            files={"file": ("note.txt", "即时正文".encode(), "text/plain")},
            headers={"X-Parse-Delay-Seconds": "0.8"},
        )
        assert resp.status_code == 200
        assert "即时正文" in resp.json()["extracted_text"]
    finally:
        app.dependency_overrides.clear()


def test_timed_out_parse_keeps_its_worker_slot(client: TestClient, monkeypatch):
    settings = _hook_settings(timeout=0.3, hook_enabled=False)
    app.dependency_overrides[get_settings] = lambda: settings
    entered = Event()
    finish = Event()

    def parse(filename, content, _delay):
        if filename == "slow.txt":
            entered.set()
            finish.wait(3)
        return content.decode(), []

    monkeypatch.setattr(upload_route, "parse_content", parse)
    monkeypatch.setattr(upload_route, "_PARSE_SLOTS", BoundedSemaphore(1), raising=False)
    try:
        timed_out = client.post("/api/upload", files={"file": ("slow.txt", b"slow")})
        assert timed_out.status_code == 504
        assert entered.is_set()
        busy = client.post("/api/upload", files={"file": ("fast.txt", b"fast")})
        assert busy.status_code == 503
        assert busy.json()["detail"]["code"] == "parse_busy"
    finally:
        finish.set()
        app.dependency_overrides.clear()


def test_invalid_delay_header_is_ignored(client: TestClient):
    # 非法 / 越界延迟头按 0 处理，不影响正常解析。
    settings = _hook_settings(timeout=0.3, hook_enabled=True)
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        for bad in ("not-a-number", "-1", "999"):
            resp = client.post(
                "/api/upload",
                files={"file": ("note.txt", "正文".encode(), "text/plain")},
                headers={"X-Parse-Delay-Seconds": bad},
            )
            assert resp.status_code == 200
    finally:
        app.dependency_overrides.clear()
