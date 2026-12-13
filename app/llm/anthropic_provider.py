from collections.abc import Iterator, Sequence
from typing import Any

from anthropic import NOT_GIVEN, Anthropic
from anthropic.types import ToolParam

from app.llm.base import LLMProvider
from app.llm.types import (
    LLMEvent,
    LLMMessage,
    TextDelta,
    ThinkingDelta,
    ToolCall,
    ToolSpec,
    TurnComplete,
    TurnResult,
)


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, client: Anthropic, model: str, *, thinking: bool = False):
        self._client = client
        self.model = model
        self._thinking = thinking
        self._system_token_cache: dict[str, int] = {}

    def stream_turn(
        self,
        *,
        system: str,
        messages: Sequence[LLMMessage],
        tools: Sequence[ToolSpec],
        max_tokens: int,
    ) -> Iterator[LLMEvent]:
        with self._client.messages.stream(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            tools=[self._to_tool_param(t) for t in tools] if tools else NOT_GIVEN,
            messages=self._to_api_messages(messages),
            # "summarized" makes the API return readable reasoning; the default is empty text.
            thinking={"type": "adaptive", "display": "summarized"} if self._thinking else NOT_GIVEN,
        ) as stream:
            for event in stream:
                if event.type == "text":
                    yield TextDelta(event.text)
                elif event.type == "thinking":
                    yield ThinkingDelta(event.thinking)
            final = stream.get_final_message()
        print(final)
        yield TurnComplete(self._to_result(final))

    def count_system_prompt_tokens(self, system: str) -> int | None:
        if system in self._system_token_cache:
            return self._system_token_cache[system]
        probe = [{"role": "user", "content": "."}]
        try:
            with_system = self._client.messages.count_tokens(model=self.model, system=system, messages=probe)
            without = self._client.messages.count_tokens(model=self.model, messages=probe)
        except Exception:
            return None  # failures aren't cached, so a later request can try again
        self._system_token_cache[system] = with_system.input_tokens - without.input_tokens
        return self._system_token_cache[system]

    # --- translation between our neutral types and Anthropic's format -------

    @staticmethod
    def _to_tool_param(tool: ToolSpec) -> ToolParam:
        return ToolParam(name=tool.name, description=tool.description, input_schema=tool.input_schema)

    @staticmethod
    def _to_api_messages(messages: Sequence[LLMMessage]) -> list[dict[str, Any]]:
        api_messages: list[dict[str, Any]] = []
        for message in messages:
            if message.tool_results:
                content: Any = [
                    {
                        "type": "tool_result",
                        "tool_use_id": result.tool_call_id,
                        "content": result.content,
                        "is_error": result.is_error,
                    }
                    for result in message.tool_results
                ]
            elif message.provider_data is not None:
                content = message.provider_data
            else:
                # TODO(images) step 5 - the actual Claude part. When message.images is not empty,
                # content must be a LIST of blocks instead of a string. Images go BEFORE the text:
                #     [
                #       {"type": "image",
                #        "source": {"type": "base64", "media_type": "image/png", "data": "<base64>"}},
                #       {"type": "text", "text": message.content},
                #     ]
                # With no images keep the plain string below. Docs: Anthropic "Vision" page.
                content = message.content
            api_messages.append({"role": message.role, "content": content})
        return api_messages

    @staticmethod
    def _to_result(message: Any) -> TurnResult:
        blocks = message.content
        return TurnResult(
            text="".join(b.text for b in blocks if b.type == "text"),
            thinking="".join(b.thinking for b in blocks if b.type == "thinking"),
            tool_calls=[
                ToolCall(id=b.id, name=b.name, input=dict(b.input)) for b in blocks if b.type == "tool_use"
            ],
            wants_tool_results=message.stop_reason == "tool_use",
            stop_reason=message.stop_reason,
            input_tokens=message.usage.input_tokens,
            output_tokens=message.usage.output_tokens,
            usage=message.usage.model_dump(),
            response_id=message.id,
            model=message.model,
            stop_sequence=message.stop_sequence,
            content_block_types=[b.type for b in blocks],
            provider_request_id=getattr(message, "_request_id", None),
            provider_data=blocks,
        )
