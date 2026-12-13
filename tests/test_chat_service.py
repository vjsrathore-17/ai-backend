import pytest

from app.core.exceptions import ConversationNotFoundError
from app.llm.types import ThinkingDelta, ToolResult
from app.tools.current_datetime import CurrentDateTimeTool
from app.tools.registry import ToolRegistry
from tests.conftest import MemoryRepository, make_turn, tool_call, turn


def run(service, turn_, context):
    return list(service.stream_reply(turn_, context))


def texts(events):
    return [e.text for e in events if e.type == "text"]


def test_streams_text_and_logs_success(make_service, repo, chat_turn, context):
    service, provider = make_service([turn(["Hello ", "world"], make_turn("Hello world", thinking="hmm"))])
    assert texts(run(service, chat_turn, context)) == ["Hello ", "world"]

    entry = repo.entries[0]
    assert entry.status == "ok" and entry.reply == "Hello world" and entry.thinking == "hmm"
    assert entry.provider == "fake" and entry.system_prompt_tokens == 7 and entry.request_id == "req-1"
    assert entry.total_input_tokens == 10 and entry.total_output_tokens == 5
    assert provider.calls[0]["system"] == "be brief"


def test_tool_round_trip(make_service, repo, chat_turn, context):
    tools = ToolRegistry([CurrentDateTimeTool()])
    script = [
        turn(["Checking."], make_turn("Checking.", tool_calls=[tool_call(date_format="%Y")])),
        turn(["It is ", "now."], make_turn("It is now.")),
    ]
    service, provider = make_service(script, tools)
    chunks = texts(run(service, chat_turn, context))

    assert "".join(chunks) == "Checking.\n\nIt is now."  # rounds are separated
    sent_back = provider.calls[1]["messages"]
    assert sent_back[-2].role == "assistant" and sent_back[-2].tool_calls[0].name == "get_current_datetime"
    assert sent_back[-1].role == "user" and len(sent_back[-1].tool_results[0].content) == 4
    assert provider.calls[0]["tools"][0].name == "get_current_datetime"

    entry = repo.entries[0]
    assert entry.tool_calls[0]["output"] == sent_back[-1].tool_results[0].content
    assert entry.total_input_tokens == 20 and entry.total_output_tokens == 10  # both calls counted


def test_tool_errors_go_back_to_the_model(make_service, repo, chat_turn, context):
    script = [turn([], make_turn(tool_calls=[tool_call("nope")])), turn(["sorry"])]
    service, provider = make_service(script)
    run(service, chat_turn, context)
    result: ToolResult = provider.calls[1]["messages"][-1].tool_results[0]
    assert result.is_error and "Unknown tool" in result.content
    assert repo.entries[0].status == "ok"


def test_tool_loop_limit_is_an_error(make_service, repo, chat_turn, context):
    script = [turn([], make_turn(tool_calls=[tool_call()])) for _ in range(3)]
    service, _ = make_service(script, ToolRegistry([CurrentDateTimeTool()]), max_tool_rounds=3)
    with pytest.raises(RuntimeError, match="3 rounds"):
        run(service, chat_turn, context)
    assert repo.entries[0].status == "error" and len(repo.entries[0].tool_calls) == 3


def test_provider_failure_midway_is_logged_and_reraised(make_service, repo, chat_turn, context):
    service, _ = make_service([turn(["Hel"], error=RuntimeError("boom"))])
    gen = service.stream_reply(chat_turn, context)
    assert next(gen).text == "Hel"
    with pytest.raises(RuntimeError, match="boom"):
        next(gen)
    entry = repo.entries[0]
    assert entry.status == "error" and entry.partial_reply == "Hel"
    assert entry.error == "RuntimeError: boom" and "Traceback" in entry.traceback


def test_closing_the_stream_logs_cancelled(make_service, repo, chat_turn, context):
    service, _ = make_service([turn(["Hel", "lo"])])
    gen = service.stream_reply(chat_turn, context)
    next(gen)
    gen.close()  # what happens when the browser disconnects
    entry = repo.entries[0]
    assert entry.status == "cancelled" and entry.partial_reply == "Hel"


def test_storage_failure_does_not_break_the_reply(make_service, chat_turn, context):
    service, _ = make_service([turn(["ok"])], repository=MemoryRepository(fail=True))
    assert texts(run(service, chat_turn, context)) == ["ok"]


def test_saves_exchange_and_replays_it_next_turn(make_service, repo, conversations, context):
    service, provider = make_service([turn(["First ", "answer "]), turn(["Second"])])

    first = service.start_turn("q1")
    run(service, first, context)
    second = service.start_turn("q2", first.conversation_id)
    run(service, second, context)

    sent = [(m.role, m.content) for m in provider.calls[1]["messages"]]
    assert sent == [("user", "q1"), ("assistant", "First answer"), ("user", "q2")]
    assert [m.content for m in conversations.get(first.conversation_id).messages] == [
        "q1", "First answer", "q2", "Second"]
    assert [e.conversation_id for e in repo.entries] == [first.conversation_id] * 2
    assert repo.entries[1].message_count == 3


def test_failed_cancelled_and_empty_replies_are_not_saved(make_service, conversations, context):
    service, _ = make_service([turn(["Hel"], error=RuntimeError("boom")), turn(["a", "b"]), turn([])])

    with pytest.raises(RuntimeError):
        run(service, service.start_turn("fails"), context)

    cancelled = service.start_turn("cancelled")
    stream = service.stream_reply(cancelled, context)
    next(stream)
    stream.close()

    empty = service.start_turn("empty")
    run(service, empty, context)

    assert conversations.get(cancelled.conversation_id) is None
    assert conversations.get(empty.conversation_id) is None


def test_unknown_conversation_is_rejected(make_service):
    service, _ = make_service([])
    with pytest.raises(ConversationNotFoundError):
        service.start_turn("hi", "00000000-0000-0000-0000-000000000000")


def test_save_failure_is_logged_and_raised(make_service, repo, conversations, chat_turn, context, monkeypatch):
    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(conversations, "append_exchange", fail)
    service, _ = make_service([turn(["ok"])])
    with pytest.raises(OSError):
        run(service, chat_turn, context)
    assert repo.entries[0].status == "error" and repo.entries[0].partial_reply == "ok"


def test_streams_thinking_then_text_then_token_totals(make_service, repo, chat_turn, context):
    result = make_turn("Hi", thinking="let me see", input_tokens=12, output_tokens=40)
    service, _ = make_service([turn([ThinkingDelta("let me "), ThinkingDelta("see"), "Hi"], result)])
    events = run(service, chat_turn, context)

    assert [(e.type, getattr(e, "text", None)) for e in events[:-1]] == [
        ("thinking", "let me "), ("thinking", "see"), ("text", "Hi")]
    assert events[-1].type == "usage"
    assert (events[-1].input_tokens, events[-1].output_tokens) == (12, 40)
    assert repo.entries[0].thinking == "let me see"  # logged as well as streamed


def test_token_totals_add_up_across_tool_rounds(make_service, chat_turn, context):
    tools = ToolRegistry([CurrentDateTimeTool()])
    script = [
        turn([], make_turn(tool_calls=[tool_call(date_format="%Y")], input_tokens=10, output_tokens=30)),
        turn(["done"], make_turn("done", input_tokens=15, output_tokens=8)),
    ]
    service, _ = make_service(script, tools)
    usage = run(service, chat_turn, context)[-1]
    assert (usage.input_tokens, usage.output_tokens) == (25, 38)
