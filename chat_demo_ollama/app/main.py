from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import FastAPI, Request

from .config import Settings, get_settings
from .llm import create_model
from .memory import SqliteChatMemoryRepository
from .prompts import ChatPromptBuilder, SEMANTIC_EXAMPLES, create_selector
from .routes import router
from .schemas import HealthResponse
from .service import ChatService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

ServiceFactory = Callable[[Settings], ChatService]


def create_chat_service(settings: Settings) -> ChatService:
    selector = create_selector(settings, SEMANTIC_EXAMPLES)
    prompt_builder = ChatPromptBuilder(selector)
    model = create_model(settings)
    memory = SqliteChatMemoryRepository(settings.resolved_db_path)

    logger.info(
        "装配完成：mode=%s model=%s db=%s",
        settings.llm_mode, settings.chat_model, settings.resolved_db_path,
    )
    return ChatService(
        prompt_builder=prompt_builder,
        model=model,
        memory=memory,
        history_limit=settings.history_limit,
    )

def create_app(service_factory: ServiceFactory = create_chat_service) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings = get_settings()
        app.state.settings = settings
        app.state.chat_service = service_factory(settings)
        yield

    app = FastAPI(
        title="Ollama 多用户对话服务",
        version="1.0.0",
        description="按 user_id + session_id 隔离记忆，历史持久化到 SQLite。",
        lifespan=lifespan,
    )
    app.include_router(router)

    @app.get("/health", response_model=HealthResponse, tags=["system"], summary="健康检查")
    async def health(request: Request) -> HealthResponse:
        settings: Settings = request.app.state.settings
        return HealthResponse(
            status="ok",
            chat_model=settings.chat_model,
            embedding_model=settings.embedding_model,
        )

    return app

app = create_app()


if __name__ == "__main__":
    import uvicorn

    settings = get_settings()
    uvicorn.run("app.main:app", host=settings.app_host, port=settings.app_port, reload=False)
