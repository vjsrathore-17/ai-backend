import json

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_chat_service
from app.main import app
from app.llm.types import ThinkingDelta
from tests.conftest import make_turn, turn

UNKNOWN_ID = "00000000-0000-0000-0000-000000000000"


@pytest.fixture
def client(make_service):
    def _client(script):
        service, _ = make_service(script)
        app.dependency_overrides[get_chat_service] = lambda: service
        return TestClient(app)
    yield _client
    app.dependency_overrides.clear()


def test_health():
    assert TestClient(app).get("/").json() == {"status": 200, "message": "ok"}


def events(response):
    return [json.loads(line) for line in response.text.splitlines()]


def test_chat_streams_json_events(client):
    response = client([turn([ThinkingDelta("hmm"), "Hello ", "world"], make_turn("Hello world", output_tokens=9))]).post(
        "/chat", json={"message": "hi"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert events(response) == [
        {"type": "thinking", "text": "hmm"},
        {"type": "text", "text": "Hello "},
        {"type": "text", "text": "world"},
        {"type": "usage", "input_tokens": 10, "output_tokens": 9},
    ]


@pytest.mark.parametrize("body", [
    {},
    {"message": "   "},
    {"message": "hi", "conversation_id": "not-a-uuid"},
    {"messages": [{"role": "user", "content": "old format"}]},
])
def test_invalid_requests_are_rejected_before_streaming(client, body):
    assert client([]).post("/chat", json=body).status_code == 422


def test_failure_midway_ends_with_error_event(client):
    response = client([turn(["Hel"], error=RuntimeError("boom"))]).post("/chat", json={"message": "hi"})
    assert response.status_code == 200
    assert events(response) == [
        {"type": "text", "text": "Hel"},
        {"type": "error", "message": "The response was interrupted"},
    ]


def test_serves_ui_without_caching():
    response = TestClient(app).get("/ui/")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-cache"


def test_conversation_continues_and_can_be_reloaded(client):
    api = client([turn(["one"]), turn(["two"])])
    first = api.post("/chat", json={"message": "q1"})
    conversation_id = first.headers["x-conversation-id"]
    second = api.post("/chat", json={"message": "q2", "conversation_id": conversation_id})
    assert second.headers["x-conversation-id"] == conversation_id

    body = api.get(f"/conversations/{conversation_id}").json()
    assert body["id"] == conversation_id
    assert [(m["role"], m["content"]) for m in body["messages"]] == [
        ("user", "q1"), ("assistant", "one"), ("user", "q2"), ("assistant", "two")]


def test_unknown_conversation_is_404(client):
    api = client([])
    assert api.post("/chat", json={"message": "hi", "conversation_id": UNKNOWN_ID}).status_code == 404
    assert api.get(f"/conversations/{UNKNOWN_ID}").status_code == 404
