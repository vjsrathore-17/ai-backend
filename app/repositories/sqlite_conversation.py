import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from app.models.conversation import Conversation, StoredMessage
from app.repositories.conversation_base import ConversationRepository

_SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL,
    role            TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content         TEXT NOT NULL,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_conversation ON messages (conversation_id, id);
"""


class SqliteConversationRepository(ConversationRepository):
    """Conversation history in a local SQLite file.

    A new connection per operation keeps it safe to use from FastAPI's worker threads.
    """

    def __init__(self, path: Path):
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript(_SCHEMA)

    def get(self, conversation_id: str) -> Conversation | None:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT role, content, created_at FROM messages WHERE conversation_id = ? ORDER BY id",
                (conversation_id,),
            ).fetchall()
        if not rows:
            return None
        return Conversation(
            id=conversation_id,
            messages=[StoredMessage(role=r, content=c, created_at=t) for r, c, t in rows],
        )

    # TODO(images) step 6 (optional, do last) - history keeps text only, so after a page reload an
    # old image is gone from the screen AND from what Claude sees on later turns. To fix it: save
    # the image bytes to a folder (or a new `images` table), store the reference with the message,
    # and rebuild the image blocks in ChatService.start_turn when it loads the history.
    def append_exchange(self, conversation_id: str, user_content: str, assistant_content: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as db, db:  # `db` as a context manager = one transaction
            db.executemany(
                "INSERT INTO messages (conversation_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                [
                    (conversation_id, "user", user_content, now),
                    (conversation_id, "assistant", assistant_content, now),
                ],
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=10)
