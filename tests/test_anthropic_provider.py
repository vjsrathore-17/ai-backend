from types import SimpleNamespace as NS

from anthropic import NOT_GIVEN
from anthropic.types import Usage

from app.llm.anthropic_provider import AnthropicProvider
from app.llm.types import LLMMessage, TextDelta, ThinkingDelta, ToolCall, ToolResult, ToolSpec, TurnComplete


class FakeStream:
    def __init__(self, message, texts, thoughts=()):
        self.message, self.texts, self.thoughts = message, texts, thoughts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        # Like the SDK's stream: thinking events (if any) come before the text events.
        for thought in self.thoughts:
            yield NS(type="thinking", thinking=thought)
        yield NS(type="content_block_stop")
        for text in self.texts:
            yield NS(type="text", text=text)

    def get_final_message(self):
        return self.message


def make_client(message, texts, captured, thoughts=()):
    def stream(**kwargs):
        captured.update(kwargs)
        return FakeStream(message, texts, thoughts)

    return NS(messages=NS(stream=stream, count_tokens=lambda **k: NS(input_tokens=9 if "system" in k else 4)))


def anthropic_message(content, stop_reason):
    return NS(id="msg_1", model="claude-x", stop_reason=stop_reason, stop_sequence=None, content=content,
              usage=Usage(input_tokens=11, output_tokens=6), _request_id="req_1")


SPEC = ToolSpec("get_current_datetime", "desc", {"type": "object", "properties": {}})


def test_translates_request_and_result():
    blocks = [NS(type="thinking", thinking="hm"), NS(type="text", text="Hi"),
              NS(type="tool_use", id="tu_1", name="get_current_datetime", input={"date_format": "%Y"})]
    captured = {}
    provider = AnthropicProvider(make_client(anthropic_message(blocks, "tool_use"), ["Hi"], captured), "claude-x")

    history = [
        LLMMessage("user", "what year?"),
        LLMMessage("assistant", "Hi", tool_calls=[ToolCall("tu_1", "x", {})], provider_data=blocks),
        LLMMessage("user", tool_results=[ToolResult("tu_1", "2026", is_error=False)]),
    ]
    events = list(provider.stream_turn(system="sys", messages=history, tools=[SPEC], max_tokens=1000))

    assert captured["model"] == "claude-x" and captured["max_tokens"] == 1000 and captured["system"] == "sys"
    assert captured["tools"][0]["name"] == "get_current_datetime"
    assert captured["messages"] == [
        {"role": "user", "content": "what year?"},
        {"role": "assistant", "content": blocks},  # thinking blocks replayed untouched
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "tu_1", "content": "2026", "is_error": False}]},
    ]

    assert events[0] == TextDelta("Hi") and isinstance(events[-1], TurnComplete)
    result = events[-1].result
    assert result.text == "Hi" and result.thinking == "hm" and result.wants_tool_results
    assert result.tool_calls == [ToolCall("tu_1", "get_current_datetime", {"date_format": "%Y"})]
    assert (result.input_tokens, result.output_tokens, result.provider_request_id) == (11, 6, "req_1")
    assert result.content_block_types == ["thinking", "text", "tool_use"]


def test_omits_tools_when_there_are_none():
    captured = {}
    message = anthropic_message([NS(type="text", text="ok")], "end_turn")
    provider = AnthropicProvider(make_client(message, ["ok"], captured), "claude-x")
    result = list(provider.stream_turn(system="s", messages=[LLMMessage("user", "hi")], tools=[], max_tokens=5))[-1].result
    assert captured["tools"] is NOT_GIVEN and not result.wants_tool_results


def test_system_prompt_token_count_is_cached_and_failures_are_not():
    calls = []
    client = make_client(None, [], {})
    client.messages.count_tokens = lambda **k: calls.append(k) or NS(input_tokens=9 if "system" in k else 4)
    provider = AnthropicProvider(client, "claude-x")
    assert provider.count_system_prompt_tokens("sys") == 5
    assert provider.count_system_prompt_tokens("sys") == 5
    assert len(calls) == 2  # counted once, then cached

    def failing(**k):
        raise RuntimeError("network")

    client.messages.count_tokens = failing
    assert provider.count_system_prompt_tokens("other") is None
    client.messages.count_tokens = lambda **k: NS(input_tokens=9 if "system" in k else 4)
    assert provider.count_system_prompt_tokens("other") == 5  # the failure wasn't remembered


def test_thinking_is_off_unless_enabled():
    captured = {}
    message = anthropic_message([NS(type="text", text="ok")], "end_turn")
    provider = AnthropicProvider(make_client(message, ["ok"], captured), "claude-x")
    list(provider.stream_turn(system="s", messages=[LLMMessage("user", "hi")], tools=[], max_tokens=5))
    assert captured["thinking"] is NOT_GIVEN


def test_thinking_enabled_requests_summaries_and_streams_them():
    captured = {}
    blocks = [NS(type="thinking", thinking="a b"), NS(type="text", text="ok")]
    message = anthropic_message(blocks, "end_turn")
    client = make_client(message, ["ok"], captured, thoughts=["a ", "b"])
    provider = AnthropicProvider(client, "claude-x", thinking=True)
    events = list(provider.stream_turn(system="s", messages=[LLMMessage("user", "hi")], tools=[], max_tokens=5))

    assert captured["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert events[:3] == [ThinkingDelta("a "), ThinkingDelta("b"), TextDelta("ok")]
    assert events[-1].result.thinking == "a b"
