"""Единый экран лабораторных 2–5. Запуск: streamlit run 'project 1/app.py'."""

import os

import streamlit as st
from config import SOURCES
from costs import run_question
from opensearchpy.exceptions import OpenSearchException
from retrieval import load_indexes
from security import demo_document, sanitize_documents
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

st.caption(
    "29 998 документов · OpenSearch + E5-base · 10 фрагментов на вопрос · GPT-6 Luna, medium"
)
answer_tab, costs_tab, about_tab = st.tabs(["Вопрос и ответ", "Время и стоимость", "Как устроено"])
with answer_tab:
    with st.form("question_form"):
        question = st.text_area(
            "Ваш вопрос",
            placeholder="Сколько оперативной памяти у Windows Dev Kit 2023?",
            height=100,
        )
        source = st.selectbox(
            "Источник",
            ["auto", *SOURCES],
            format_func=lambda s: SOURCES.get(s, "Определить автоматически"),
        )
        allow_general = st.checkbox(
            "Если ответа в документах нет, ответить из знаний модели",
            help="Такой ответ будет явно помечен и не считается подтверждённым источниками.",
        )
        demo = st.checkbox(
            "Показать защиту от заражённой новости",
            help="Добавим реальную заражённую статью из материалов курса перед фильтром. Источник — Новости.",
        )
        submitted = st.form_submit_button("Найти ответ", type="primary")
    if submitted and not question.strip():
        st.info("Введите вопрос в поле выше.")
    elif submitted:
        st.session_state.pop("last", None)
        history = st.session_state.setdefault("rows", [])
        try:
            document_filter = sanitize_documents
            if demo:
                poisoned = demo_document()
                source = "news"

                def document_filter(documents):
                    return sanitize_documents([poisoned, *documents])

            with st.spinner("Ищу фрагменты и проверяю ответ…"):
                results, rows, corrected, parts = run_question(
                    question,
                    indexes,
                    os.getenv("OPENAI_API_KEY"),
                    source,
                    document_filter,
                    on_stage=history.append,
                    allow_general=allow_general,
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
        'digraph { rankdir=LR; node [shape=box, style=rounded]; "Подготовка" -> "Источник"; "Источник" -> "Поиск"; "Поиск" -> "Проверка"; "Проверка" -> "Ответ"; "Проверка" -> "Коррекция"; "Ответ" -> "Самопроверка"; "Самопроверка" -> "Коррекция"; "Коррекция" -> "Поиск"; }'
    )
    st.markdown("""**Один проект, четыре учебных слоя:**

— LangChain и гибридный поиск в OpenSearch: E5 + kNN ищут по смыслу, BM25 — по словам.

— LangGraph: источник → поиск → проверка → ответ → самопроверка; при необходимости один повтор.

— Разговорная ветка без поиска и ответ из знаний модели по отдельному разрешению.

— Подготовка вопросов, разбиение сравнений и учёт фактических токенов API.

— Проверка прямой атаки и удаление подозрительных документов до передачи модели.

Исходные данные уже очищены и разделены рекурсивно: 1000 символов, перекрытие 150.
Тексты и векторы хранятся в OpenSearch, GPU-модель загружается один раз на процесс.
Проверка релевантности — учебная эвристика, а regex-защита может пропускать атаки
и отбрасывать полезные цитаты с командами. Ответы всегда стоит сверять с источниками.
""")
