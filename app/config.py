"""Application configuration and structured logging setup."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Global application settings loaded from environment variables and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Paths & Database
    database_url: str = Field(default="sqlite:///data/jobpilot.db", alias="DATABASE_URL")
    data_dir: Path = Field(default=Path("data"), alias="DATA_DIR")

    # LLM Provider Configuration
    llm_provider_order: str = Field(
        default="gemini,groq,openrouter,ollama",
        alias="LLM_PROVIDER_ORDER",
    )

    # Ollama
    ollama_base_url: str = Field(default="http://localhost:11434", alias="OLLAMA_BASE_URL")
    ollama_model: str = Field(default="llama3.2:3b", alias="OLLAMA_MODEL")

    # Gemini (Least token-consuming, high-efficiency model: gemini-flash-lite-latest)
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(default="gemini-flash-lite-latest", alias="GEMINI_MODEL")

    # Groq
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="llama-3.3-70b-versatile", alias="GROQ_MODEL")

    # OpenRouter
    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")
    openrouter_model: str = Field(
        default="meta-llama/llama-3.2-3b-instruct:free",
        alias="OPENROUTER_MODEL",
    )

    # Job Sources
    adzuna_app_id: str = Field(default="", alias="ADZUNA_APP_ID")
    adzuna_app_key: str = Field(default="", alias="ADZUNA_APP_KEY")
    adzuna_country: str = Field(default="in", alias="ADZUNA_COUNTRY")
    jooble_api_key: str = Field(default="", alias="JOOBLE_API_KEY")

    # Gmail / Calendar
    google_credentials_file: str = Field(
        default="credentials.json", alias="GOOGLE_CREDENTIALS_FILE"
    )
    google_token_file: str = Field(default="token.json", alias="GOOGLE_TOKEN_FILE")
    gmail_alerts_label: str = Field(default="jobpilot/alerts", alias="GMAIL_ALERTS_LABEL")
    gmail_tracking_label: str = Field(default="jobpilot", alias="GMAIL_TRACKING_LABEL")
    max_daily_email_sends: int = Field(default=10, alias="MAX_DAILY_EMAIL_SENDS")

    # Notifications
    telegram_bot_token: str = Field(default="", alias="TELEGRAM_BOT_TOKEN")
    telegram_chat_id: str = Field(default="", alias="TELEGRAM_CHAT_ID")

    # Optional Portal Credentials (only used if you enable auto-login; stored locally in .env)
    naukri_email: str = Field(default="", alias="NAUKRI_EMAIL")
    naukri_password: str = Field(default="", alias="NAUKRI_PASSWORD")
    portal_login_email: str = Field(default="", alias="PORTAL_LOGIN_EMAIL")
    portal_login_password: str = Field(default="", alias="PORTAL_LOGIN_PASSWORD")

    # Scoring weights
    weight_embedding: float = Field(default=0.35, alias="WEIGHT_EMBEDDING")
    weight_keyword: float = Field(default=0.20, alias="WEIGHT_KEYWORD")
    weight_rules: float = Field(default=0.15, alias="WEIGHT_RULES")
    weight_llm: float = Field(default=0.30, alias="WEIGHT_LLM")

    @property
    def providers(self) -> List[str]:
        """Return ordered list of LLM provider names."""
        return [p.strip().lower() for p in self.llm_provider_order.split(",") if p.strip()]

    @property
    def master_dir(self) -> Path:
        return self.data_dir / "master"

    @property
    def generated_dir(self) -> Path:
        return self.data_dir / "generated"

    @property
    def runtime_mode_file(self) -> Path:
        return self.data_dir / "runtime_mode.json"

    def is_ai_enabled(self) -> bool:
        """Return whether AI mode (Gemini Flash-Lite) is enabled vs Non-AI deterministic mode."""
        try:
            if self.runtime_mode_file.exists():
                data = json.loads(self.runtime_mode_file.read_text(encoding="utf-8"))
                return bool(data.get("use_ai", True)) and bool(self.gemini_api_key)
        except Exception:
            pass
        return bool(self.gemini_api_key)

    def set_ai_enabled(self, enabled: bool) -> bool:
        """Persist AI / Non-AI mode toggle to `data/runtime_mode.json`."""
        self.ensure_dirs()
        self.runtime_mode_file.write_text(
            json.dumps({"use_ai": bool(enabled)}, indent=2),
            encoding="utf-8",
        )
        return self.is_ai_enabled()

    def ensure_dirs(self) -> None:
        """Ensure required local data directories exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.master_dir.mkdir(parents=True, exist_ok=True)
        self.generated_dir.mkdir(parents=True, exist_ok=True)


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure structured logging for JobPilot."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    return logging.getLogger("jobpilot")


settings = Settings()
logger = setup_logging()

