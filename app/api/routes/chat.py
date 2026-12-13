import uuid
from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.api.deps import get_chat_service
from app.core.exceptions import ConversationNotFoundError
from app.schemas.chat import (
    ChatRequest,
    ConversationResponse,
    ErrorEvent,
    Message,
    RequestContext,
    StreamEvent,
)
from app.services.chat_service import ChatService

router = APIRouter(tags=["chat"])


def _ndjson(events: Iterator[StreamEvent]) -> Iterator[str]:
    """Send each event as one JSON line; if the reply fails midway, end with an error event.

    The HTTP status was already sent with the first chunk, so an error status is no
    longer possible. The service has already logged the failure.
    """
    try:
        for event in events:
            yield event.model_dump_json() + "\n"
    except Exception:
        yield ErrorEvent(message="The response was interrupted").model_dump_json() + "\n"


@router.post("/chat")
def chat(
    request: ChatRequest,
    http_request: Request,
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> StreamingResponse:
    conversation_id = str(request.conversation_id) if request.conversation_id else None
    try:
        # TODO(images) step 2 - pass request.images through (add an `images` parameter to start_turn).
        turn = service.start_turn(request.message, conversation_id)
    except ConversationNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e

    context = RequestContext(
        request_id=str(uuid.uuid4()),
        client_ip=http_request.client.host if http_request.client else None,
        user_agent=http_request.headers.get("user-agent"),
    )
    return StreamingResponse(
        _ndjson(service.stream_reply(turn, context)),
        media_type="application/x-ndjson",
        headers={"X-Conversation-Id": turn.conversation_id},
    )


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: UUID,
    service: Annotated[ChatService, Depends(get_chat_service)],
) -> ConversationResponse:
    try:
        conversation = service.get_conversation(str(conversation_id))
    except ConversationNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return ConversationResponse(
        id=conversation.id,
        messages=[Message(role=m.role, content=m.content) for m in conversation.messages],
    )
