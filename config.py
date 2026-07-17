import json
import os
from pathlib import Path

from dotenv import load_dotenv

_ENV_LOADED = False


def _load_dotenv():
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    env_path = Path(__file__).resolve().parent / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path)
    _ENV_LOADED = True


def _load_json_config() -> dict:
    config_path = Path(__file__).resolve().parent / "config.json"
    if config_path.exists():
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


_load_dotenv()
_JSON_CONFIG = _load_json_config()


def get(key: str, default=None) -> str | None:
    """Return env var value, falling back to config.json, then default."""
    value = os.getenv(key)
    if value is not None:
        return value
    value = _JSON_CONFIG.get(key)
    if value is not None:
        if not isinstance(value, str):
            return str(value)
        return value
    return default


def get_int(key: str, default: int = 0) -> int:
    value = get(key)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def get_float(key: str, default: float = 0.0) -> float:
    value = get(key)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def get_bool(key: str, default: bool = False) -> bool:
    value = get(key, "").lower()
    if not value:
        return default
    return value in ("1", "true", "yes", "on")


class Settings:
    @property
    def email_sender(self) -> str | None:
        return get("EMAIL_SENDER")

    @property
    def email_receiver(self) -> str | None:
        return get("EMAIL_RECEIVER")

    @property
    def email_app_password(self) -> str | None:
        return get("EMAIL_APP_PASSWORD")

    @property
    def telegram_bot_token(self) -> str | None:
        return get("TELEGRAM_BOT_TOKEN")

    @property
    def telegram_chat_id(self) -> str | None:
        return get("TELEGRAM_CHAT_ID")

    @property
    def webhook_url(self) -> str | None:
        return get("WEBHOOK_URL")

    @property
    def check_interval_minutes(self) -> int:
        return get_int("CHECK_INTERVAL_MINUTES", 60)

    @property
    def cooldown_hours(self) -> float:
        return get_float("COOLDOWN_HOURS", 6.0)

    @property
    def channels(self) -> list[str]:
        raw = get("CHANNELS", "email,telegram,desktop")
        return [c.strip() for c in raw.split(",") if c.strip()]

    @property
    def log_level(self) -> str:
        return get("LOG_LEVEL", "INFO")

    @property
    def log_file(self) -> str | None:
        return get("LOG_FILE")

    @property
    def log_to_file_enabled(self) -> bool:
        return get_bool("LOG_TO_FILE", bool(self.log_file))

    @property
    def database_url(self) -> str:
        return get("DATABASE_URL", "price_tracker.db")

    @property
    def redis_url(self) -> str | None:
        return get("REDIS_URL") or get("KV_URL")

    @property
    def user_agents(self) -> list[str]:
        agents = _JSON_CONFIG.get("USER_AGENTS", [])
        if agents:
            return agents
        return [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:120.0) Gecko/20100101 Firefox/120.0",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15",
        ]


settings = Settings()
