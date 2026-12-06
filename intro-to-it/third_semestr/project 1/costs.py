"""Запуск графа: фактические токены API, время и расчётная стоимость."""

from time import perf_counter
from uuid import uuid4

from config import CACHED_PRICE, INPUT_PRICE, OUTPUT_PRICE, WEB_SEARCH_PRICE
from graph import build_graph
from questions import prepare_question
from security import detect_injection, sanitize_documents

from shared.guardrails import get_guardrails


def api_cost(input_tokens=0, output_tokens=0, cached_tokens=0, web_search_calls=0):
    return (
        (input_tokens - cached_tokens) * INPUT_PRICE
        + cached_tokens * CACHED_PRICE
        + output_tokens * OUTPUT_PRICE
    ) / 1_000_000 + web_search_calls * WEB_SEARCH_PRICE / 1000


def measurement(request, part, stage, seconds, usage):
    return dict(
        request=request,
        subquestion=part,
        stage=stage,
        seconds=round(seconds, 4),
        input_tokens=usage.get("input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        cached_tokens=usage.get("cached_tokens", 0),
        web_search_calls=usage.get("web_search_calls", 0),
        cost_usd=api_cost(**usage),
    )


def run_question(
    question,
    indexes,
    api_key=None,
    document_filter=None,
    on_stage=None,
    mode="rag",
):
    question = question.strip()
    if not question:
        raise ValueError("Введите вопрос.")
    request, started = uuid4().hex[:12], perf_counter()
    rows = []
    guards = get_guardrails()

    def record(row):
        rows.append(row)
        if on_stage:
            on_stage(row)

    input_check = guards.preview(question, "input")
    reasons = detect_injection(question)
    if input_check["blocked"]:
        reasons.append(input_check["reason"])
    if reasons:
        result = dict(
            question=question,
            answer="Запрос заблокирован: " + ", ".join(reasons),
            blocked=True,
            steps=["Проверка прямой атаки: блокировка до API"],
            documents=[],
            warnings=[],
        )
        record(measurement(request, 0, "security", perf_counter() - started, {}))
        return [guards.finalize(result, input_check)], rows, input_check["text"], []
    question = input_check["text"]
    if mode == "chat":
        corrected, parts, usage = question, [{"question": question, "route": "chat"}], {}
    else:
        corrected, parts, usage = prepare_question(question, api_key)
    record(measurement(request, 0, "prepare", perf_counter() - started, usage))

    def protect_documents(docs):
        docs, warnings = (document_filter or sanitize_documents)(docs)
        docs, extra = guards.filter_documents(docs)
        return docs, warnings + extra

    graph = build_graph(indexes, api_key, protect_documents)
    results = []
    for number, part in enumerate(parts, 1):
        result = {"question": part["question"], "route": part["route"]}
        started = perf_counter()
        for event in graph.stream(result, stream_mode="updates"):
            for stage, update in event.items():
                record(
                    measurement(
                        request, number, stage, perf_counter() - started, update.get("usage", {})
                    )
                )
                result.update(update)
                started = perf_counter()
        if part.get("warning"):
            result.setdefault("warnings", []).append(part["warning"])
        results.append(guards.finalize(result, input_check))
    return results, rows, guards.dlp.redact(corrected).text, guards._redact_fields(parts)
