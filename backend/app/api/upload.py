"""POST /api/upload —— 资料上传解析，返回提取文本与失败项。

契约以 Apifox 为准：请求 form-data 键名 file；响应 task_id / extracted_text / failure_details。

β 改造（高一鹏）：
- 同步解析放到线程池，避免大 PDF 提取阻塞事件循环；
- 解析受 PARSE_TIMEOUT_SECONDS（默认 60s）约束，超时返回 504 parse_timeout，前端可重试；
- 测试钩子默认关闭，开启后接受 X-Parse-Delay-Seconds 注入受控延迟。
"""

from __future__ import annotations

import logging
import uuid
from threading import BoundedSemaphore
from typing import Annotated

import anyio
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from app.core.config import Settings, get_settings
from app.schemas.upload import UploadResponse
from app.services.parsing import parse_content

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["upload"])

# 测试钩子可注入延迟的独立硬上限（秒），仅在 PARSE_TEST_HOOK_ENABLED 开启时生效。
_HOOK_DELAY_CAP_SECONDS = 90.0
# 请求超时后同步解析可能仍在运行。工作线程退出时才归还解析名额。
_PARSE_SLOTS = BoundedSemaphore(4)


class _ParseBusyError(Exception):
    pass


def _parse_with_slot(filename: str, content: bytes, delay: float) -> tuple[str, list[str]]:
    if not _PARSE_SLOTS.acquire(blocking=False):
        raise _ParseBusyError
    try:
        return parse_content(filename, content, delay)
    finally:
        _PARSE_SLOTS.release()


def _ext_of(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot >= 0 else ""


def _hook_delay(request: Request, settings: Settings) -> float:
    """读取受控慢响应测试钩子；未开启或参数非法时一律按 0 处理。"""
    if not settings.parse_test_hook_enabled:
        return 0.0
    raw = request.headers.get("x-parse-delay-seconds", "").strip()
    if not raw:
        return 0.0
    try:
        delay = float(raw)
    except ValueError:
        return 0.0
    # 允许注入「超过解析超时」的延迟，否则无法验证超时路径；
    # 仅用独立硬上限防止极端滥用，不与 parse_timeout_seconds 绑定。
    return delay if 0.0 <= delay <= _HOOK_DELAY_CAP_SECONDS else 0.0


@router.post("/upload", response_model=UploadResponse)
async def upload(
    file: Annotated[UploadFile, File(...)],
    settings: Annotated[Settings, Depends(get_settings)],
    request: Request,
) -> UploadResponse:
    filename = file.filename or "file"
    ext = _ext_of(filename)

    if ext not in settings.allowed_upload_extensions:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"code": "unsupported_type", "message": f"不支持的文件类型：{ext or '未知'}"},
        )

    content = await file.read()
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "empty_file", "message": "文件为空"},
        )
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(
            # 直接用数字：starlette 不同版本对 413 的常量命名有 REQUEST_ENTITY_TOO_LARGE
            # 与 CONTENT_TOO_LARGE 之分，数值语义一致。
            status_code=413,
            detail={
                "code": "file_too_large",
                "message": f"文件超过大小限制（上限 {settings.max_upload_bytes // (1024 * 1024)}MB）",
            },
        )

    task_id = "task_" + uuid.uuid4().hex[:12]
    delay = _hook_delay(request, settings)
    started = anyio.current_time()
    try:
        with anyio.fail_after(settings.parse_timeout_seconds):
            # abandon_on_cancel：同步解析无法被强制中断，超时后立即放弃等待并返回 504，
            # 后台线程跑完的结果被丢弃（parse_content 为纯计算、无副作用），保证超时真正生效。
            extracted_text, failures = await anyio.to_thread.run_sync(
                _parse_with_slot, filename, content, delay, abandon_on_cancel=True
            )
    except _ParseBusyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "parse_busy",
                "message": "资料提取繁忙，请稍后重新选取文件",
            },
        ) from None
    except TimeoutError:
        elapsed = anyio.current_time() - started
        logger.warning(
            "upload timeout task_id=%s ext=%s elapsed=%.1fs limit=%.0fs",
            task_id, ext, elapsed, settings.parse_timeout_seconds,
        )
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={
                "code": "parse_timeout",
                "message": f"资料提取超过 {settings.parse_timeout_seconds:.0f} 秒未完成，请重试",
            },
        )

    logger.info(
        "upload task_id=%s ext=%s bytes=%d failures=%d",
        task_id, ext, len(content), len(failures),
    )
    return UploadResponse(
        task_id=task_id,
        extracted_text=extracted_text,
        failure_details=failures,
    )
