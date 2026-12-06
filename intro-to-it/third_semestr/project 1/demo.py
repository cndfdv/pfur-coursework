"""Маленький синтетический корпус: демонстрация фильтров без загрузки датасетов."""

import json
import re
from pathlib import Path

from config import SOURCES, TOP_K
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from retrieval import RetrievedDocument


class DemoStore:
    is_demo = True
    vector_ready = True  # Здесь нет фонового расчёта E5.

    def __init__(self, rows):
        documents = [
            Document(page_content=row["text"], metadata={"title": row["title"]}) for row in rows
        ]
        chunks = RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=150).split_documents(
            documents
        )
        self.document_count, self.chunk_count = len(documents), len(chunks)
        self.retriever = BM25Retriever.from_documents(
            chunks, preprocess_func=lambda text: re.findall(r"\w+", text.lower())
        )

    def search(self, query, k=TOP_K):
        # get_top_n не меняет общий retriever.k между сессиями Streamlit.
        docs = self.retriever.vectorizer.get_top_n(
            self.retriever.preprocess_func(query), self.retriever.docs, n=k
        )
        return [
            RetrievedDocument(doc.page_content, doc.metadata["title"], "demo", "", None)
            for doc in docs
        ]


def load_demo_indexes():
    rows = json.loads((Path(__file__).parent / "demo_corpus.json").read_text())
    # В демо один маленький корпус; маршруты прежнего графа используют общий поиск.
    store = DemoStore(rows)
    return {source: store for source in SOURCES}
