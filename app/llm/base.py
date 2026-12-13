from abc import ABC, abstractmethod
from collections.abc import Iterator, Sequence

from app.llm.types import LLMEvent, LLMMessage, ToolSpec


class LLMProvider(ABC):
    """What the chat service needs from any LLM vendor."""

    name: str
    model: str

    @abstractmethod
    def stream_turn(
        self,
        *,
        system: str,
        messages: Sequence[LLMMessage],
        tools: Sequence[ToolSpec],
        max_tokens: int,
    ) -> Iterator[LLMEvent]:
        """Call the model once.

        Yields a TextDelta for each piece of text and a ThinkingDelta for each piece of
        reasoning (when the provider has any), then one TurnComplete last.
        """

    def count_system_prompt_tokens(self, system: str) -> int | None:
        """Tokens the system prompt adds to every request, if the vendor can tell us."""
        return None
