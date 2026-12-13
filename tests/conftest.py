from collections.abc import Iterator

import pytest

from app.llm.base import LLMProvider
from app.llm.types import TextDelta, ThinkingDelta, ToolCall, TurnComplete, TurnResult
from app.models.chat_log import ChatLogEntry
from app.repositories.base import ChatLogRepository
from app.repositories.sqlite_conversation import SqliteConversationRepository
from app.schemas.chat import RequestContext
from app.services.chat_service import ChatService, PendingTurn
from app.tools.registry import ToolRegistry


def make_turn(text="", *, tool_calls=(), thinking="", input_tokens=10, output_tokens=5) -> TurnResult:
    return TurnResult(
        text=text,
        thinking=thinking,
        tool_calls=list(tool_calls),
        wants_tool_results=bool(tool_calls),
        stop_reason="tool_use" if tool_calls else "end_turn",
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        usage={"input_tokens": input_tokens, "output_tokens": output_tokens},
        response_id="msg_1",
        model="fake-model",
    )


class FakeProvider(LLMProvider):
    """Plays back scripted turns. A turn is (text chunks, TurnResult, optional error to raise)."""

    name = "fake"
    model = "fake-model"

    def __init__(self, script):
        self.script = list(script)
        self.calls = []  # the messages sent on each call

    def stream_turn(self, *, system, messages, tools, max_tokens) -> Iterator:
        self.calls.append({"messages": list(messages), "tools": list(tools), "system": system})
        chunks, result, error = self.script.pop(0)
        for chunk in chunks:
            yield chunk if isinstance(chunk, ThinkingDelta) else TextDelta(chunk)
        if error:
            raise error
        yield TurnComplete(result)

    def count_system_prompt_tokens(self, system):
        return 7


class MemoryRepository(ChatLogRepository):
    def __init__(self, fail=False):
        self.entries: list[ChatLogEntry] = []
        self.fail = fail

    def add(self, entry):
        if self.fail:
            raise OSError("disk full")
        self.entries.append(entry)


def turn(chunks, result=None, error=None):
    return (chunks, result or make_turn("".join(c for c in chunks if isinstance(c, str))), error)


def tool_call(name="get_current_datetime", **tool_input) -> ToolCall:
    return ToolCall(id="tu_1", name=name, input=tool_input)


@pytest.fixture
def repo():
    return MemoryRepository()


@pytest.fixture
def context():
    return RequestContext(request_id="req-1", client_ip="127.0.0.1", user_agent="pytest")


@pytest.fixture
def chat_turn():
    return PendingTurn(conversation_id="c1", history=[], message="hi")


@pytest.fixture
def conversations(tmp_path):
    return SqliteConversationRepository(tmp_path / "conversations.db")


@pytest.fixture
def make_service(repo, conversations):
    def _make(script, tools=None, *, repository=None, max_tool_rounds=5):
        provider = FakeProvider(script)
        service = ChatService(
            provider,
            tools if tools is not None else ToolRegistry(),
            repository or repo,
            conversations,
            system_prompt="be brief",
            max_tokens=1000,
            max_tool_rounds=max_tool_rounds,
        )
        return service, provider
    return _make
