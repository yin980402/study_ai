from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Protocol

from langchain_core.messages import AIMessage

from .memory import ChatMemoryRepository, MemoryMessage
from .prompts import ChatPromptBuilder

logger = logging.getLogger(__name__)


class ChatModel(Protocol):
    async def ainvoke(self, input: Any, config: Any = None, **kwargs: Any) -> AIMessage: ...

class ChatPipelineError(RuntimeError):
    pass

@dataclass(frozen=True, slots=True)
class ChatResult:
    reply: str
    used_examples: tuple[dict[str, str], ...]
    history_messages_used: int

class ChatService:
    def __init__(
        self,
        prompt_builder: ChatPromptBuilder,
        model: ChatModel,
        memory: ChatMemoryRepository,
        history_limit: int,
    ) -> None:
        self._prompt_builder = prompt_builder
        self._model = model
        self._memory = memory
        self._history_limit = history_limit

        self._locks: dict[tuple[str, str], asyncio.Lock] = {}

    def _lock_for(self, user_id: str, session_id: str) -> asyncio.Lock:
        key = (user_id, session_id)
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
        return lock

    async def chat(self, user_id: str, session_id: str, message: str) -> ChatResult:
        async with self._lock_for(user_id, session_id):
            history = await asyncio.to_thread(
                self._memory.get_history, user_id, session_id, self._history_limit
            )

            try:
                prompt_result = await asyncio.to_thread(
                    self._prompt_builder.build, message, history
                )
                response = await self._model.ainvoke(prompt_result.prompt)
            except Exception as exc:
                logger.exception("对话流水线失败 user_id=%s session_id=%s", user_id, session_id)
                raise ChatPipelineError("选例或模型生成失败") from exc

            reply = _content_to_text(response.content)
            if not reply:
                raise ChatPipelineError("模型返回了空回复")

            await asyncio.to_thread(
                self._memory.append_exchange, user_id, session_id, message, reply
            )

        logger.info(
            "对话完成 user_id=%s session_id=%s 注入历史=%d 条",
            user_id, session_id, len(history),
        )
        return ChatResult(
            reply=reply,
            used_examples=prompt_result.used_examples,
            history_messages_used=len(history),
        )

    async def get_history(self, user_id: str, session_id: str) -> list[MemoryMessage]:
        return await asyncio.to_thread(
            self._memory.get_history, user_id, session_id, self._history_limit
        )

    async def clear_history(self, user_id: str, session_id: str) -> int:
        async with self._lock_for(user_id, session_id):
            return await asyncio.to_thread(self._memory.clear_session, user_id, session_id)

def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                text = block.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts).strip()
    return str(content).strip() if content is not None else ""
