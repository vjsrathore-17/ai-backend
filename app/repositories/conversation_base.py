from abc import ABC, abstractmethod

from app.models.conversation import Conversation


class ConversationRepository(ABC):
    """Where conversation history lives."""

    @abstractmethod
    def get(self, conversation_id: str) -> Conversation | None:
        """The conversation with its messages oldest first, or None if unknown."""

    @abstractmethod
    def append_exchange(self, conversation_id: str, user_content: str, assistant_content: str) -> None:
        """Save a user message and its reply together, creating the conversation if needed."""
