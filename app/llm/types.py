"""Provider-neutral types used between the chat service and LLM providers."""
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class ToolSpec:
    """A tool as the model sees it."""

    name: str
    description: str
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    """The model asking us to run a tool."""

    id: str
    name: str
    input: dict[str, Any]


@dataclass(frozen=True)
class ToolResult:
    """What a tool returned, sent back to the model."""

    tool_call_id: str
    content: str
    is_error: bool = False


@dataclass(frozen=True)
class ImagePart:
    """An image attached to a user message. `data` is base64, as sent by the browser."""

    media_type: str
    data: str


@dataclass
class LLMMessage:
    """One message of the conversation sent to a provider."""

    role: Literal["user", "assistant"]
    content: str = ""
    # TODO(images) step 4 - add `images: list[ImagePart] = field(default_factory=list)` here.
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    # Opaque data a provider needs to replay its own reply exactly
    # (e.g. Anthropic thinking blocks with signatures). Never inspected elsewhere.
    provider_data: Any = None


@dataclass(frozen=True)
class TextDelta:
    """A piece of reply text, streamed as the model writes it."""

    text: str


@dataclass(frozen=True)
class ThinkingDelta:
    """A piece of the model's reasoning summary, streamed before the reply text."""

    text: str


@dataclass
class TurnResult:
    """The finished result of one model call."""

    text: str
    thinking: str
    tool_calls: list[ToolCall]
    wants_tool_results: bool  # True when the model stopped to wait for tool output
    stop_reason: str | None
    input_tokens: int
    output_tokens: int
    usage: dict[str, Any]
    response_id: str | None = None
    model: str | None = None
    stop_sequence: str | None = None
    content_block_types: list[str] = field(default_factory=list)
    provider_request_id: str | None = None
    provider_data: Any = None


@dataclass(frozen=True)
class TurnComplete:
    result: TurnResult


LLMEvent = TextDelta | ThinkingDelta | TurnComplete
