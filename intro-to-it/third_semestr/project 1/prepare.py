"""Один раз построить BM25 по уже очищенным и разбитым на чанки документам."""

import json
import sqlite3
from time import perf_counter

import faiss
import numpy as np
from config import CACHE_DIR, EMBEDDING_MODEL, INDEX_DIR, SOURCES
from retrieval import embeddings, fingerprint, words


def prepare(source):
    started = perf_counter()
    folder = CACHE_DIR / source
    folder.mkdir(parents=True, exist_ok=True)
    meta_path = folder / "meta.json"
    database = folder / "bm25.sqlite"
    files = fingerprint(source)
    if (
        database.exists()
        and meta_path.exists()
        and json.loads(meta_path.read_text())["files"] == files
    ):
        print(f"{source}: BM25 уже готов", flush=True)
        return
    temporary = folder / "bm25.tmp.sqlite"
    temporary.unlink(missing_ok=True)
    index = faiss.read_index(str(INDEX_DIR / source / "index.faiss"))
    with sqlite3.connect(temporary) as db:
        db.execute("CREATE TABLE chunks(text TEXT, title TEXT, url TEXT)")
        db.execute("CREATE VIRTUAL TABLE terms USING fts5(tokens, content='')")
        with (INDEX_DIR / source / "chunks.jsonl").open() as file:
            count = 0
            for count, line in enumerate(file, 1):
                chunk = json.loads(line)
                db.execute(
                    "INSERT INTO chunks VALUES (?,?,?)",
                    (
                        chunk["text"],
                        chunk["title"],
                        chunk.get("url", ""),
                    ),
                )
                db.execute(
                    "INSERT INTO terms(rowid,tokens) VALUES (?,?)",
                    (
                        count,
                        " ".join(words(chunk["text"])),
                    ),
                )
        if count != index.ntotal:
            raise ValueError(f"{source}: FAISS и chunks.jsonl разной длины")
        # Проверяем формат/промпт эмбеддингов на начале, середине и конце файла.
        probes = sorted({0, count // 2, count - 1})
        texts = [
            db.execute("SELECT text FROM chunks WHERE rowid=?", (i + 1,)).fetchone()[0]
            for i in probes
        ]
        actual = np.asarray(embeddings().embed_documents(texts), dtype="float32")
        expected = np.stack([index.reconstruct(i) for i in probes])
        if not np.allclose(actual, expected, rtol=1e-3, atol=1e-5):
            raise ValueError(f"{source}: эмбеддер не соответствует готовому FAISS")
        db.execute("INSERT INTO terms(terms) VALUES ('optimize')")
    db.close()
    temporary.replace(database)
    meta_path.write_text(
        json.dumps(
            {
                "files": files,
                "chunks": count,
                "embedding_model": EMBEDDING_MODEL,
                "probe_max_difference": float(np.max(np.abs(actual - expected))),
                "prepare_seconds": round(perf_counter() - started, 2),
            },
            indent=2,
        )
    )
    print(f"{source}: {count} чанков, {perf_counter() - started:.2f} с", flush=True)


if __name__ == "__main__":
    for source in SOURCES:
        prepare(source)
