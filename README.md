# AI Backend

FastAPI backend for a streaming chat assistant (Anthropic Claude) with tool use,
plus a small chat UI in `frontend/`.

## Run

```bash
venv/bin/uvicorn main:app --reload   # UI at http://localhost:8000/ui/
venv/bin/python -m pytest            # tests (no network, no API key use)
```

Settings come from `.env` (`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL_NAME`; optional `MAX_TOKENS`,
`MAX_TOOL_ROUNDS`, `THINKING_ENABLED`, `CHAT_LOG_PATH`, `CONVERSATION_DB_PATH`).

## API

- `POST /chat` with `{"message": "...", "conversation_id": "..."}` (omit the id to start a new
  conversation). Streams newline-delimited JSON events (`thinking`, `text`, `usage`, `error`); the id is in the
  `X-Conversation-Id` header. `usage.output_tokens` includes the thinking tokens.
- `GET /conversations/{id}` returns the saved messages.

History is stored in SQLite (`data/conversations.db`). Only completed replies are saved.
There is no authentication: anyone who has a conversation id can read it.

## Structure

```
app/
  main.py            create_app(): wires routers and the /ui mount
  api/
    deps.py          composition root: picks the concrete provider, tools, storage
    routes/          HTTP only: parse request, call a service, shape the response
  core/              settings, exceptions
  schemas/           request/response models (API contract)
  services/          business logic (ChatService: streaming, tool loop, logging)
  llm/               provider interface + vendor adapters (AnthropicProvider)
  tools/             tools the model can call (Tool base class + ToolRegistry)
  repositories/      storage behind interfaces (JSON chat log, SQLite conversations)
  models/            stored data shapes (ChatLogEntry, Conversation)
  prompts/           system prompts
  utils/             small helpers
tests/               unit tests with fakes
main.py              `uvicorn main:app` entry point (re-exports app.main.app)
```

Dependencies point inward: routes -> services -> interfaces (`LLMProvider`, `Tool`,
`ChatLogRepository`, `ConversationRepository`). Only `api/deps.py` knows the concrete classes.

## How to extend

- **New tool:** subclass `Tool` in `app/tools/` (name, description, input_schema, `run`), then
  add it to the list in `get_tool_registry()` in `api/deps.py`.
- **New model vendor:** implement `LLMProvider` in `app/llm/` and return it from `get_llm_provider()`.
- **Different log storage:** implement `ChatLogRepository` in `app/repositories/` and return it
  from `get_chat_log_repository()`.
- **New endpoint:** add a router in `api/routes/`, include it in `create_app()`, and put the
  logic in a service.
- **Tests:** override anything in `app.dependency_overrides` (see `tests/test_api.py`).

## Where bigger AI features usually go

Add these packages when you need them, not before:

- **Longer memory:** trim or summarise old messages in `ChatService.start_turn` once conversations get long.
- **RAG:** `app/rag/` with an embedder, a vector-store interface and a retriever; the service adds retrieved text to the prompt.
- **Agents / multi-step workflows:** `app/agents/`, built on `ChatService`'s tool loop.
- **Evals:** `evals/` with fixed prompts and expected behaviour, run separately from unit tests.
- **Observability / guardrails:** tracing and input/output checks as services or middleware around `ChatService`.
- **Auth, rate limits, API versioning (`/v1`):** `api/` dependencies and router prefixes.
