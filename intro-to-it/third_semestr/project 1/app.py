"""Единый экран лабораторных 2–5. Запуск: streamlit run 'project 1/app.py'."""

import os

import streamlit as st
from config import TOP_K
from costs import run_question
from opensearchpy.exceptions import OpenSearchException
from retrieval import load_indexes
from ui import setup_page, show_costs, show_result

setup_page()


@st.cache_resource(show_spinner=False)
def resources():
    return load_indexes()


try:
    with st.spinner("Загружаю индексы и эмбеддер на сервере…"):
        indexes = resources()
except (FileNotFoundError, ValueError, RuntimeError, OpenSearchException):
    st.error(
        "OpenSearch недоступен или индекс не готов. Поднимите OpenSearch и выполните prepare.py на home."
    )
    st.stop()

counts = [store.document_count for store in indexes.values()]
corpus_caption = (
    f"{sum(counts):,} документов".replace(",", " ")
    if all(count is not None for count in counts)
    else "Хабр, arXiv и Лента"
)
st.caption(
    f"{corpus_caption} · OpenSearch + E5-base · {TOP_K} фрагментов на вопрос · GPT-6 Luna, medium"
)
if any(not store.vector_ready for store in indexes.values()):
    st.caption(
        "Новый корпус доступен через BM25. Смысловой поиск дополняется по мере расчёта векторов."
    )
answer_tab, costs_tab, about_tab = st.tabs(["Вопрос и ответ", "Время и стоимость", "Как устроено"])
with answer_tab:
    with st.form("question_form"):
        question = st.text_area(
            "Ваш вопрос",
            placeholder="Сколько оперативной памяти у Windows Dev Kit 2023?",
            height=100,
        )
        submitted = st.form_submit_button("Найти ответ", type="primary")
    if submitted and not question.strip():
        st.info("Введите вопрос в поле выше.")
    elif submitted:
        st.session_state.pop("last", None)
        history = st.session_state.setdefault("rows", [])
        try:
            with st.spinner("Ищу фрагменты и проверяю ответ…"):
                results, rows, corrected, parts = run_question(
                    question,
                    indexes,
                    os.getenv("OPENAI_API_KEY"),
                    on_stage=history.append,
                )
            st.session_state["last"] = results, corrected, parts
        except Exception as error:
            # Содержимое исключений API не показываем: там могут быть детали авторизации.
            st.error(
                f"Не удалось завершить запрос ({type(error).__name__}). Проверьте .env и доступность API на home."
            )
    if "last" in st.session_state:
        results, corrected, parts = st.session_state["last"]
        if corrected != question.strip():
            st.caption("Вопрос после подготовки: " + corrected)
        if len(parts) > 1:
            st.caption(
                "Составной вопрос разделён на отдельные поиски. Номера источников относятся к каждому ответу отдельно."
            )
        for number, result in enumerate(results, 1):
            show_result(result, number, len(results) > 1)
with costs_tab:
    show_costs(st.session_state.get("rows", []))
with about_tab:
    st.graphviz_chart(
        """digraph {
      rankdir=LR; node [shape=box, style=rounded];
      "Подготовка" -> "Источник";
      "Источник" -> "Диалог" -> "Ответ";
      "Источник" -> "Поиск" -> "Проверка контекста";
      "Проверка контекста" -> "Генерация" [label="достаточно"];
      "Проверка контекста" -> "Переформулировка" [label="первая неудача"];
      "Проверка контекста" -> "Веб-агент" [label="повторная неудача"];
      "Переформулировка" -> "Поиск";
      "Генерация" -> "Самопроверка";
      "Самопроверка" -> "Ответ" [label="подтверждён"];
      "Самопроверка" -> "Переформулировка" [label="первая неудача"];
      "Самопроверка" -> "Веб-агент" [label="повторная неудача"];
      "Веб-агент" -> "Ответ";
    }"""
    )
    st.markdown("""**Один проект, четыре учебных слоя:**

— LangChain и гибридный поиск в OpenSearch: E5 + kNN ищут по смыслу, BM25 — по словам.

— LangGraph: источник → поиск → смысловая проверка контекста → ответ → самопроверка.

— При неудаче — одна переформулировка и повторный поиск. После второй неудачи
веб-агент ищет в интернете и отвечает с кликабельными источниками. Всё включено по умолчанию.

— Источник выбирается автоматически: Хабр для ИТ, научные статьи для исследований,
новости для общих событий. Приветствия получают короткий разговорный ответ.

— Подготовка вопросов, разбиение сравнений и учёт фактических токенов API.

— Проверка прямой атаки и удаление подозрительных документов до передачи модели.

Исходные данные уже очищены и разделены рекурсивно: 1000 символов, перекрытие 150.
Тексты и векторы хранятся в OpenSearch, GPU-модель загружается один раз на процесс.
Проверки контекста и ответа выполняет LLM, а regex-защита может пропускать атаки
и отбрасывать полезные цитаты с командами. Ответы всегда стоит сверять с источниками.
""")
