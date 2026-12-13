import json
import threading
from pathlib import Path

from app.models.chat_log import ChatLogEntry
from app.repositories.base import ChatLogRepository


class JsonFileChatLogRepository(ChatLogRepository):
    """Keeps the log as one pretty-printed JSON array in a file.

    Each add rewrites the whole file, which suits development. For heavy traffic,
    write another ChatLogRepository (database, object storage) instead.
    """

    def __init__(self, path: Path):
        self._path = path
        self._lock = threading.Lock()

    def add(self, entry: ChatLogEntry) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            entries = self._read_all()
            entries.append(entry.model_dump(mode="json", exclude_none=True))
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            tmp.replace(self._path)

    def _read_all(self) -> list[dict]:
        if not self._path.exists() or self._path.stat().st_size == 0:
            return []
        try:
            return json.loads(self._path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            # Keep an unreadable log instead of overwriting it.
            self._path.rename(self._path.with_suffix(".corrupt.json"))
            return []
