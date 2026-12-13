from typing import Literal

from pydantic import BaseModel


class StoredMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    created_at: str


class Conversation(BaseModel):
    id: str
    messages: list[StoredMessage]
