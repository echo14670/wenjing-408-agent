"""/api/chat 出入参模型，严格对齐 Apifox 冻结契约。

请求：
    session_messages: [{role, content}]
    question_id
    user_answer
    mode: direct | guided
    context_chunks: string[]
    continue_from: string（可选，已生成的回答）
    quiz_review: QuizReviewRequest（可选，交卷后的复盘上下文）
    quiz_hint: QuizHintRequest（可选，交卷前的单题提示）

响应：
    reply, tool_result, citations
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.quiz import QuizHintRequest, QuizReviewRequest

ChatMode = Literal["direct", "guided"]
ChatRole = Literal["user", "assistant"]


class SessionMessage(BaseModel):
    role: ChatRole
    content: str = Field(..., min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    session_messages: list[SessionMessage] = Field(..., min_length=1, max_length=30)
    # 前端在 miss 场景会传 null，因此这里兼容空值；字段名仍严格使用 question_id。
    question_id: str | None = Field(default=None, max_length=128)
    user_answer: str = Field(default="", max_length=4000)
    mode: ChatMode
    context_chunks: list[str] = Field(default_factory=list, max_length=20)
    continue_from: str = Field(default="", max_length=100_000)
    quiz_review: QuizReviewRequest | None = None
    quiz_hint: QuizHintRequest | None = None

    @model_validator(mode="after")
    def validate_quiz_hint(self) -> ChatRequest:
        if self.quiz_hint is not None and (self.mode != "guided" or self.quiz_review is not None):
            raise ValueError("交卷前的单题提示必须使用引导模式")
        return self

    @field_validator("question_id")
    @classmethod
    def normalize_question_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class ChatResponse(BaseModel):
    reply: str
    tool_result: str
    citations: list[str]
