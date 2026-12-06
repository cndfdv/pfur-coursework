"""Общий экран. Запуск из корня: streamlit run 'project 1/app.py'."""

import json
from time import perf_counter
from uuid import uuid4

import streamlit as st
from config import INDEX_DIR, LAB_STAGE, LLM_MODEL, REASONING_EFFORT, ROOT, SOURCES, TOP_K
from costs import measurement, run_question
from llm import neutralize_text, usage
from shared.guardrails import get_guardrails
from ui import setup_page, show_costs, show_preview, show_result

setup_page()

API_ERROR = "Не удалось выполнить запрос. Проверьте ключ в .env и доступность API, затем повторите."


@st.cache_resource(show_spinner=False)
def resources():
    if all((INDEX_DIR / source / "meta.json").is_file() for source in SOURCES):
        from retrieval import load_indexes

        return load_indexes()
    from demo import load_demo_indexes

    return load_demo_indexes()


def show_question(mode, indexes, placeholder):
    rag = mode == "rag"
    with st.form(f"form_{mode}"):
        question = st.text_area(
            "Ваш вопрос" if rag else "Ваше сообщение",
            placeholder=placeholder,
            max_chars=8000,
            height=100,
            key=f"draft_{mode}",
        )
        submitted = st.form_submit_button("Найти ответ" if rag else "Отправить", type="primary")
    last_key = f"result_{mode}"
    if submitted:
        st.session_state.pop(last_key, None)
        if not question.strip():
            st.info("Введите вопрос в поле выше." if rag else "Введите сообщение в поле выше.")
        else:
            try:
                with st.spinner("Проверяю ввод и готовлю ответ…"):
                    results, _, _, _ = run_question(
                        question,
                        indexes,
                        on_stage=st.session_state["rows"].append,
                        mode=mode,
                    )
                st.session_state[last_key] = results
            except Exception:
                # Исключение может содержать сведения об авторизации.
                st.error(API_ERROR)
    results = st.session_state.get(last_key, [])
    if len(results) > 1:
        st.caption(
            "Составной вопрос разделён на поиски. Нумерация источников начинается заново для каждого ответа."
        )
    for number, result in enumerate(results, 1):
        show_result(result, number, len(results) > 1)


def show_examples(guards):
    folder = "lab_6_dlp" if LAB_STAGE == 6 else "lab_7_toxicity"
    examples = json.loads((ROOT / folder / "examples.json").read_text(encoding="utf-8"))
    st.write("Все примеры вымышлены. Локальная проверка не обращается к API.")
    for direction, label in (("input", "Проверка ввода"), ("output", "Проверка вывода")):
        st.subheader(label)
        for index, example in enumerate(examples[direction]):
            with st.expander(example["title"]):
                st.caption("Исходный учебный текст")
                st.text(example["text"])
                key = f"example_{direction}_{index}"
                if st.button("Проверить локально", key=f"run_{key}"):
                    st.session_state.pop(key, None)
                    try:
                        with st.spinner("Проверяю пример…"):
                            st.session_state[key] = guards.preview(
                                example["text"], direction=direction
                            )
                    except Exception:
                        st.error("Проверка не завершилась. Попробуйте ещё раз.")
                if key in st.session_state:
                    show_preview(st.session_state[key], include_text=True)

    if LAB_STAGE == 7 and examples.get("detox"):
        st.subheader("Смягчение формулировки")
        st.caption(
            "Кнопка вызывает API на выбранном учебном тексте. Ответ проходит повторную локальную проверку."
        )
        for index, example in enumerate(examples["detox"]):
            with st.expander(example["title"]):
                st.caption("Исходный учебный текст")
                st.text(example["text"])
                key = f"detox_{index}"
                if st.button("Смягчить через API", key=f"run_{key}", type="primary"):
                    st.session_state.pop(key, None)
                    started = perf_counter()
                    try:
                        with st.spinner("Смягчаю формулировку и проверяю результат…"):
                            result = neutralize_text(example["text"])
                        st.session_state["rows"].append(
                            measurement(
                                uuid4().hex[:12],
                                0,
                                "detox",
                                perf_counter() - started,
                                usage(result),
                            )
                        )
                        st.session_state[key] = result
                    except Exception:
                        st.error(API_ERROR)
                if key in st.session_state:
                    result = st.session_state[key]
                    if result.blocked:
                        st.warning("Ответ заблокирован повторной проверкой.")
                    else:
                        st.text(result.text)
                    if result.safety:
                        show_preview(result.safety)


def show_workflow():
    st.graphviz_chart(
        """digraph {
      rankdir=TB; node [shape=box, style=rounded];
      "Ввод" -> "Проверка ввода";
      "Проверка ввода" -> "Поиск" [label="RAG"];
      "Проверка ввода" -> "Диалог" [label="беседа"];
      "Поиск" -> "Фильтрация документов" -> "Проверка контекста";
      "Проверка контекста" -> "Генерация" [label="достаточно"];
      "Генерация" -> "Самопроверка";
      "Проверка контекста" -> "Повторный поиск или веб";
      "Самопроверка" -> "Повторный поиск или веб" [label="нужна проверка"];
      "Повторный поиск или веб" -> "Поиск" [label="одна попытка"];
      "Повторный поиск или веб" -> "Проверка вывода" [label="ответ веб-агента"];
      "Самопроверка" -> "Проверка вывода" [label="подтверждён"];
      "Диалог" -> "Проверка вывода";
      "Проверка вывода" -> "Ответ";
    }"""
    )
    st.markdown(
        "DLP маскирует выбранные типы данных во вводе, документах и ответе. "
        "Фильтр prompt injection проверяет ввод и документы. "
        "Если контекста не хватает или самопроверка отклоняет ответ, "
        "граф пробует переформулировать запрос и повторить поиск, затем обращается к веб-агенту."
    )
    if LAB_STAGE == 7:
        st.markdown(
            "Локальный классификатор также оценивает токсичность ввода, "
            "документов и ответа. Балл модели описывает её оценку текста."
        )


try:
    with st.spinner("Готовлю локальные средства проверки…"):
        guards = get_guardrails()
except Exception:
    st.error(
        "Не удалось загрузить локальную модель защиты. Проверьте доступность файлов модели и повторите."
    )
    if st.button("Повторить загрузку модели"):
        st.rerun()
    st.stop()

try:
    with st.spinner("Загружаю поисковые индексы…"):
        indexes = resources()
except Exception:
    st.error("Индексы недоступны. Проверьте OpenSearch и подготовку индексов на home.")
    if st.button("Повторить загрузку индексов"):
        st.rerun()
    st.stop()

is_demo = any(getattr(store, "is_demo", False) for store in indexes.values())
if is_demo:
    st.info(
        "Учебный корпус BM25 содержит вымышленные документы. Примеры не описывают реальные компании или цены WTI."
    )
    placeholder = "Как работает семантический поиск?"
else:
    counts = [store.document_count for store in indexes.values()]
    corpus = (
        f"{sum(counts):,} документов".replace(",", " ")
        if all(count is not None for count in counts)
        else "Хабр, arXiv и Лента"
    )
    st.caption(f"{corpus} · OpenSearch + E5-base")
    if any(not store.vector_ready for store in indexes.values()):
        st.caption("Для корпусов без готовых векторов доступен поиск BM25.")
    placeholder = "Сколько оперативной памяти у Windows Dev Kit 2023?"

st.caption(f"До {TOP_K} фрагментов на вопрос · {LLM_MODEL}, {REASONING_EFFORT}")
st.session_state.setdefault("rows", [])
rag_tab, chat_tab, examples_tab, costs_tab, about_tab = st.tabs(
    ["RAG", "Беседа", "Примеры защиты", "Время и стоимость", "Как устроено"]
)
with rag_tab:
    show_question("rag", indexes, placeholder)
with chat_tab:
    show_question("chat", indexes, "Расскажи о семантическом поиске простыми словами")
with examples_tab:
    show_examples(guards)
with costs_tab:
    show_costs(st.session_state["rows"])
with about_tab:
    show_workflow()
