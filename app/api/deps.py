"""Composition root: the one place that decides which concrete classes are used.

Everything else depends on abstractions. To swap a vendor, a storage backend or
the tool set, change it here (or override these in tests with
app.dependency_overrides).
"""
from functools import lru_cache
from typing import Annotated

from anthropic import Anthropic
from fastapi import Depends

from app.core.config import Settings, get_settings
from app.llm.anthropic_provider import AnthropicProvider
from app.llm.base import LLMProvider
from app.prompts.system import PHYSICIST_SYSTEM_PROMPT
from app.repositories.base import ChatLogRepository
from app.repositories.conversation_base import ConversationRepository
from app.repositories.json_file import JsonFileChatLogRepository
from app.repositories.sqlite_conversation import SqliteConversationRepository
from app.services.chat_service import ChatService
from app.tools.add_duration import AddDurationTool
from app.tools.current_datetime import CurrentDateTimeTool
from app.tools.registry import ToolRegistry


@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    return AnthropicProvider(
        Anthropic(api_key=settings.anthropic_api_key),
        settings.anthropic_model_name,
        thinking=settings.thinking_enabled,
    )


@lru_cache
def get_tool_registry() -> ToolRegistry:
    return ToolRegistry([CurrentDateTimeTool(), AddDurationTool()])


@lru_cache
def get_chat_log_repository() -> ChatLogRepository:
    return JsonFileChatLogRepository(get_settings().chat_log_path)


@lru_cache
def get_conversation_repository() -> ConversationRepository:
    return SqliteConversationRepository(get_settings().conversation_db_path)


def get_chat_service(
    settings: Annotated[Settings, Depends(get_settings)],
    provider: Annotated[LLMProvider, Depends(get_llm_provider)],
    tools: Annotated[ToolRegistry, Depends(get_tool_registry)],
    log_repository: Annotated[ChatLogRepository, Depends(get_chat_log_repository)],
    conversations: Annotated[ConversationRepository, Depends(get_conversation_repository)],
) -> ChatService:
    return ChatService(
        provider,
        tools,
        log_repository,
        conversations,
        system_prompt=PHYSICIST_SYSTEM_PROMPT,
        max_tokens=settings.max_tokens,
        max_tool_rounds=settings.max_tool_rounds,
    )
