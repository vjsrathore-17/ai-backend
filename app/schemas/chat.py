from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, field_validator


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str

    @field_validator("content")
    @classmethod
    def content_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message content must not be blank")
        return value


# TODO(images) step 1 - describe what the browser sends.
#   The UI sends: "images": [{"media_type": "image/png", "data": "<base64>"}]
#   Right now pydantic silently ignores that field, so images are dropped.
#   a) Add a model, e.g.
#          class ImageInput(BaseModel):
#              media_type: Literal["image/png", "image/jpeg", "image/gif", "image/webp"]
#              data: str   # base64, no "data:...;base64," prefix
#   b) Add `images: list[ImageInput] = Field(default_factory=list, max_length=5)` to ChatRequest.
#   c) Validate `data` (never trust the browser): decode it with base64.b64decode(value, validate=True)
#      in a field_validator, and reject anything over 5 MB once decoded (Claude's per-image limit).
#   d) Decide: should an images-only message (no text) be allowed? message_not_blank forbids it now.


class ChatRequest(BaseModel):
    """One new user message. The server holds the history."""

    message: str
    conversation_id: UUID | None = None  # leave out to start a new conversation

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message must not be blank")
        return value


class ConversationResponse(BaseModel):
    id: str
    messages: list[Message]


@dataclass(frozen=True)
class RequestContext:
    """Facts about the HTTP request that the service layer records but doesn't act on."""

    request_id: str
    client_ip: str | None = None
    user_agent: str | None = None


# --- what POST /chat streams, one JSON object per line ---------------------


class TextEvent(BaseModel):
    type: Literal["text"] = "text"
    text: str


class ThinkingEvent(BaseModel):
    type: Literal["thinking"] = "thinking"
    text: str


class UsageEvent(BaseModel):
    """Token totals for the whole reply. output_tokens includes the thinking tokens."""

    type: Literal["usage"] = "usage"
    input_tokens: int
    output_tokens: int


class ErrorEvent(BaseModel):
    type: Literal["error"] = "error"
    message: str


StreamEvent = TextEvent | ThinkingEvent | UsageEvent | ErrorEvent
