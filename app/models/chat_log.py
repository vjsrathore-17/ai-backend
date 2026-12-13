from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatLogEntry(BaseModel):
    """One /chat exchange as stored in the chat log."""

    timestamp: str = Field(default_factory=_utc_now)
    request_id: str
    conversation_id: str | None = None
    client_ip: str | None = None
    user_agent: str | None = None

    # Request
    provider: str
    model: str
    max_tokens: int
    system_prompt: str
    system_prompt_tokens: int | None = None
    message_count: int
    messages: list[dict[str, Any]]

    # Outcome
    status: Literal["ok", "error", "cancelled"]
    reply: str | None = None
    partial_reply: str | None = None
    thinking: str | None = None
    tool_calls: list[dict[str, Any]] | None = None

    # Provider response details (from the last model call)
    response_id: str | None = None
    stop_reason: str | None = None
    stop_sequence: str | None = None
    response_model: str | None = None
    content_block_types: list[str] | None = None
    provider_request_id: str | None = None
    usage: dict[str, Any] | None = None

    # Totals across every model call made for this request (tool rounds included)
    total_input_tokens: int | None = None
    total_output_tokens: int | None = None
    latency_ms: int | None = None

    # Failure details
    error: str | None = None
    error_type: str | None = None
    error_status_code: int | None = None
    traceback: str | None = None
