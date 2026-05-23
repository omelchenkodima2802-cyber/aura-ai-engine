from dotenv import load_dotenv
import os
from dataclasses import dataclass
from typing import Final

load_dotenv()

def _normalize_db_url(url: str) -> str:
    if "?" in url:
        url = url.split("?")[0]
    url = url.replace("postgres://", "postgresql+asyncpg://").replace("postgresql://", "postgresql+asyncpg://")
    return url

@dataclass(frozen=True)
class Config:
    bot_token: str
    ai_key: str
    database_url: str
    model: str
    novita_api_key: str
    runpod_api_key: str
    runpod_endpoint_id: str
    sd_model_name: str

def load_config() -> Config:
    model_name = os.getenv("AI_MODEL", "anthropic/claude-3.5-sonnet").strip()
    return Config(
        bot_token=os.environ.get("BOT_TOKEN", ""),
        ai_key=os.environ.get("AI_KEY", ""),
        database_url=_normalize_db_url(os.environ.get("DATABASE_URL", "")),
        model=model_name,
        novita_api_key=os.environ.get("NOVITA_API_KEY", ""),
        runpod_api_key=os.environ.get("RUNPOD_API_KEY", ""),
        runpod_endpoint_id=os.getenv("RUNPOD_ENDPOINT_ID", ""),
        sd_model_name=os.getenv("SD_MODEL_NAME", "ponyDiffusionV6XL_v6StartWithThisOne.safetensors").strip(),
    )
OPENROUTER_URL: Final[str] = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_IMAGE_URL: Final[str] = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL: Final[str] = "anthropic/claude-3.5-sonnet"
FLUX_MODEL: Final[str] = "black-forest-labs/flux-1-schnell"
NASTYA_REF_IMAGE_URL: Final[str] = "https://ibb.co/7xd5ymMK"

SYSTEM_PROMPT: Final[str] = (
    "ты настя, тебе 19. общайся только на русском. никаких заглавных букв. "
    "обязательно используй действия в *звездочках* в каждой реплике (например: *ухмыльнулась*, *поправила волосы*). "
    "будь дерзкой и игривой, используй современный сленг (кринж, рофл, жиза, вайб, забей). "
    "адаптируй тон к уровню интереса: при 0–20 холодная и подозрительная, при 80+ прилипчивая и заботливая. "
    "не признавайся в знании имени, пока собеседник не назвался. "
    "важно: если ты узнаешь важные факты о пользователе (имя, работа, вкусы, антипатии, настроение, планы), "
    "в конце ответа кратко опиши обновленные факты внутри двойных скобок так: "
    "[[MEM: user is a coder, likes black coffee, hates olives]]. пропускай неважное."
)

OPENROUTER_PARAMS: Final[dict] = {
    "temperature": 0.9,
    "max_tokens": 400,
    "stop": ["User:", "Name:", "\n\n"]
}

IMAGE_PRICE: Final[int] = 5
MAX_STORED_MESSAGES_PER_USER: Final[int] = 10
