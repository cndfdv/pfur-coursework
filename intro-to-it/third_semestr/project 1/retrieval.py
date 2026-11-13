"""FAISS + BM25: два списка кандидатов объединяются по рангам (RRF)."""

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache

import faiss
import numpy as np
import torch
from config import CACHE_DIR, CANDIDATES, EMBEDDING_MODEL, INDEX_DIR, SOURCES, TOP_K
from langchain_core.embeddings import Embeddings
from sentence_transformers import SentenceTransformer


@dataclass
class RetrievedDocument:
    text: str
    title: str
    source: str
    url: str
    score: float


def words(text):
    return re.findall(r"\w+", text.lower().replace("ё", "е"))


def fingerprint(source):
    """Позволяет заметить замену исходных индексов после подготовки BM25."""
    return {
        name: [path.stat().st_size, path.stat().st_mtime_ns]
        for name in ("chunks.jsonl", "index.faiss")
        for path in [INDEX_DIR / source / name]
    }


class VKEmbeddings(Embeddings):
    def __init__(self):
        self.model = SentenceTransformer(
            EMBEDDING_MODEL, device="cuda" if torch.cuda.is_available() else "cpu"
        )

    def embed_documents(self, texts):
        # Переносы строк сохраняем: точно так же получены готовые FAISS-векторы.
        return self.model.encode(
            texts, prompt_name="search_document", normalize_embeddings=True, batch_size=64
        ).tolist()

    def embed_query(self, text):
        return self.model.encode([text], prompt_name="search_query", normalize_embeddings=True)[
            0
        ].tolist()


@lru_cache(maxsize=1)
def embeddings():
    return VKEmbeddings()


class IndexStore:
    def __init__(self, source):
        self.source = source
        self.database = CACHE_DIR / source / "bm25.sqlite"
        manifest = json.loads((self.database.parent / "meta.json").read_text())
        if manifest["files"] != fingerprint(source):
            raise ValueError("Индексы изменились. Выполните python 'project 1/prepare.py'.")
        self.index = faiss.read_index(str(INDEX_DIR / source / "index.faiss"))
        if self.index.ntotal != manifest["chunks"]:
            raise ValueError("Количество чанков FAISS и BM25 различается.")

    def connect(self):
        return sqlite3.connect(self.database.as_uri() + "?mode=ro", uri=True)

    def search(self, query, k=TOP_K):
        vector = np.asarray([embeddings().embed_query(query)], dtype="float32")
        _, found = self.index.search(vector, CANDIDATES)
        dense = [int(i) + 1 for i in found[0] if i >= 0]
        # OR оставляет частичные совпадения; кавычки исключают операторы FTS из ввода.
        stop = set("и в на с к по для из о об а что как это the a an of in to is".split())
        tokens = list(dict.fromkeys(w for w in words(query) if w not in stop))[:50]
        match = " OR ".join('"' + token + '"' for token in tokens)
        with closing(self.connect()) as db:
            lexical = (
                [
                    row[0]
                    for row in db.execute(
                        "SELECT rowid FROM terms WHERE terms MATCH ? ORDER BY bm25(terms) LIMIT ?",
                        (match, CANDIDATES),
                    )
                ]
                if match
                else []
            )
            scores = {}
            for weight, ranking in ((2, dense), (1, lexical)):
                for rank, row_id in enumerate(ranking, 1):
                    scores[row_id] = scores.get(row_id, 0) + weight / (60 + rank)
            best = sorted(scores, key=scores.get, reverse=True)[:k]
            result = []
            for row_id in best:
                text, title, url = db.execute(
                    "SELECT text,title,url FROM chunks WHERE rowid=?", (row_id,)
                ).fetchone()
                # Для проверки релевантности нужен cosine, а не маленький балл RRF.
                cosine = float(self.index.reconstruct(row_id - 1) @ vector[0])
                result.append(RetrievedDocument(text, title, self.source, url, cosine))
        return result


def load_indexes():
    # Ограничение потоков полезно для короткого поиска, а не пакетного обучения.
    faiss.omp_set_num_threads(4)
    torch.set_num_threads(4)
    indexes = {source: IndexStore(source) for source in SOURCES}
    embeddings().embed_query("прогрев модели")
    return indexes
