"""Настройки общего учебного проекта. Ключ хранится в ../.env."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INDEX_DIR = DATA_DIR / "indexes"
CACHE_DIR = DATA_DIR / "project1"
SOURCES = {"habr": "Хабр", "science": "Научные статьи", "news": "Новости"}
EMBEDDING_MODEL = "deepvk/USER2-small"
LLM_MODEL = "gpt-6-luna"
REASONING_EFFORT = "medium"
TOP_K = 10
CANDIDATES = 20
# Standard API, USD / 1M токенов. Проверено по OpenAI Docs 13.11.2026.
INPUT_PRICE = float(os.getenv("OPENAI_INPUT_PRICE", "0.10"))
CACHED_PRICE = float(os.getenv("OPENAI_CACHED_PRICE", "0.01"))
OUTPUT_PRICE = float(os.getenv("OPENAI_OUTPUT_PRICE", "0.50"))
