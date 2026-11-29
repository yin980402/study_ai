from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):


    model_config = ConfigDict(str_strip_whitespace=True)

    user_id: str = Field(min_length=1, max_length=128, description="用户标识，用于多用户隔离")
    session_id: str = Field(min_length=1, max_length=128, description="会话标识，同一用户可开多个会话")
    message: str = Field(min_length=1, max_length=8000, description="本轮用户输入")

    @field_validator("user_id", "session_id", "message")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("不能是空白字符串")
        return value

class ExampleItem(BaseModel):
    question: str
    answer: str

class ChatResponse(BaseModel):
    user_id: str
    session_id: str
    reply: str = Field(description="助手回复正文")
    used_examples: list[ExampleItem] = Field(description="本轮实际选中的示例，便于观察选例是否生效")
    history_messages_used: int = Field(description="本轮拼进提示词的历史消息条数")

class MessageItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    created_at: str = Field(description="ISO8601 时间戳（UTC）")

class HistoryResponse(BaseModel):
    user_id: str
    session_id: str
    messages: list[MessageItem]

class ClearHistoryResponse(BaseModel):
    user_id: str
    session_id: str
    deleted_messages: int = Field(description="实际删除的消息条数")

class HealthResponse(BaseModel):
    status: Literal["ok"]
    chat_model: str
    embedding_model: str
