"""Полнотекстовый отбор кандидатов и локальное семантическое ранжирование."""

import json
import re
import sqlite3
import time
from functools import lru_cache

import numpy as np

from .config import EMBEDDING_MODEL, INDEXES, MODELS, STORAGE, check_space, source_variant
from .documents import chunks

CATALOG = STORAGE / "catalog.json"
BACKEND = "sqlite-fts5"
STOP_WORDS = set("и в на по о об от для из за как что это или а но где когда какой какая какие сколько чем почему согласно статья статьи вопрос расскажи объясни подробнее the a an of in on to for and or is are what which how about according article paper explain describe".split())


@lru_cache(maxsize=1)
def tokenizer():
    from transformers import AutoTokenizer
    model_cache = MODELS / ("models--" + EMBEDDING_MODEL.replace("/", "--"))
    return AutoTokenizer.from_pretrained(EMBEDDING_MODEL, cache_dir=str(MODELS), local_files_only=model_cache.exists())


@lru_cache(maxsize=1)
def encoder():
    import torch
    from sentence_transformers import SentenceTransformer
    torch.set_num_threads(4)
    model_cache = MODELS / ("models--" + EMBEDDING_MODEL.replace("/", "--"))
    cached = model_cache.exists() and any(model_cache.rglob("*.safetensors"))
    return SentenceTransformer(EMBEDDING_MODEL, device="cuda" if torch.cuda.is_available() else "cpu", cache_folder=str(MODELS),
                               local_files_only=cached, model_kwargs={"use_safetensors": True})


def embed(texts: list[str], query: bool = False) -> np.ndarray:
    prefix = "query: " if query else "passage: "
    return encoder().encode([prefix+t for t in texts], batch_size=16, normalize_embeddings=True, show_progress_bar=False)


def catalog() -> dict:
    return json.loads(CATALOG.read_text()) if CATALOG.exists() else {}


def save_catalog(data: dict):
    STORAGE.mkdir(parents=True, exist_ok=True)
    temporary = CATALOG.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    temporary.replace(CATALOG)


def open_index(name: str, readonly=False):
    path = INDEXES / f"{name}.sqlite"
    if readonly:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    else:
        INDEXES.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(path)
        connection.execute("PRAGMA journal_mode=WAL")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA cache_size=-32768")
    return connection


def build_index(path, source: str, variant="full", limit=None):
    """Индексируем все фрагменты; возобновление — с последней записанной статьи."""
    from .documents import iter_documents
    name = f"{source}_{variant}" + (f"_sample_{limit}" if limit else "")
    previous = catalog().get(name, {})
    if previous.get("complete") and previous.get("backend") == BACKEND:
        print(f"{name}: готов, {previous['documents']:,} документов.", flush=True)
        return
    committed = previous.get("documents", 0) if previous.get("backend") == BACKEND else 0
    connection = open_index(name)
    try:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS chunks (
                id TEXT, title TEXT, text TEXT, url TEXT, origin TEXT,
                position INTEGER, chunk INTEGER
            );
            CREATE INDEX IF NOT EXISTS url_lookup ON chunks(url);
            CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(
                title, text, content='chunks', content_rowid='rowid',
                tokenize='unicode61 remove_diacritics 2'
            );
            CREATE TRIGGER IF NOT EXISTS chunks_insert AFTER INSERT ON chunks BEGIN
                INSERT INTO search(rowid,title,text) VALUES(new.rowid,new.title,new.text);
            END;
            CREATE TRIGGER IF NOT EXISTS chunks_delete AFTER DELETE ON chunks BEGIN
                INSERT INTO search(search,rowid,title,text) VALUES('delete',old.rowid,old.title,old.text);
            END;
        """)
        connection.execute("DELETE FROM chunks WHERE position > ?", (committed,))
        connection.commit()
        total_chunks = connection.execute("SELECT count(*) FROM chunks").fetchone()[0]
        rows = []
        started = time.monotonic()
        number = committed

        def flush(document_number):
            nonlocal rows, total_chunks
            if rows:
                size = sum(len(r["text"].encode())+700 for r in rows)
                check_space(size*3+64_000_000)
                connection.executemany("INSERT INTO chunks(id,title,text,url,origin,position,chunk) VALUES(?,?,?,?,?,?,?)",
                                       [(r["id"],r["title"],r["text"],r["url"],r["origin"],r["position"],r["chunk"]) for r in rows])
                connection.commit()
                total_chunks += len(rows)
                rows = []
            info = catalog()
            info[name] = {"source":source,"variant":variant,"sample":limit,"backend":BACKEND,
                          "documents":document_number,"chunks":total_chunks,"complete":False,
                          "embedding_model":EMBEDDING_MODEL,"chunk_tokens":384,"overlap_tokens":48}
            save_catalog(info)
            print(f"{name}: документов {document_number:,}, фрагментов {total_chunks:,}, время {(time.monotonic()-started)/60:.1f} мин",flush=True)

        for n, document in enumerate(iter_documents(path,"news" if source=="injected" else source),1):
            if n <= committed:
                continue
            if limit and n > limit:
                break
            rows.extend({**r,"position":n} for r in chunks(document,tokenizer()))
            number = n
            if len(rows) >= 1024:
                flush(n)
        flush(number)
        if not total_chunks:
            raise ValueError(f"В {path.name} не найден текст поддерживаемого формата.")
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        info = catalog()
        info[name]["complete"] = True
        info[name]["index_bytes"] = (INDEXES/f"{name}.sqlite").stat().st_size
        save_catalog(info)
        print(f"Готово: {name}, {number:,} документов, {total_chunks:,} фрагментов.",flush=True)
    finally:
        connection.close()


def keyword_query(query: str) -> str:
    """Безопасный MATCH-запрос из слов; префиксы учитывают окончания русских слов."""
    query = re.sub(r"https?://\S+"," ",query)
    words = re.findall(r"[a-zа-яё0-9]+",query.casefold())
    words = [w for w in words if len(w)>=3 and w not in STOP_WORDS]
    terms = []
    for word in words[:24]:
        if re.fullmatch(r"[а-яё]+",word):
            word = word[:-2] if len(word)>=7 else word[:-1] if len(word)>=5 else word
        terms.append('"'+word+'"*')
    return " OR ".join(dict.fromkeys(terms))


class Retriever:
    def __init__(self):
        self.upload_rows = []
        self.upload_vectors = None
        self.last_candidates = 0

    def clear_uploads(self):
        self.upload_rows = []
        self.upload_vectors = None

    def add_uploads(self,documents):
        rows = [r for d in documents for r in chunks(d,tokenizer())]
        known = {r["id"] for r in self.upload_rows}
        rows = [r for r in rows if r["id"] not in known]
        if not rows:
            return 0
        vectors = embed([r["text"] for r in rows])
        self.upload_rows.extend(rows)
        self.upload_vectors = vectors if self.upload_vectors is None else np.vstack([self.upload_vectors,vectors])
        return len(rows)

    def available(self,variant="full",attacked=False):
        info = catalog()
        return [s for s in ("habr","science","news") if self.table_for(s,variant,attacked,info)] + (["uploads"] if self.upload_rows else [])

    @staticmethod
    def table_for(source,variant,attacked,info=None):
        info = info if info is not None else catalog()
        actual = "injected" if attacked and source=="news" else source
        prefix = f"{actual}_{source_variant(actual,variant)}"
        ready = {n:d for n,d in info.items() if d.get("complete") and d.get("backend")==BACKEND}
        if prefix in ready:
            return prefix
        samples = [n for n in ready if n.startswith(prefix+"_sample_")]
        return max(samples,key=lambda n:ready[n]["documents"]) if samples else None

    def search(self,queries,sources,variant="full",attacked=False,k=4,urls=None):
        candidates = {}
        info = catalog()
        for source in sources:
            if source=="uploads":
                continue
            name = self.table_for(source,variant,attacked,info)
            if not name:
                continue
            connection = open_index(name,readonly=True)
            try:
                for query in queries:
                    match = keyword_query(query)
                    if not match:
                        continue
                    rows = connection.execute("""SELECT c.*,bm25(search,3.0,1.0) AS rank
                        FROM search JOIN chunks c ON c.rowid=search.rowid
                        WHERE search MATCH ? ORDER BY rank LIMIT 100""",(match,)).fetchall()
                    # Длинная статья не должна занять весь список кандидатов.
                    per_document = {}
                    kept = 0
                    for row in rows:
                        document_id = row["id"].rsplit(":",1)[0]
                        if per_document.get(document_id,0)>=3:
                            continue
                        per_document[document_id] = per_document.get(document_id,0)+1
                        kept += 1
                        candidate = {**dict(row),"source":source,"priority":1/kept}
                        old = candidates.get(candidate["id"])
                        if old is None or candidate["priority"]>old["priority"]:
                            candidates[candidate["id"]] = candidate
                        if kept>=8:
                            break
                for url in urls or []:
                    rows = connection.execute("SELECT * FROM chunks WHERE url=? LIMIT 32",(url,)).fetchall()
                    for row in rows:
                        candidates[row["id"]] = {**dict(row),"source":source,"priority":2.0}
            finally:
                connection.close()
        selected = sorted(candidates.values(),key=lambda d:d["priority"],reverse=True)[:48]
        self.last_candidates = len(selected)
        query_vectors = embed(queries,query=True)
        results = []
        if selected:
            vectors = embed([d["title"][:200]+"\n"+d["text"] for d in selected])
            scores = query_vectors @ vectors.T
            for n,row in enumerate(selected):
                row["score"] = float(np.clip(scores[:,n].max(),-1,1))
            results.extend(selected)
        if "uploads" in sources and self.upload_vectors is not None:
            scores = query_vectors @ self.upload_vectors.T
            for n in np.argsort(scores.max(axis=0))[-12:][::-1]:
                results.append({**self.upload_rows[n],"score":float(scores[:,n].max())})
            self.last_candidates += len(self.upload_rows)
        return sorted(results,key=lambda d:d["score"],reverse=True)[:12]
