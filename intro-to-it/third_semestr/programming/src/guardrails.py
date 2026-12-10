"""Лаба 6 маскирует данные. Лаба 7 дополнительно проверяет токсичность."""

import re
from functools import lru_cache

from .dlp import get_dlp
from .toxicity import get_toxicity

TOXIC_INPUT = "Запрос заблокирован. Переформулируйте его без оскорблений."
TOXIC_OUTPUT = "Ответ заблокирован фильтром токсичности."
LINK = re.compile(r"\[([^\]\n]+)\]\(<?https?://[^)]+\)")


def redact(value):
    """Маскируем значения до сериализации и сохраняем структуру."""
    if isinstance(value, str):
        return get_dlp().redact(LINK.sub(r"\1", value)).text
    if isinstance(value, dict):
        return {key: redact(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


class Guardrails:
    def __init__(self, lab):
        self.lab = lab

    def inspect(self, text):
        masked = get_dlp().redact(LINK.sub(r"\1", text))
        verdict = get_toxicity().classify(text) if self.lab == 7 else None
        return masked, verdict

    def toxic(self, text):
        return self.lab == 7 and get_toxicity().classify(text).blocked

    def document(self, row):
        if self.toxic(row.get("title", "") + "\n" + row.get("text", row.get("content", ""))):
            return None
        return redact(row)


@lru_cache(maxsize=2)
def guards(lab):
    return Guardrails(lab)


def soften(llm, text):
    """Отдельный эксперимент с фиксированным учебным примером."""
    answer = llm.ask(
        "Смягчение",
        "Переформулируй данный текст по-русски вежливо. Сохрани полезную часть. "
        "Сохрани маски <#PERSON> и другие. Верни одну нейтральную фразу.",
        text,
    )["text"]
    masked, verdict = guards(7).inspect(answer)
    return TOXIC_OUTPUT if verdict.blocked else masked.text, verdict
