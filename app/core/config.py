from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root (the folder that holds .env, frontend/ and logs/).
BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_name: str = "Default App"

    # Anthropic
    anthropic_api_key: str
    anthropic_model_name: str

    # Chat behaviour
    max_tokens: int = 1000
    max_tool_rounds: int = 5
    # Adaptive thinking: the model decides how much to think before answering.
    # Needs a model that supports it (Claude 4.6 or newer); set THINKING_ENABLED=false otherwise.
    thinking_enabled: bool = True

    # Paths
    frontend_dir: Path = BASE_DIR / "frontend"
    chat_log_path: Path = BASE_DIR / "logs" / "chat_log.json"
    conversation_db_path: Path = BASE_DIR / "data" / "conversations.db"

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
