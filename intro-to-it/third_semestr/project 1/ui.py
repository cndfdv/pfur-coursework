"""Оформление и вывод результатов; вычисления находятся в отдельных файлах."""

import base64
from pathlib import Path

import pandas as pd
import streamlit as st
from config import CACHED_PRICE, INPUT_PRICE, LAB_STAGE, OUTPUT_PRICE, SOURCES, WEB_SEARCH_PRICE


@st.cache_data
def styles():
    css = ""
    for family in ("Lora", "Manrope"):
        for subset in ("latin", "cyrillic"):
            font = Path(__file__).parent / "assets" / "fonts" / f"{family.lower()}-{subset}.woff2"
            encoded = base64.b64encode(font.read_bytes()).decode()
            ranges = "U+0400-052F,U+2116" if subset == "cyrillic" else "U+0000-00FF,U+2000-206F"
            css += f"@font-face{{font-family:{family};src:url(data:font/woff2;base64,{encoded});font-weight:400 700;unicode-range:{ranges};font-display:swap;}}"
    return (
        "<style>"
        + css
        + """
    .stApp{background:#f6f5f1;color:#202923;font-family:Manrope,sans-serif}
    .stMainBlockContainer{max-width:1120px;padding-top:2.5rem}
    h1{font-family:Lora,serif!important;font-weight:400!important;letter-spacing:-.035em}
    h2,h3,p,label,input,textarea,button{font-family:Manrope,sans-serif!important}
    h2{font-size:1.3rem!important} h3{font-size:1.1rem!important}
    [data-testid=stForm],[data-testid=stExpander]{background:white;border-radius:14px}
    button{min-height:44px;border-radius:9px!important}
    button[kind=primary]{background:#126b3c;color:white;border-color:#126b3c}
    a{color:#126b3c} :focus-visible{outline:2px solid #126b3c!important;outline-offset:3px}
    @media(max-width:720px){.stMainBlockContainer{padding:1.5rem 1rem} input,textarea{font-size:16px!important}}
    </style>"""
    )


def setup_page():
    st.set_page_config(page_title="Project 1 · Поиск по документам", layout="wide")
    st.markdown(styles(), unsafe_allow_html=True)
    protection = "DLP" if LAB_STAGE == 6 else "DLP и проверка токсичности"
    st.caption(f"Практикум по программированию · Лабораторная {LAB_STAGE}")
    st.title("Ответы с опорой на документы")
    st.write(f"Поиск по документам и беседа с моделью. Защита ввода и вывода — {protection}.")


def show_preview(preview, include_text=False):
    if preview["blocked"]:
        st.warning(preview.get("reason") or "Текст заблокирован.")
    else:
        st.success("Текст прошёл проверку.")
    if include_text and not preview["blocked"]:
        st.caption("Текст после проверки")
        st.text(preview["text"])
    redactions = preview.get("redactions", {})
    summary = ", ".join(f"{kind} — {count}" for kind, count in sorted(redactions.items()))
    st.caption(f"Замены DLP: {summary or 'нет'}")
    score = preview.get("toxicity")
    if score is not None:
        st.caption(f"Балл токсичности модели: {score:.3f} по шкале от 0 до 1")


def show_result(result, number, multiple):
    st.subheader(f"Ответ {number}" if multiple else "Ответ")
    blocked = result.get("blocked", False)
    if blocked:
        st.warning(result["answer"] or "Запрос или ответ заблокирован.")
        st.caption("Измените формулировку в поле выше и отправьте её снова.")
    else:
        st.write(result["answer"])
    safety = result.get("safety", {})
    if safety:
        with st.expander("Проверка безопасности"):
            for direction, label in (("input", "Ввод"), ("output", "Вывод")):
                if preview := safety.get(direction):
                    st.markdown(f"**{label}**")
                    show_preview(preview, include_text=direction == "input")
    if not blocked and result.get("web_sources"):
        st.caption("Веб-источники ответа")
        for source in result["web_sources"]:
            if source["url"].startswith(("https://", "http://")):
                st.link_button(source["title"], source["url"])
    for warning in dict.fromkeys(result.get("warnings", [])):
        st.warning(warning)
    with st.expander("Как получен ответ"):
        for step in result.get("steps", []):
            st.write("— " + step)
    documents = [] if blocked else result.get("documents", [])
    for i, doc in enumerate(documents, 1):
        with st.expander(f"[{i}] {doc.title}"):
            score = f"cosine {doc.score:.3f}" if doc.score is not None else "найден по BM25"
            st.caption(f"{SOURCES.get(doc.source, 'Учебный пример')} · {score}")
            st.text(doc.text)
            if doc.url.startswith(("https://", "http://")):
                st.link_button("Открыть источник", doc.url)


def show_costs(rows):
    st.caption(
        f"USD / 1M токенов: вход {INPUT_PRICE}, кэш {CACHED_PRICE}, выход {OUTPUT_PRICE}. Reasoning входит в выход."
    )
    st.caption(f"Веб-поиск: ${WEB_SEARCH_PRICE:g} / 1000 поисковых обращений + токены.")
    if not rows:
        st.info("После первого вопроса здесь появятся время, токены и стоимость этапов.")
        return
    frame = pd.DataFrame(rows)
    a, b, c, d = st.columns(4)
    a.metric("Запросов", frame.request.nunique())
    b.metric("Стоимость API", f"${frame.cost_usd.sum():.6f}")
    c.metric("Общее время", f"{frame.seconds.sum():.2f} с")
    frame["web_search_calls"] = frame.get("web_search_calls", 0)
    d.metric("Веб-поисков", int(frame.web_search_calls.sum()))
    metrics = [
        "seconds",
        "input_tokens",
        "cached_tokens",
        "output_tokens",
        "web_search_calls",
        "cost_usd",
    ]
    columns = {
        "seconds": st.column_config.NumberColumn("Секунды", format="%.3f"),
        "cost_usd": st.column_config.NumberColumn("USD", format="$%.8f"),
    }
    st.dataframe(
        frame.groupby("request", sort=False)[metrics].sum(), column_config=columns, width="stretch"
    )
    with st.expander("Затраты каждого этапа"):
        st.dataframe(frame, hide_index=True, column_config=columns, width="stretch")
    st.download_button("Скачать CSV", frame.to_csv(index=False), "project1-costs.csv", "text/csv")
    st.caption(
        "История хранится в текущей вкладке. В цену входят вызовы API; работа локального GPU не учтена."
    )
