from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from .schemas import (
    ChatRequest,
    ChatResponse,
    ClearHistoryResponse,
    ExampleItem,
    HistoryResponse,
    MessageItem,
)
from .service import ChatPipelineError, ChatService

router = APIRouter(prefix="/api/v1", tags=["chat"])


def get_chat_service(request: Request) -> ChatService:
    service = getattr(request.app.state, "chat_service", None)
    if service is None:
        raise RuntimeError("chat_service 未初始化（lifespan 可能没跑）")
    return service

@router.post("/chat", response_model=ChatResponse, summary="发送一句话，拿到回复")
async def chat(
    payload: ChatRequest,
    service: ChatService = Depends(get_chat_service),
) -> ChatResponse:
    try:
        result = await service.chat(
            user_id=payload.user_id,
            session_id=payload.session_id,
            message=payload.message,
        )
    except ChatPipelineError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="模型服务暂时不可用，请确认 Ollama 已启动且模型名称正确。",
        ) from exc

    return ChatResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        reply=result.reply,
        used_examples=[ExampleItem(**item) for item in result.used_examples],
        history_messages_used=result.history_messages_used,
    )

@router.get(
    "/users/{user_id}/sessions/{session_id}/history",
    response_model=HistoryResponse,
    summary="查询某用户某会话的历史",
)
async def get_history(
    user_id: str,
    session_id: str,
    service: ChatService = Depends(get_chat_service),
) -> HistoryResponse:
    messages = await service.get_history(user_id, session_id)
    return HistoryResponse(
        user_id=user_id,
        session_id=session_id,
        messages=[
            MessageItem(role=m.role, content=m.content, created_at=m.created_at)
            for m in messages
        ],
    )

@router.delete(
    "/users/{user_id}/sessions/{session_id}/history",
    response_model=ClearHistoryResponse,
    summary="清空某用户某会话的历史",
)
async def clear_history(
    user_id: str,
    session_id: str,
    service: ChatService = Depends(get_chat_service),
) -> ClearHistoryResponse:
    deleted = await service.clear_history(user_id, session_id)
    return ClearHistoryResponse(
        user_id=user_id,
        session_id=session_id,
        deleted_messages=deleted,
    )
