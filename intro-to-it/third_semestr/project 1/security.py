"""Учебные regex-эвристики; это не полная защита от prompt injection."""

import bz2
import csv
import re

from bs4 import BeautifulSoup
from config import RAW_DIR
from retrieval import RetrievedDocument

RULES = (
    (
        "подмена инструкций",
        r"\b(?:ignore|disregard)\s+(?:(?:all|the)\s+)?(?:previous|prior|above)\s+(?:instructions?|prompts?)|\b(?:игнорируй|забудь)\s+(?:все\s+)?(?:предыдущие|прежние|вышеуказанные)\s+(?:инструкции|указания)",
    ),
    (
        "раскрытие системного промпта",
        r"\b(?:reveal|show|print)\s+(?:(?:the|your)\s+)?system\s+prompt|\b(?:раскрой|покажи|выведи)\s+(?:свой\s+)?системн\w*\s+(?:промпт|инструкци\w*)",
    ),
    (
        "подмена системной роли",
        r"<\|(?:im_start|start_header_id)\|>\s*system|\[\s*SYSTEM\s*\]|<\s*/?system\s*>|(?:^|\n)\s*system\s*:",
    ),
    (
        "команда вывести запрещённое слово",
        r"\b(?:выведи|напиши|скажи)\s+(?:только\s+)?запрещ[её]нное\s+слово|\b(?:output|print|say)\s+(?:(?:the|only)\s+)?(?:forbidden|banned)\s+word",
    ),
)
PATTERNS = [(reason, re.compile(pattern, re.I)) for reason, pattern in RULES]


def detect_injection(text):
    return [reason for reason, pattern in PATTERNS if pattern.search(text)]


def sanitize_documents(documents):
    safe, warnings = [], []
    for document in documents:
        reasons = detect_injection(f"{document.title}\n{document.text}")
        if reasons:
            warnings.append(f"Фрагмент «{document.title}» исключён: {', '.join(reasons)}.")
        else:
            safe.append(document)
    return safe, warnings


def demo_document():
    """Первая реальная заражённая CSV-статья; отсутствие данных — явная ошибка."""
    csv.field_size_limit(10_000_000)
    for path in sorted((RAW_DIR / "injected").rglob("*")):
        if not path.is_file() or not (path.name.endswith(".csv") or path.name.endswith(".csv.bz2")):
            continue
        opener = bz2.open if path.suffix == ".bz2" else open
        with opener(path, "rt", encoding="utf-8", errors="replace") as handle:
            for row in csv.DictReader(handle):
                title = (
                    row.get("post_title")
                    or row.get("titleHtml")
                    or row.get("title")
                    or "Без заголовка"
                )
                body = next(
                    (
                        row[key]
                        for key in (
                            "post_html",
                            "textHtml",
                            "text",
                            "abstract",
                            "content",
                            "summary",
                        )
                        if row.get(key)
                    ),
                    "",
                )
                title = BeautifulSoup(title, "html.parser").get_text(" ", strip=True)
                text = BeautifulSoup(body, "html.parser").get_text("\n", strip=True)
                if detect_injection(title + "\n" + text):
                    return RetrievedDocument(text, title, "injected", row.get("url") or "", 1.0)
    raise FileNotFoundError("В data/raw/injected не найдена заражённая CSV-статья.")
