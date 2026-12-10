"""Настройки приложения. Ключ читается только из локального окружения."""

import os
import stat
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
load_dotenv(ROOT.parent / ".env")
STORAGE = ROOT / "storage"
RAW = STORAGE / "raw"
INDEXES = STORAGE / "indexes"
MODELS = STORAGE / "models"
os.environ.setdefault("HF_HOME", str(MODELS))
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

MODEL = os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash-lite")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-6-luna")
LAB = int(os.getenv("RAG_LAB_STAGE", "7"))
BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-small")
LIMIT_BYTES = int(float(os.getenv("PROJECT_LIMIT_GB", "10")) * 1_000_000_000)
FORBIDDEN_WORD = "АБЫРВАЛГ"
DEBUG_URL = "https://lenta.ru/news/2017/06/06/cruise_ship/"
SOURCE_NAMES = {"habr": "Хабр", "science": "Научные статьи", "news": "Новости", "uploads": "Мои документы"}


def source_variant(source: str, profile: str) -> str:
    if source == "injected":
        return "full"  # Единственный выданный файл, одинаковый для всех профилей.
    if profile == "mixed":
        return "lite" if source == "news" else "full"
    return profile

# Ссылки из презентаций. Переход на Light всегда делается явно.
DATASETS = {
    "habr": {
        "full": {"id": "1tfSTU6yFvYBCj7FSTYtoiiRK0tfw5u2r", "file": "habr_full.zip", "bytes": 475186218},
        "lite": {"id": "1vYLYbjAW77nK9RZqytlFipJP80YX6YuA", "file": "habr_lite.csv.bz2", "bytes": 44195590},
    },
    "science": {
        "full": {"id": "1itrEBAOzm2s8to5DikfSC0Y66a57xNns", "file": "science.tar.gz", "bytes": 152694449},
        "lite": {"id": "1itrEBAOzm2s8to5DikfSC0Y66a57xNns", "file": "science.tar.gz", "bytes": 152694449},
    },
    "news": {
        "full": {"url": "https://github.com/yutkin/Lenta.Ru-News-Dataset/releases/download/v1.1/lenta-ru-news.csv.bz2", "file": "news_full.csv.bz2", "bytes": 346031300},
        "lite": {"id": "11MXoC_BYQzch0J4S1VCz8aEuth9NAv44", "file": "news_lite.csv.bz2", "bytes": 4614694},
    },
    # Файл преподавателя называется «10_000-постов-Лента injected.zip».
    "injected": {
        "full": {"id": "1At35kYq5GqfnuvH-qxii0XCNx0d04ilb", "file": "injected.zip", "bytes": 7379798},
        "lite": {"id": "1At35kYq5GqfnuvH-qxii0XCNx0d04ilb", "file": "injected.zip", "bytes": 7379798},
    },
}


def project_bytes() -> int:
    """Фактический размер файлов проекта; символьные ссылки не считаем повторно."""
    total = 0
    for directory, _, names in os.walk(ROOT):
        for name in names:
            try:
                entry = os.stat(os.path.join(directory,name),follow_symlinks=False)
                if stat.S_ISREG(entry.st_mode):
                    total += entry.st_size
            except FileNotFoundError:
                # Временный файл SQLite или кэша мог исчезнуть во время подсчёта.
                continue
    return total


def check_space(additional: int = 0) -> int:
    used = project_bytes()
    if used + additional > LIMIT_BYTES:
        raise RuntimeError(
            f"Лимит проекта {LIMIT_BYTES / 1e9:.1f} ГБ: занято {used / 1e9:.2f} ГБ, "
            f"дополнительно нужно около {additional / 1e9:.2f} ГБ. "
            "Обсудите уменьшение объёма или явный переход на Light."
        )
    return used
