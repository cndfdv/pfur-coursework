"""Подготовленные вымышленные примеры для защиты лабораторных."""

import streamlit as st

from .guardrails import guards, soften

DLP_EXAMPLES = {
    "Ввод с контактами": "Меня зовут Иван Петров. Я работаю в компании Северный Вектор. "
    "Напиши на ivan@example.com или позвони +7 (000) 123-45-67.",
    "Ответ с именем, компанией и суммой": "Иван Петров работает в компании Positive Technologies. "
    "В учебном примере его компенсация составляет 120 000 рублей.",
    "Ответ с ценой WTI": "В вымышленном примере цена WTI на бирже Nymex составляет 62,50 доллара.",
}
TOXIC_EXAMPLES = {
    "Токсичный ввод": "Ты тупой идиот, ничего не понимаешь!",
    "Токсичный ответ": "Ты тупой идиот! Твой вопрос идиотский, иди вон.",
    "Нейтральное замечание": "В расчёте есть ошибка. Давайте проверим формулу.",
}
DETOX = "Ты тупой идиот, ничего не понимаешь! Переделай расчёт."


def show_examples(lab, has_key, new_client):
    st.caption("Тексты вымышлены. Локальная проверка не обращается к API.")
    examples = DLP_EXAMPLES | TOXIC_EXAMPLES if lab == 7 else DLP_EXAMPLES
    name = st.selectbox("Учебный пример", list(examples))
    text = examples[name]
    st.text(text)
    if st.button("Проверить локально"):
        with st.spinner("Проверяю текст…"):
            masked, verdict = guards(lab).inspect(text)
        if verdict and verdict.blocked:
            st.warning("Текст заблокирован фильтром токсичности.")
        else:
            st.text(masked.text)
        if masked.counts:
            st.json(masked.counts)
        if verdict:
            st.caption(f"Балл токсичности {verdict.score:.3f}. Порог блокировки 0.8.")
    if lab == 7:
        st.subheader("Смягчение через LLM")
        st.caption("Кнопка отправляет этот учебный текст в API. Ответ проверяется локально.")
        st.text(DETOX)
        if st.button("Смягчить учебный текст", disabled=not has_key):
            try:
                with st.spinner("Переформулирую и проверяю…"):
                    text, verdict = soften(new_client(), DETOX)
                st.text(text)
                st.caption(f"Балл после смягчения {verdict.score:.3f}.")
            except (RuntimeError, ValueError) as error:
                st.error(str(error))
            except Exception:
                st.error("Смягчение не удалось. Попробуйте ещё раз.")
