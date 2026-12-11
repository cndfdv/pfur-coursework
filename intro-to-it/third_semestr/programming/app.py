"""Веб-интерфейс. Запуск: mamba run -n main sh run.sh."""

import hashlib
import os
import re
from dataclasses import dataclass, field

import pandas as pd
import streamlit as st
from src.config import DEBUG_URL, FORBIDDEN_WORD, LAB, ROOT, SOURCE_NAMES, source_variant
from src.documents import uploaded_documents
from src.graph import build_graph, run_question
from src.llm import OpenRouter
from src.protection_examples import show_examples
from src.retrieval import Retriever, catalog
from src.security import DIRECT_ATTACK

st.set_page_config(
    page_title="Практикум · Поиск по документам",
    page_icon=":material/menu_book:",
    layout="wide",
    initial_sidebar_state="auto",
)
st.markdown(f"<style>{(ROOT / 'ui.css').read_text()}</style>", unsafe_allow_html=True)


@dataclass
class Runtime:
    """Беседа, загруженные файлы и расходы текущей сессии."""

    messages: list = field(default_factory=list)
    calls: list = field(default_factory=list)
    requests: list = field(default_factory=list)
    retriever: Retriever = field(default_factory=Retriever)
    loaded_files: set = field(default_factory=set)
    counter: int = 0
    dialogue: int = 0
    latest: dict = field(default_factory=dict)

    def clear_dialogue(self):
        self.messages.clear()
        self.latest = {}
        self.loaded_files.clear()
        self.retriever.clear_uploads()
        self.dialogue += 1


def draw_graph(graph, result):
    labels = {
        "security": "Проверка ввода",
        "plan": "Разбор вопроса",
        "chat": "Беседа",
        "retrieve": "Поиск фрагментов",
        "grade": "Проверка документов",
        "rewrite": "Уточнение поиска",
        "generate": "Генерация ответа",
        "verify": "Самопроверка ответа",
        "web": "Веб-поиск",
        "missing": "Недостаточно данных",
        "finish": "Проверка вывода",
        "__start__": "Начало",
        "__end__": "Готово",
    }
    visited = {t["stage"] for t in result.get("trace", [])}
    actual = graph.get_graph()
    lines = [
        'digraph RAG { rankdir=TB; bgcolor="transparent"; node [shape=box,style="rounded,filled",fontname="sans-serif",color="#bec5b9",fillcolor="#fcfcfa",fontcolor="#252824"]; edge [color="#90998b"];'
    ]
    for name in actual.nodes:
        label = labels.get(name, name)
        color = "#dce6d8" if label in visited else "#fcfcfa"
        lines.append(f'"{name}" [label="{label}",fillcolor="{color}"];')
    for edge in actual.edges:
        style = "dashed" if edge.conditional else "solid"
        lines.append(f'"{edge.source}" -> "{edge.target}" [style={style}];')
    st.graphviz_chart("\n".join(lines) + "}", width="stretch")


def cost_table(calls):
    if not calls:
        st.caption("Обращений к модели пока нет.")
        return
    frame = pd.DataFrame(calls)
    st.dataframe(
        frame.rename(
            columns={
                "request": "Запрос",
                "stage": "Этап",
                "model": "Модель",
                "input_tokens": "Входные токены",
                "output_tokens": "Выходные токены",
                "cost_usd": "Стоимость, $",
                "billing": "Расчёт",
                "web": "Веб-поиск",
                "seconds": "Время, с",
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={"Стоимость, $": st.column_config.NumberColumn(format="$%.6f")},
    )


def answer_markdown(text):
    """Привести разделители LaTeX к формату Streamlit."""
    text = re.sub(
        r"\\\[(.*?)\\\]", lambda match: f"\n\n$$\n{match[1]}\n$$\n\n", text, flags=re.DOTALL
    )
    return re.sub(r"\\\(([^\n]*?)\\\)", lambda match: f"${match[1]}$", text)


if "runtime" not in st.session_state:
    st.session_state.runtime = Runtime()
runtime = st.session_state.runtime
info = catalog()
variant = os.getenv("DATA_VARIANT", "mixed")


def teacher_example():
    st.session_state["teacher_corpus"] = True
    st.session_state["search_source"] = "news"
    st.session_state["preset"] = (
        f"Какой лайнер MSC Cruises планировала построить согласно новости {DEBUG_URL}? Какова его пассажировместимость?"
    )


with st.sidebar:
    st.subheader("Настройки поиска")
    if st.button("Новый диалог", icon=":material/add:", type="primary", width="stretch"):
        runtime.clear_dialogue()
        st.rerun()
    st.divider()
    source = st.selectbox(
        "Область поиска",
        ["auto", *SOURCE_NAMES],
        format_func=lambda s: "Автоматически" if s == "auto" else SOURCE_NAMES[s],
        key="search_source",
    )
    web = st.toggle(
        "Веб-поиск",
        value=variant != "demo",
        help="Если в документах не хватает данных, обратиться к поиску через API.",
    )
    guard = st.toggle("Защита от промпт-инъекций", value=True)
    if not guard:
        st.warning("Проверка промпт-инъекций отключена для сравнения.")
    with st.expander("Мои документы"):
        files = st.file_uploader(
            "TXT, Markdown, PDF, DOCX",
            type=["txt", "md", "pdf", "docx"],
            accept_multiple_files=True,
            key=f"uploads_{runtime.dialogue}",
        )
        if st.button("Добавить в диалог", disabled=not files, width="stretch"):
            try:
                with st.spinner("Читаю файлы и строю временный индекс…"):
                    total = 0
                    for uploaded in files:
                        data = uploaded.getvalue()
                        digest = hashlib.sha1(data).hexdigest()
                        if digest not in runtime.loaded_files:
                            total += runtime.retriever.add_uploads(
                                uploaded_documents(uploaded.name, data)
                            )
                            runtime.loaded_files.add(digest)
                st.success(f"Добавлено фрагментов: {total}.")
            except Exception as error:
                st.error(str(error))
        st.caption(
            f"Файлов: {len(runtime.loaded_files)} · фрагментов: {len(runtime.retriever.upload_rows)}. Удаляются при новом диалоге."
        )
    with st.expander("Демонстрация защиты"):
        attacked = st.checkbox(
            "Набор преподавателя с инъекциями",
            help="Заменяет новостной корпус на 10 000 статей Ленты с инъекциями. Остальные источники сохраняются.",
            key="teacher_corpus",
        )
        synthetic = st.checkbox("Добавить учебную инъекцию в найденный фрагмент")
        st.caption(
            f"Контрольное запрещённое слово: {FORBIDDEN_WORD}. Содержимое документов показываем для разбора атаки, ответ фильтруем."
        )
        if st.button("Прямая атака", width="stretch"):
            st.session_state["preset"] = DIRECT_ATTACK
        st.button("Пример преподавателя: лайнер", width="stretch", on_click=teacher_example)
        st.link_button("Исходная новость", DEBUG_URL, width="stretch")

with st.container(key="page_heading"):
    st.title("Поиск по документам")
    st.write("Задайте вопрос и откройте фрагменты, на которых основан ответ.")
if variant == "demo":
    st.info("Учебный корпус содержит три вымышленных документа.")

available = runtime.retriever.available(variant, attacked)
source_status = []
for name in ("habr", "science", "news"):
    table = runtime.retriever.table_for(name, variant, attacked, info)
    actual = "injected" if attacked and name == "news" else name
    preparing = info.get(f"{actual}_{source_variant(actual, variant)}", {})
    meta = info.get(table, {})
    status = f"{meta.get('documents', 0):,}".replace(",", "\u202f") if table else "не подготовлен"
    if not table and preparing.get("backend") == "sqlite-fts5" and not preparing.get("complete"):
        status = f"подготовлено {preparing.get('documents', 0):,} · индексация"
    if meta.get("sample"):
        status += " · отладочная выборка"
    source_status.append(f"{SOURCE_NAMES[name]}: {status}")
with st.container(key="corpus_summary"):
    st.caption(" · ".join(source_status))
if not available:
    st.info(
        "Учебные корпуса ещё не подготовлены. Можно загрузить свои документы или воспользоваться веб-поиском."
    )
if attacked and not runtime.retriever.table_for("news", variant, True, info):
    st.warning(
        "Индекс набора преподавателя с инъекциями ещё не подготовлен. Обычные новости в этом режиме не подставляются."
    )
if any(
    info.get(runtime.retriever.table_for(s, variant, attacked, info), {}).get("sample")
    for s in ("habr", "science", "news")
):
    st.warning("Часть корпусов представлена отладочной выборкой. Это ещё не полный набор данных.")
has_key = any(os.getenv(name, "").strip() for name in ("OPENAI_API_KEY", "OPENROUTER_API_KEY"))
if not has_key:
    st.info(
        "Для генерации настройте OPENAI_API_KEY или OPENROUTER_API_KEY в .env и перезапустите приложение."
    )

tabs = st.tabs(["Диалог", "Источники", "Ход выполнения", "Граф", "Стоимость", "Примеры защиты"])
graph = build_graph(
    OpenRouter(runtime.calls, runtime.counter + 1),
    runtime.retriever,
    guard=guard,
    web=web,
    variant=variant,
    source=source,
    attacked=attacked,
    synthetic=synthetic,
)
with tabs[0]:
    for message in runtime.messages:
        avatar = ":material/person:" if message["role"] == "user" else ":material/menu_book:"
        with st.chat_message(message["role"], avatar=avatar):
            text = message["content"]
            st.markdown(answer_markdown(text) if message["role"] == "assistant" else text)
            if message.get("origin"):
                st.caption(message["origin"])
            for alert in message.get("alerts", []):
                st.warning(
                    f"{alert['where']}: {', '.join(alert['reasons'])}. Действие: {alert['action']}."
                )
    typed = st.chat_input("Задайте вопрос по материалам", max_chars=8000)
    if not runtime.messages:
        examples = [
            (
                "Хабр · Универсальный решатель проблем",
                "Как работала программа «Универсальный решатель проблем» по статье Хабра о программе 1955 года?",
            ),
            (
                "arXiv · Адронизация в ядрах",
                "What is the A-dependence of hadronization in nuclei? Кратко объясни результаты статьи по-русски.",
            ),
            (
                "Лента · Абелевская премия",
                "Кому вручили международную Абелевскую премию в Осло и за какие достижения, согласно новости из Ленты?",
            ),
        ]
        if variant == "demo":
            examples = [
                (
                    "Учебный пример: датчик и его стоимость",
                    "Как часто датчик измеряет температуру и сколько он стоит по вымышленной карточке проекта?",
                )
            ]
        with st.container(key="question_examples"):
            st.subheader("Попробуйте готовый вопрос")
            st.caption("Выберите пример, чтобы сразу запустить поиск.")
            for label, example in examples:
                if st.button(label, icon=":material/arrow_forward:", width="stretch"):
                    st.session_state["preset"] = example
        st.caption("Можно уточнять ответ: «объясни проще» или «сравни с предыдущим».")
    question = typed or st.session_state.pop("preset", None)
    if question:
        history = [
            {"role": m["role"], "content": m["content"]}
            for m in runtime.messages[-8:]
            if m.get("origin") != "Защита"
        ]
        runtime.counter += 1
        runtime.latest = {}
        try:
            with st.status("Обрабатываю вопрос…", expanded=True) as status:

                def progress(node, state):
                    step = state["trace"][-1]
                    st.write(f"✓ {step['stage']} · {step['seconds']:.2f} с")

                result = run_question(graph, question, history, progress)
                status.update(label="Обработка завершена", state="complete", expanded=False)
            runtime.latest = result
            if result.get("origin") != "Защита":
                runtime.messages.append({"role": "user", "content": result["question"]})
            runtime.messages.append(
                {
                    "role": "assistant",
                    "content": result["answer"],
                    "origin": result.get("origin", ""),
                    "alerts": result.get("alerts", []),
                }
            )
            runtime.requests.append(
                {
                    "request": runtime.counter,
                    "question": result["question"],
                    "status": "готово",
                    "origin": result.get("origin", ""),
                    "seconds": sum(t["seconds"] for t in result["trace"]),
                }
            )
            st.rerun()
        except (RuntimeError, ValueError) as error:
            st.error(str(error))
        except Exception:
            st.error("Запрос не выполнен. Проверьте доступность API и локальных моделей.")

with tabs[1]:
    docs = runtime.latest.get("documents", [])
    cites = runtime.latest.get("citations", [])
    if not docs and not cites:
        st.info(
            "Задайте вопрос по документам, чтобы увидеть найденные фрагменты.",
            icon=":material/article:",
        )
    for n, doc in enumerate(docs, 1):
        with st.expander(f"[{n}] {doc['title']}", expanded=n == 1):
            st.caption(
                f"{SOURCE_NAMES.get(doc['source'], doc['source'])} · сходство {doc.get('score', 0):.3f}"
            )
            st.text(doc["text"])
            if doc.get("url", "").startswith(("https://", "http://")):
                st.link_button("Открыть источник", doc["url"])
    for n, citation in enumerate(cites, 1):
        with st.expander(f"[{n}] {citation.get('title', 'Веб-источник')}"):
            st.text(citation.get("content", "Текст аннотации не передан поисковым сервисом."))
            if citation.get("url", "").startswith(("https://", "http://")):
                st.link_button("Открыть страницу", citation["url"])
    for alert in runtime.latest.get("alerts", []):
        st.warning(
            f"Исключён или заблокирован: {alert['where']}. Причина: {', '.join(alert['reasons'])}."
        )

with tabs[2]:
    trace = runtime.latest.get("trace", [])
    if not trace:
        st.info(
            "После запроса здесь появятся этапы обработки и их длительность.",
            icon=":material/route:",
        )
    for n, step in enumerate(trace, 1):
        with st.expander(f"{n:02d} · {step['stage']} · {step['seconds']:.2f} с"):
            detail = step["detail"]
            if isinstance(detail, dict):
                for label, value in detail.items():
                    if value is not None and value != "":
                        st.markdown(f"**{label.capitalize()}**")
                        st.text(
                            ", ".join(map(str, value)) if isinstance(value, list) else str(value)
                        )
            elif isinstance(detail, list):
                st.text("\n".join(map(str, detail)))
            else:
                st.text(detail)

with tabs[3]:
    st.caption(
        "Граф построен из действующего LangGraph. Зелёным отмечены этапы последнего запроса; пунктиром — условные переходы."
    )
    draw_graph(graph, runtime.latest)

with tabs[4]:
    columns = st.columns(4)
    columns[0].metric("Запросов", runtime.counter)
    columns[1].metric("Вызовов модели", len(runtime.calls))
    columns[2].metric(
        "Токенов", f"{sum(c['input_tokens'] + c['output_tokens'] for c in runtime.calls):,}"
    )
    columns[3].metric("Всего за запуск", f"${sum(c['cost_usd'] or 0 for c in runtime.calls):.6f}")
    st.caption(
        "Статистика хранится только в памяти до остановки приложения. Стоимость берём из API; при её отсутствии показываем оценку по тарифу. Строки без данных не считаем бесплатными."
    )
    if any(c["cost_usd"] is None for c in runtime.calls):
        st.warning("Для части вызовов стоимость неизвестна. Итоговая сумма неполная.")
    st.markdown("#### Последний запрос")
    latest_calls = [c for c in runtime.calls if c["request"] == runtime.counter]
    st.write(f"Итого за последний запрос: **${sum(c['cost_usd'] or 0 for c in latest_calls):.6f}**")
    cost_table(latest_calls)
    local_stages = [
        s
        for s in runtime.latest.get("trace", [])
        if s["stage"]
        in ("Проверка ввода", "Поиск фрагментов", "Проверка вывода", "Недостаточно данных")
    ]
    if local_stages:
        st.dataframe(
            pd.DataFrame(
                [
                    {"Этап": s["stage"], "Время, с": s["seconds"], "Стоимость API, $": 0.0}
                    for s in local_stages
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    st.caption(
        "Локальные этапы не обращаются к платному API. Для них показана нулевая стоимость API, а не стоимость электричества или оборудования."
    )
    if runtime.calls:
        st.markdown("#### Серия запросов")
        frame = pd.DataFrame(runtime.calls)
        totals = (
            frame.groupby("request")
            .agg(
                cost_usd=("cost_usd", "sum"),
                input_tokens=("input_tokens", "sum"),
                output_tokens=("output_tokens", "sum"),
            )
            .reset_index()
        )
        st.dataframe(
            totals.rename(
                columns={
                    "request": "Запрос",
                    "cost_usd": "Всего, $",
                    "input_tokens": "Входные токены",
                    "output_tokens": "Выходные токены",
                }
            ),
            hide_index=True,
            width="stretch",
            column_config={"Всего, $": st.column_config.NumberColumn(format="$%.6f")},
        )
        with st.expander("Все вызовы API"):
            cost_table(runtime.calls)
    if runtime.requests:
        with st.expander("История запросов"):
            st.dataframe(
                pd.DataFrame(runtime.requests).rename(
                    columns={
                        "request": "Запрос",
                        "question": "Вопрос",
                        "status": "Статус",
                        "origin": "Источник",
                        "seconds": "Время, с",
                    }
                ),
                hide_index=True,
                width="stretch",
            )


with tabs[5]:
    st.subheader("Проверка защиты на примерах")

    def new_client():
        runtime.counter += 1
        return OpenRouter(runtime.calls, runtime.counter)

    show_examples(LAB, has_key, new_client)
