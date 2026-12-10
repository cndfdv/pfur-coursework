"""Маскирование персональных данных и сумм в учебном RAG."""

import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

_MASK = re.compile(r"<#[A-Z][A-Z0-9_]*>")
_NUMBER = r"(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d+)?"
_CURRENCY = (
    r"₽|\$|€|£|руб(?:ль|ля|лей|лю|лём|лях)?|"
    r"доллар(?:а|ов|у|ами|ах)?|евро|фунт(?:а|ов)?|RUB|USD|EUR|GBP"
)
_PATTERNS = (
    ("URL", re.compile(r"(?:https?://|ftp://|\bwww\.)[^\s<>\"«»]+", re.IGNORECASE)),
    (
        "EMAIL",
        re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+@[\w-]+(?:\.[\w-]+)+"),
    ),
    (
        "PHONE",
        re.compile(
            r"(?<!\d)(?:\+7|[78])[ -]*(?:\(\d{3}\)|\d{3})[ -]*\d{3}[ -]*\d{2}[ -]*\d{2}(?!\d)"
        ),
    ),
    (
        "MONEY",
        re.compile(
            rf"(?<![\d.,])(?:{_NUMBER}[^\S\n]*(?:{_CURRENCY})(?!\w)"
            rf"|[₽$€£][^\S\n]*{_NUMBER}(?!\d))",
            re.IGNORECASE,
        ),
    ),
)
_ORG_CONTEXT = re.compile(
    r"(?i:\b(?:компани[яиюей]+|на\s+бирже))[^\S\n]+"
    r'[«"]?(?P<name>[A-ZА-ЯЁ][A-Za-zА-Яа-яЁё0-9&-]*(?:[^\S\n]+[A-ZА-ЯЁ][A-Za-zА-Яа-яЁё0-9&-]*)*)'
)
_NER_TYPES = {"PER": "PERSON", "ORG": "ORG"}
# Частые технические сокращения в вопросах курса не являются названиями организаций.
_TECH_TERMS = {"RAG", "DLP", "LLM", "NLP", "API", "BM25", "WTI"}


@dataclass
class Redaction:
    """Безопасный текст и число новых замен каждого типа."""

    text: str
    counts: dict[str, int]


@dataclass(frozen=True)
class _Span:
    start: int
    stop: int
    kind: str


def _merge_overlaps(spans: list[_Span]) -> list[_Span]:
    """Скрыть весь диапазон пересекающихся находок одной маской."""
    merged: list[_Span] = []
    for span in sorted(spans, key=lambda span: (span.start, -span.stop)):
        if merged and span.start < merged[-1].stop:
            previous = merged[-1]
            merged[-1] = _Span(previous.start, max(previous.stop, span.stop), previous.kind)
        else:
            merged.append(span)
    return merged


def _hide(text: str, spans: list[_Span], replacement: str = " ") -> str:
    """Убрать известные значения, сохранив индексы и переносы строк."""
    characters = list(text)
    for span in spans:
        for index in range(span.start, span.stop):
            if not characters[index].isspace():
                characters[index] = replacement
    return "".join(characters)


class DLPRedactor:
    """Объединяет NER Natasha и шаблоны для структурированных данных."""

    def __init__(self) -> None:
        from natasha import Doc, NewsEmbedding, NewsNERTagger, Segmenter

        self._doc = Doc
        self._segmenter = Segmenter()
        self._tagger = NewsNERTagger(NewsEmbedding())

    def redact(self, text: str) -> Redaction:
        counts: Counter[str] = Counter()
        # После замены контекст NER меняется. Проверяем его до стабильного результата.
        while spans := self._find_spans(text):
            counts.update(span.kind for span in spans)
            for span in reversed(spans):
                text = f"{text[: span.start]}<#{span.kind}>{text[span.stop :]}"
        return Redaction(text, dict(counts))

    def _find_spans(self, text: str) -> list[_Span]:
        existing = [_Span(*match.span(), "MASK") for match in _MASK.finditer(text)]
        searchable = _hide(text, existing, "<")
        spans = []
        for kind, pattern in _PATTERNS:
            for match in pattern.finditer(searchable):
                stop = match.end()
                if kind == "URL":
                    value = match.group().rstrip(".,!?;:")
                    for opening, closing in (("(", ")"), ("[", "]")):
                        while value.endswith(closing) and value.count(closing) > value.count(
                            opening
                        ):
                            value = value[:-1]
                    stop = match.start() + len(value)
                spans.append(_Span(match.start(), stop, kind))
        spans.extend(
            _Span(*match.span("name"), "ORG") for match in _ORG_CONTEXT.finditer(searchable)
        )

        known = existing + spans
        ner_input = _hide(text, known)
        if ner_input.strip():
            document = self._doc(ner_input)
            document.segment(self._segmenter)
            document.tag_ner(self._tagger)
            for entity in document.spans:
                kind = _NER_TYPES.get(entity.type)
                overlaps_known = any(
                    entity.start < span.stop and span.start < entity.stop for span in known
                )
                technical = ner_input[entity.start : entity.stop].upper() in _TECH_TERMS
                if kind and not overlaps_known and not technical:
                    spans.append(_Span(entity.start, entity.stop, kind))

        return _merge_overlaps(spans)


@lru_cache(maxsize=1)
def get_dlp() -> DLPRedactor:
    """Загрузить модели Natasha один раз на процесс."""
    return DLPRedactor()
