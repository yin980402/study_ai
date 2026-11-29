from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Literal, Protocol

Role = Literal["user", "assistant"]


@dataclass(frozen=True, slots=True)
class MemoryMessage:
    role: Role
    content: str
    created_at: str

class ChatMemoryRepository(Protocol):
    def append_exchange(self, user_id: str, session_id: str, user_message: str, assistant_message: str) -> None: ...

    def get_history(self, user_id: str, session_id: str, limit: int) -> list[MemoryMessage]: ...

    def clear_session(self, user_id: str, session_id: str) -> int: ...

class SqliteChatMemoryRepository:
    def __init__(self, database_path: Path | str) -> None:
        self._db_path = Path(database_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self._db_path,
            timeout=10,

            check_same_thread=False,
        )

        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        conn = self._connect()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _initialize(self) -> None:
        with self._connection() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

            conn.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_chat_messages_session
                ON chat_messages (user_id, session_id, id)
                """
            )

    def append_exchange(self, user_id: str, session_id: str, user_message: str, assistant_message: str) -> None:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connection() as conn:
            conn.executemany(
                """
                INSERT INTO chat_messages (user_id, session_id, role, content, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (user_id, session_id, "user", user_message, created_at),
                    (user_id, session_id, "assistant", assistant_message, created_at),
                ],
            )

    def get_history(self, user_id: str, session_id: str, limit: int) -> list[MemoryMessage]:
        if limit < 1:
            raise ValueError("limit 必须大于 0")

        with self._connection() as conn:
            rows = conn.execute(
                """
                SELECT role, content, created_at
                FROM chat_messages
                WHERE user_id = ? AND session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (user_id, session_id, limit),
            ).fetchall()

        return [
            MemoryMessage(role=row["role"], content=row["content"], created_at=row["created_at"])
            for row in reversed(rows)
        ]

    def clear_session(self, user_id: str, session_id: str) -> int:
        with self._connection() as conn:
            cursor = conn.execute(
                "DELETE FROM chat_messages WHERE user_id = ? AND session_id = ?",
                (user_id, session_id),
            )
            return cursor.rowcount
