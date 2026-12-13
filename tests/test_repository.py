import json

from app.models.chat_log import ChatLogEntry
from app.repositories.json_file import JsonFileChatLogRepository


def make_entry(request_id="r1", **extra):
    return ChatLogEntry(
        request_id=request_id, provider="fake", model="m", max_tokens=10, system_prompt="s",
        message_count=1, messages=[{"role": "user", "content": "hi"}], status="ok", reply="hello", **extra,
    )


def test_appends_pretty_printed_json_array(tmp_path):
    path = tmp_path / "logs" / "chat_log.json"
    repo = JsonFileChatLogRepository(path)
    repo.add(make_entry("a"))
    repo.add(make_entry("b"))
    text = path.read_text()
    assert text.startswith("[\n  {")  # indented, not one long line
    assert [e["request_id"] for e in json.loads(text)] == ["a", "b"]


def test_omits_empty_fields(tmp_path):
    repo = JsonFileChatLogRepository(tmp_path / "log.json")
    repo.add(make_entry())
    saved = json.loads((tmp_path / "log.json").read_text())[0]
    assert "error" not in saved and "traceback" not in saved and saved["reply"] == "hello"


def test_unreadable_log_is_kept_not_overwritten(tmp_path):
    path = tmp_path / "log.json"
    path.write_text("{not json")
    JsonFileChatLogRepository(path).add(make_entry())
    assert (tmp_path / "log.corrupt.json").read_text() == "{not json"
    assert len(json.loads(path.read_text())) == 1
