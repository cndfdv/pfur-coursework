"""LangChain-промпты и OpenRouter. Каждый платный вызов учитывается отдельно."""

import json
import os
import time
from functools import lru_cache

import httpx
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import SystemMessage
from langchain_core.runnables import RunnableLambda

from .config import MODEL, BASE_URL


@lru_cache(maxsize=4)
def model_prices(model: str) -> dict:
    try:
        response = httpx.get(f"{BASE_URL}/models", timeout=15)
        response.raise_for_status()
        return next((m["pricing"] for m in response.json()["data"] if m["id"] == model), {})
    except (httpx.HTTPError, KeyError, ValueError):
        return {}


class OpenRouter:
    def __init__(self, calls: list[dict], request_id: int, model=MODEL):
        self.calls = calls
        self.request_id = request_id
        self.model = model

    def ask(self, stage: str, system: str, data, *, structured=False, web=False, max_tokens=1100):
        prompt = ChatPromptTemplate.from_messages([SystemMessage(content=system), ("human", "{data}")])
        payload_text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
        chain = prompt | RunnableLambda(lambda value: self._send(stage, value, structured, web, max_tokens))
        # Даже в JSON-режиме провайдер иногда добавляет пояснение после объекта.
        # Одна повторная попытка исправляет формат и тоже попадает в расходы.
        for attempt in range(2 if structured else 1):
            result = chain.invoke({"data": payload_text})
            if not structured:
                return result
            text = result["text"].strip()
            if text.startswith("```") and "\n" in text:
                text = text.split("\n", 1)[1].rsplit("```", 1)[0]
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
            if attempt == 0:
                payload_text += "\nОтвет нужен ровно одним JSON-объектом, без Markdown и пояснений до или после него."
        raise ValueError(f"Модель вернула некорректный JSON на этапе «{stage}». Попробуйте повторить запрос.")

    def _send(self, stage, value, structured, web, max_tokens):
        key = os.getenv("OPENROUTER_API_KEY", "").strip()
        if not key:
            raise ValueError("Добавьте OPENROUTER_API_KEY в локальный файл .env и перезапустите приложение.")
        messages = [{"role": "system" if m.type == "system" else "user", "content": m.content} for m in value.to_messages()]
        payload = {"model": self.model, "messages": messages, "temperature": 0.1, "max_tokens": max_tokens}
        if structured:
            payload["response_format"] = {"type": "json_object"}
        if web:
            payload["plugins"] = [{"id": "web", "engine": "exa", "max_results": 3}]
        started = time.monotonic()
        response = httpx.post(f"{BASE_URL}/chat/completions", headers={"Authorization": f"Bearer {key}", "X-Title": "Programming RAG Lab"}, json=payload, timeout=90)
        if response.status_code != 200:
            explanations = {401: "Проверьте ключ OpenRouter.", 402: "Недостаточно средств OpenRouter.", 429: "OpenRouter ограничил частоту запросов. Повторите чуть позже."}
            raise RuntimeError(explanations.get(response.status_code, f"OpenRouter: ошибка {response.status_code}."))
        result = response.json()
        usage = result.get("usage", {})
        cost = usage.get("cost")
        actual = cost is not None
        if cost is None:
            prices = model_prices(self.model)
            if prices:
                cost = int(usage.get("prompt_tokens", 0)) * float(prices.get("prompt", 0)) + int(usage.get("completion_tokens", 0)) * float(prices.get("completion", 0))
                cost += 0.007 if web else 0
        self.calls.append({"request": self.request_id, "stage": stage, "model": result.get("model", self.model),
                           "input_tokens": usage.get("prompt_tokens", 0), "output_tokens": usage.get("completion_tokens", 0),
                           "cost_usd": float(cost) if cost is not None else None, "billing": "API" if actual else "оценка" if cost is not None else "нет данных",
                           "web": web, "seconds": round(time.monotonic()-started, 2)})
        if result.get("error"):
            raise RuntimeError("OpenRouter сообщил об ошибке генерации. Попробуйте ещё раз.")
        message = result["choices"][0]["message"]
        citations = [a["url_citation"] for a in message.get("annotations", []) if a.get("type") == "url_citation"]
        return {"text": message.get("content") or "", "citations": citations}
