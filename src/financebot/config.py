import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo


def _env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None:
        return default
    return value


@dataclass(frozen=True)
class Config:
    telegram_token: str
    openrouter_api_key: str
    model_name: str
    base_url: str
    excel_path: str
    categories_path: str
    tz: ZoneInfo
    admin_chat_id: int
    daily_hour: int
    daily_minute: int
    weekly_day: int
    weekly_hour: int
    weekly_minute: int


def load_config() -> Config:
    telegram_token = _env("TELEGRAM_BOT_TOKEN")
    openrouter_api_key = _env("OPENROUTER_API_KEY")
    if not telegram_token:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN")
    if not openrouter_api_key:
        raise RuntimeError("Missing OPENROUTER_API_KEY")

    model_name = _env("MODEL_NAME", "openai/gpt-4o-mini")
    base_url = _env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    excel_path = _env("FINANCE_EXCEL_PATH", "finance.xlsx")
    categories_path = _env("FINANCE_CATEGORIES_PATH", "data/custom_categories.json")
    admin_chat_id_raw = _env("ADMIN_CHAT_ID")
    if not admin_chat_id_raw:
        raise RuntimeError("Missing ADMIN_CHAT_ID")

    tz_name = _env("REPORT_TZ", "Europe/Moscow")
    tz = ZoneInfo(tz_name)

    daily_hour = int(_env("REPORT_DAILY_HOUR", "22"))
    daily_minute = int(_env("REPORT_DAILY_MINUTE", "0"))

    # Monday=0 .. Sunday=6 (APScheduler cron uses 0-6)
    weekly_day = int(_env("REPORT_WEEKLY_DAY", "6"))
    weekly_hour = int(_env("REPORT_WEEKLY_HOUR", "9"))
    weekly_minute = int(_env("REPORT_WEEKLY_MINUTE", "0"))

    return Config(
        telegram_token=telegram_token,
        openrouter_api_key=openrouter_api_key,
        model_name=model_name,
        base_url=base_url,
        excel_path=excel_path,
        categories_path=categories_path,
        tz=tz,
        admin_chat_id=int(admin_chat_id_raw),
        daily_hour=daily_hour,
        daily_minute=daily_minute,
        weekly_day=weekly_day,
        weekly_hour=weekly_hour,
        weekly_minute=weekly_minute,
    )
