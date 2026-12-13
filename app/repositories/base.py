from abc import ABC, abstractmethod

from app.models.chat_log import ChatLogEntry


class ChatLogRepository(ABC):
    """Where finished chat exchanges are stored."""

    @abstractmethod
    def add(self, entry: ChatLogEntry) -> None:
        """Store one entry. May raise if storage fails; callers decide what to do."""
