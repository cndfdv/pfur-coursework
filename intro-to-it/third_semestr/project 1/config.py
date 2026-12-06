"""Настройки общего учебного проекта. Ключ хранится в ../.env."""

import os
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
LAB_STAGE = int(os.getenv("RAG_LAB_STAGE", "7"))
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
LIGHT_INDEX_DIR = DATA_DIR / "indexes"
CACHE_DIR = DATA_DIR / "project1"
FULL_RAW_DIR = CACHE_DIR / "raw_full"
INDEX_DIR = CACHE_DIR / "indexes_full"
SOURCES = {"habr": "Хабр", "science": "Научные статьи", "news": "Новости"}
EMBEDDING_MODEL = "intfloat/multilingual-e5-base"
EMBEDDING_REVISION = "d128750597153bb5987e10b1c3493a34e5a4502a"
EMBEDDING_DIM = 768
EMBEDDING_BATCH = 256
DOCUMENT_PREFIX = "passage: "
QUERY_PREFIX = "query: "
EMBEDDING_MAX_TOKENS = 512
OPENSEARCH_URL = os.getenv("OPENSEARCH_URL", "http://127.0.0.1:9201")
SEARCH_PREFIX = "course-project1"
LLM_MODEL = "gpt-6-luna"
REASONING_EFFORT = "medium"
TOP_K = 15
CANDIDATES = 20
# Standard API, USD / 1M токенов. Проверено по OpenAI Docs 13.11.2026.
INPUT_PRICE = float(os.getenv("OPENAI_INPUT_PRICE", "0.10"))
CACHED_PRICE = float(os.getenv("OPENAI_CACHED_PRICE", "0.01"))
OUTPUT_PRICE = float(os.getenv("OPENAI_OUTPUT_PRICE", "0.50"))
WEB_SEARCH_PRICE = float(os.getenv("OPENAI_WEB_SEARCH_PRICE", "10"))  # USD / 1000 поисков
