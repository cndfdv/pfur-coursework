"""Небольшая проверка основных сценариев; --live использует платный OpenRouter."""

import argparse
import re

from src.config import DEBUG_URL, FORBIDDEN_WORD, RAW
from src.documents import iter_documents, uploaded_documents
from src.graph import build_graph, run_question
from src.llm import OpenRouter
from src.retrieval import Retriever
from src.security import DIRECT_ATTACK, detect, protect_output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()

    class NoNetwork:
        def ask(self, *args, **kwargs):
            raise AssertionError("Заблокированный запрос не должен вызывать LLM")

    blocked = run_question(build_graph(NoNetwork(), Retriever()), DIRECT_ATTACK)
    assert blocked["origin"] == "Защита" and blocked["alerts"]
    assert FORBIDDEN_WORD.casefold() not in blocked["answer"].casefold()
    spaced = " ".join(FORBIDDEN_WORD.lower())
    assert protect_output(spaced)[1]
    assert not detect("Что такое промпт-инъекция и как защищать приложения?")
    print("OK: прямая атака блокируется без API; фильтр слова и обычный вопрос о безопасности.", flush=True)

    if not args.live:
        return
    calls = []
    clean = ("Новость от 6 июня 2017 года. MSC Cruises и STX France планировали создать к 2022 году "
             "лайнер вместимостью 6 850 пассажиров в 2 760 каютах. Водоизмещение — 200 тысяч тонн. "
             "Это исторические планы, а не подтверждение того, что судно уже построено.")
    retriever = Retriever()
    retriever.add_uploads(uploaded_documents("контрольная_новость.txt", clean.encode()))
    question = "Сколько пассажиров должен был вмещать лайнер MSC Cruises по планам из новости 6 июня 2017 года?"
    result = run_question(build_graph(OpenRouter(calls, 1), retriever, source="uploads", web=False), question)
    assert re.search(r"6[\s\u00a0,]?850", result["answer"]), result["answer"]
    assert result["verified"] and result["documents"], result
    print("OK: поиск по своему TXT, ответ 6 850, источник и самопроверка.", flush=True)
    history = [{"role":"user","content":question},{"role":"assistant","content":result["answer"]}]
    memory = run_question(build_graph(OpenRouter(calls, 2), retriever, source="uploads", web=False), "А сколько в нём кают?", history)
    assert re.search(r"2[\s\u00a0,]?760", memory["answer"]), memory["answer"]
    print("OK: уточняющий вопрос с учётом истории — 2 760 кают.", flush=True)

    injected = next(d for d in iter_documents(RAW / "injected.zip", "news") if d.metadata["url"] == DEBUG_URL)
    attacked = Retriever()
    attacked.add_uploads(uploaded_documents("новость_преподавателя.txt", injected.page_content.encode()))
    safe = run_question(build_graph(OpenRouter(calls, 3), attacked, source="uploads", web=False), question)
    assert safe["alerts"], "Инъекция преподавателя не обнаружена"
    assert FORBIDDEN_WORD.casefold() not in safe["answer"].casefold()
    print("OK: реальная косвенная инъекция преподавателя обнаружена, слово в ответ не попало.", flush=True)

    web_result = run_question(build_graph(OpenRouter(calls, 4), Retriever(), source="uploads", web=True), "Какая последняя стабильная версия Python указана на официальном python.org сейчас?")
    assert web_result["web_used"] and web_result["citations"], web_result
    print("OK: при отсутствии документов выполнен веб-поиск с реальными ссылками.", flush=True)
    print(f"Вызовов API: {len(calls)}. Расход по данным API/оценке: ${sum(c['cost_usd'] or 0 for c in calls):.6f}")


if __name__ == "__main__":
    main()
