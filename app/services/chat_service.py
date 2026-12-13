import logging
import traceback
import uuid
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field
from typing import Any

from app.core.exceptions import ConversationNotFoundError
from app.llm.base import LLMProvider
from app.llm.types import LLMMessage, TextDelta, ThinkingDelta, ToolSpec, TurnComplete, TurnResult
from app.models.chat_log import ChatLogEntry
from app.models.conversation import Conversation
from app.repositories.base import ChatLogRepository
from app.repositories.conversation_base import ConversationRepository
from app.schemas.chat import Message, RequestContext, StreamEvent, TextEvent, ThinkingEvent, UsageEvent
from app.tools.registry import ToolRegistry
from app.utils.timing import Stopwatch

logger = logging.getLogger(__name__)

_ROUND_SEPARATOR = "\n\n"


@dataclass(frozen=True)
class PendingTurn:
    """A new user message together with the history it follows."""

    conversation_id: str
    history: list[Message]
    message: str
    # TODO(images) step 3 - add `images: list[ImageInput] = ()` here and fill it in start_turn.
    # Only the NEW message has images: history is stored as text only (see step 6).

    @property
    def messages(self) -> list[Message]:
        return [*self.history, Message(role="user", content=self.message)]


@dataclass
class _Run:
    """What has happened so far while answering one request."""

    text_parts: list[str] = field(default_factory=list)
    thinking_parts: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    last_result: TurnResult | None = None

    @property
    def text(self) -> str:
        return "".join(self.text_parts)


class ChatService:
    """Answers a conversation: streams the reply, runs tools, records the exchange.

    Depends only on abstractions (LLMProvider, ToolRegistry and the repositories),
    so vendors, tools and storage can change without touching this class.
    """

    def __init__(
        self,
        provider: LLMProvider,
        tools: ToolRegistry,
        log_repository: ChatLogRepository,
        conversations: ConversationRepository,
        *,
        system_prompt: str,
        max_tokens: int,
        max_tool_rounds: int,
    ):
        self._provider = provider
        self._tools = tools
        self._log_repository = log_repository
        self._conversations = conversations
        self._system_prompt = system_prompt
        self._max_tokens = max_tokens
        self._max_tool_rounds = max_tool_rounds

    def get_conversation(self, conversation_id: str) -> Conversation:
        conversation = self._conversations.get(conversation_id)
        if conversation is None:
            raise ConversationNotFoundError(conversation_id)
        return conversation

    def start_turn(self, message: str, conversation_id: str | None = None) -> PendingTurn:
        """Load the history for a new message. Call before streaming, so an unknown
        conversation can still be reported as an HTTP error."""
        if conversation_id is None:
            return PendingTurn(str(uuid.uuid4()), history=[], message=message)
        history = [
            Message(role=m.role, content=m.content)
            for m in self.get_conversation(conversation_id).messages
        ]
        return PendingTurn(conversation_id, history, message)

    def stream_reply(self, turn: PendingTurn, context: RequestContext) -> Iterator[StreamEvent]:
        """Yield the thinking and reply text as they are written, save the exchange,
        then yield the token totals.

        Only completed replies are saved to the conversation. Failures are recorded
        and then re-raised, so the caller decides how to show them.
        """
        clock = Stopwatch()
        run = _Run()
        base = self._base_log_fields(turn, context)
        # TODO(images) step 3 (cont.) - the last message here is the new user message:
        # give it turn.images (see LLMMessage in app/llm/types.py).
        conversation = [LLMMessage(role=m.role, content=m.content) for m in turn.messages]

        try:
            yield from self._run_turns(conversation, run)
            reply = run.text.strip()
            if reply:  # an empty reply would make the next model call fail
                self._conversations.append_exchange(turn.conversation_id, turn.message, reply)
        except GeneratorExit:
            # The client closed the connection before the reply finished.
            self._record(base, clock, status="cancelled", partial_reply=run.text,
                         tool_calls=run.tool_calls or None)
            raise
        except Exception as e:
            self._record(
                base, clock,
                status="error",
                partial_reply=run.text or None,
                tool_calls=run.tool_calls or None,
                error=f"{type(e).__name__}: {e}",
                error_type=type(e).__name__,
                error_status_code=getattr(e, "status_code", None),
                provider_request_id=getattr(e, "request_id", None),
                traceback=traceback.format_exc(),
            )
            raise
        self._record(base, clock, **self._success_log_fields(run))
        yield UsageEvent(input_tokens=run.input_tokens, output_tokens=run.output_tokens)

    # --- the model <-> tools loop -------------------------------------------

    def _run_turns(self, conversation: list[LLMMessage], run: _Run) -> Iterator[StreamEvent]:
        tool_specs = self._tools.specs()
        for _ in range(self._max_tool_rounds):
            result = yield from self._stream_one_turn(conversation, tool_specs, run)
            run.input_tokens += result.input_tokens
            run.output_tokens += result.output_tokens
            if result.thinking:
                run.thinking_parts.append(result.thinking)
            run.last_result = result

            if not result.wants_tool_results:
                return

            conversation.append(LLMMessage(
                role="assistant",
                content=result.text,
                tool_calls=result.tool_calls,
                provider_data=result.provider_data,
            ))
            tool_results = []
            for call in result.tool_calls:
                tool_result = self._tools.execute(call)
                run.tool_calls.append({
                    "name": call.name,
                    "input": call.input,
                    "output": tool_result.content,
                    "is_error": tool_result.is_error,
                })
                tool_results.append(tool_result)
            conversation.append(LLMMessage(role="user", tool_results=tool_results))

        raise RuntimeError(f"Tool loop did not finish within {self._max_tool_rounds} rounds")

    def _stream_one_turn(
        self, conversation: list[LLMMessage], tool_specs: list[ToolSpec], run: _Run
    ) -> Iterator[StreamEvent]:
        """Stream one model call's thinking and text; the generator's return value is its TurnResult."""
        events = self._provider.stream_turn(
            system=self._system_prompt,
            messages=conversation,
            tools=tool_specs,
            max_tokens=self._max_tokens,
        )
        round_has_text = False
        with closing(events):
            for event in events:
                if isinstance(event, TextDelta):
                    if not round_has_text and run.text_parts:
                        # New round after earlier text: keep the two apart.
                        run.text_parts.append(_ROUND_SEPARATOR)
                        yield TextEvent(text=_ROUND_SEPARATOR)
                    round_has_text = True
                    run.text_parts.append(event.text)
                    yield TextEvent(text=event.text)
                elif isinstance(event, ThinkingDelta):
                    yield ThinkingEvent(text=event.text)
                elif isinstance(event, TurnComplete):
                    return event.result
        raise RuntimeError("The model stream ended without a final result")

    # --- logging ------------------------------------------------------------

    def _base_log_fields(self, turn: PendingTurn, context: RequestContext) -> dict[str, Any]:
        messages = turn.messages
        return {
            "request_id": context.request_id,
            "conversation_id": turn.conversation_id,
            "client_ip": context.client_ip,
            "user_agent": context.user_agent,
            "provider": self._provider.name,
            "model": self._provider.model,
            "max_tokens": self._max_tokens,
            "system_prompt": self._system_prompt,
            "system_prompt_tokens": self._provider.count_system_prompt_tokens(self._system_prompt),
            "message_count": len(messages),
            "messages": [m.model_dump() for m in messages],
        }

    @staticmethod
    def _success_log_fields(run: _Run) -> dict[str, Any]:
        last = run.last_result
        return {
            "status": "ok",
            "reply": run.text,
            "thinking": "".join(run.thinking_parts) or None,
            "tool_calls": run.tool_calls or None,
            "response_id": last.response_id,
            "stop_reason": last.stop_reason,
            "stop_sequence": last.stop_sequence,
            "response_model": last.model,
            "content_block_types": last.content_block_types,
            "provider_request_id": last.provider_request_id,
            "usage": last.usage,  # last model call: input/output, cache and tier fields
            "total_input_tokens": run.input_tokens,  # every call, tool rounds included
            "total_output_tokens": run.output_tokens,
        }

    def _record(self, base: dict[str, Any], clock: Stopwatch, **fields: Any) -> None:
        """Save the log entry. A storage failure must never break or cut off a reply."""
        try:
            self._log_repository.add(ChatLogEntry(**base, latency_ms=clock.elapsed_ms(), **fields))
        except Exception:
            logger.exception("Could not write chat log")
