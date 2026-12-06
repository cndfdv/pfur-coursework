"""Три точки защиты: ввод, найденные документы и финальный ответ."""

import os
import re
from dataclasses import fields, is_dataclass, replace
from functools import lru_cache

from shared.dlp import get_dlp


class Guardrails:
    def __init__(self, stage=7):
        self.dlp = get_dlp()
        self.toxicity = None
        if stage >= 7:
            from shared.toxicity import get_toxicity

            self.toxicity = get_toxicity()

    def preview(self, text, direction="input"):
        # Удаляем target ссылок: адрес тоже может раскрывать личность.
        readable = re.sub(r"\[([^\]\n]+)\]\(https?://[^)]+\)", r"\1", text)
        redacted = self.dlp.redact(readable)
        verdict = self.toxicity.classify(text) if self.toxicity else None
        blocked = bool(verdict and verdict.blocked)
        reason = "Обнаружен токсичный контент." if blocked else "Проверка пройдена."
        if blocked:
            safe_text = "Ответ заблокирован фильтром токсичности."
            if direction == "input":
                safe_text = "Запрос заблокирован фильтром токсичности. Переформулируйте его без оскорблений."
        else:
            safe_text = redacted.text
        return dict(
            text=safe_text,
            blocked=blocked,
            redactions=redacted.counts,
            toxicity=verdict.score if verdict else None,
            reason=reason,
        )

    def filter_documents(self, documents):
        safe, warnings = [], []
        for doc in documents:
            checked = self.preview(doc.text, "output")
            title = self.preview(doc.title, "output")
            if checked["blocked"] or title["blocked"]:
                warnings.append("Найденный фрагмент исключён фильтром токсичности.")
                continue
            safe.append(
                replace(
                    doc,
                    text=checked["text"],
                    title=title["text"],
                    url=self.dlp.redact(doc.url).text,
                )
            )
            if checked["redactions"] or title["redactions"]:
                warnings.append("В найденных фрагментах замаскированы чувствительные сведения.")
        return safe, warnings

    def _redact_fields(self, value):
        if isinstance(value, str):
            return self.dlp.redact(value).text
        if isinstance(value, list):
            return [self._redact_fields(item) for item in value]
        if isinstance(value, dict):
            return {key: self._redact_fields(item) for key, item in value.items()}
        if is_dataclass(value):
            return replace(
                value,
                **{
                    field.name: self._redact_fields(getattr(value, field.name))
                    for field in fields(value)
                },
            )
        return value

    def finalize(self, result, input_check):
        checked = self.preview(result["answer"], "output")
        result = self._redact_fields(result)
        result["answer"] = checked["text"]
        result["blocked"] = result.get("blocked", False) or checked["blocked"]
        result["safety"] = {"input": input_check, "output": checked}
        # Причины LLM могут цитировать ответ; такие строки также не показываем.
        if self.toxicity:
            result["steps"] = [
                self.preview(step, "output")["text"] for step in result.get("steps", [])
            ]
        return result


@lru_cache(maxsize=2)
def _guards(stage):
    return Guardrails(stage)


def get_guardrails():
    return _guards(int(os.getenv("RAG_LAB_STAGE", "7")))
