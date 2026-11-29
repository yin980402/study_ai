from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    llm_mode: Literal["ollama", "echo"] = "ollama"

    ollama_base_url: str = "http://localhost:11434"
    chat_model: str = "qwen3:8b"
    embedding_model: str = "qwen3-embedding:0.6b"

    temperature: float = 0.2
    top_p: float = 0.9
    num_ctx: int = 32768
    max_output_tokens: int = 1024

    memory_db_path: str = "data/chat_memory.sqlite3"

    history_limit: int = 20

    semantic_examples: bool = True
    semantic_example_count: int = 2

    app_host: str = "127.0.0.1"
    app_port: int = 8000

    @property
    def resolved_db_path(self) -> Path:
        path = Path(self.memory_db_path).expanduser()
        if not path.is_absolute():
            path = PROJECT_DIR / path
        path = path.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

def get_settings() -> Settings:
    return Settings()
