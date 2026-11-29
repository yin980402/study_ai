from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, BaseMessage

from .config import Settings


class EchoChatModel:
    async def ainvoke(self, input: Any, config: Any = None, **kwargs: Any) -> AIMessage:
        messages: list[BaseMessage] = []

        if hasattr(input, "to_messages"):
            messages = input.to_messages()
        elif isinstance(input, list):
            messages = input

        human_messages = [m for m in messages if getattr(m, "type", "") == "human"]
        last_text = human_messages[-1].content if human_messages else ""
        reply = (
            f"（离线回声模式）我收到了：「{last_text}」。"
            f"本轮共注入 {len(messages)} 条消息（含系统规则、示例和历史）。"
            "把 LLM_MODE 改回 ollama 后，这里就是 qwen 的真实回答。"
        )
        return AIMessage(content=reply)

def create_model(settings: Settings):
    if settings.llm_mode == "echo":
        return EchoChatModel()

    from langchain_ollama import ChatOllama

    return ChatOllama(
        model=settings.chat_model,
        base_url=settings.ollama_base_url,
        temperature=settings.temperature,
        top_p=settings.top_p,
        num_ctx=settings.num_ctx,
        num_predict=settings.max_output_tokens,
    )
