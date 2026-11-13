"""Полная индексация готовых чанков: один GPU-процесс и два bulk-потока."""

import hashlib
import json
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from itertools import islice
from time import perf_counter

import numpy as np
import torch
from config import (
    CACHE_DIR,
    DOCUMENT_PREFIX,
    EMBEDDING_DIM,
    EMBEDDING_MAX_TOKENS,
    EMBEDDING_MODEL,
    EMBEDDING_REVISION,
    INDEX_DIR,
    QUERY_PREFIX,
    SEARCH_PREFIX,
    SOURCES,
)
from opensearchpy.helpers import bulk, streaming_bulk
from retrieval import embeddings, search_client

SETTINGS = {
    "index": {
        "knn": True,
        "number_of_shards": 1,
        "number_of_replicas": 0,
        "refresh_interval": "-1",
    }
}
PROPERTIES = {
    "text": {
        "type": "text",
        "analyzer": "russian",
        "fields": {
            "en": {"type": "text", "analyzer": "english"},
        },
    },
    "title": {"type": "keyword", "index": False},
    "url": {"type": "keyword", "index": False},
    "source": {"type": "keyword"},
    "embedding": {
        "type": "knn_vector",
        "dimension": EMBEDDING_DIM,
        "method": {
            "name": "hnsw",
            "engine": "lucene",
            "space_type": "cosinesimil",
            "parameters": {"ef_construction": 128, "m": 16},
        },
    },
}


def identity(source):
    path = INDEX_DIR / source / "chunks.jsonl"
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    corpus = json.loads((path.parent / "meta.json").read_text())
    count = corpus["chunks"]
    meta = dict(
        owner=SEARCH_PREFIX,
        source=source,
        model=EMBEDDING_MODEL,
        revision=EMBEDDING_REVISION,
        sha256=digest.hexdigest(),
        count=count,
        documents=corpus["documents"],
        dimensions=EMBEDDING_DIM,
        document_prefix=DOCUMENT_PREFIX,
        query_prefix=QUERY_PREFIX,
        max_tokens=EMBEDDING_MAX_TOKENS,
        normalized=True,
        precision="fp16" if torch.cuda.is_available() else "fp32",
    )
    signature = hashlib.sha256(
        json.dumps([meta, SETTINGS, PROPERTIES], sort_keys=True).encode()
    ).hexdigest()
    return path, meta | {"signature": signature}, f"{SEARCH_PREFIX}-{source}-{signature[:24]}"


def verify_count(index, source, expected):
    client = search_client()
    counts = [
        client.count(index=index),
        client.count(index=index, body={"query": {"term": {"source": source}}}),
    ]
    if any(result.get("_shards", {}).get("failed", 0) for result in counts):
        raise RuntimeError(f"{source}: неполная проверка количества чанков")
    actual, matched = (result["count"] for result in counts)
    if actual != expected or matched != expected:
        raise ValueError(f"{source}: ожидалось {expected}, всего {actual}, источник {matched}")


def upload(index, offset, chunks, vectors):
    actions = (
        {
            "_index": index,
            "_id": str(offset + i),
            "_source": {
                "text": chunk["text"],
                "title": chunk["title"],
                "url": chunk.get("url", ""),
                "source": chunk["source"],
                "embedding": vector.tolist(),
            },
        }
        for i, (chunk, vector) in enumerate(zip(chunks, vectors))
    )
    count, _ = bulk(
        search_client(),
        actions,
        chunk_size=256,
        max_chunk_bytes=8 * 1024 * 1024,
        max_retries=3,
        raise_on_error=True,
        raise_on_exception=True,
        request_timeout=120,
    )
    if count != len(chunks):
        raise RuntimeError("Неполная загрузка bulk")


def verify_vectors(index, expected):
    result = search_client().count(index=index, body={"query": {"exists": {"field": "embedding"}}})
    if result.get("_shards", {}).get("failed", 0) or result["count"] != expected:
        raise ValueError(f"{index}: не все векторы готовы")


def prepare(source):
    started = perf_counter()
    path, meta, index = identity(source)
    client = search_client()
    if client.indices.exists(index=index):
        existing = client.indices.get_mapping(index=index)[index]["mappings"]["_meta"]
        if any(existing.get(key) != value for key, value in meta.items()):
            raise ValueError(f"{index}: метаданные чужого индекса")
        if existing.get("ready"):
            verify_count(index, source, meta["count"])
            verify_vectors(index, meta["count"])
            print(f"{source}: готовый индекс, {meta['count']} чанков", flush=True)
            return index, meta | {"skipped": True, "seconds": 0}
    else:
        client.indices.create(
            index=index,
            body={
                "settings": SETTINGS,
                "mappings": {
                    "dynamic": "strict",
                    "_meta": meta | {"ready": False},
                    "properties": PROPERTIES,
                },
            },
        )
    offset, pending = 0, set()
    with ThreadPoolExecutor(max_workers=2) as executor, path.open(encoding="utf-8") as file:
        while lines := list(islice(file, 512)):
            chunks = [json.loads(line) for line in lines]
            if any(chunk["source"] != source for chunk in chunks):
                raise ValueError(f"{source}: чужой источник в chunks.jsonl")
            vectors = np.asarray(
                embeddings().embed_documents([chunk["text"] for chunk in chunks]), dtype="float32"
            )
            if (
                vectors.shape != (len(chunks), EMBEDDING_DIM)
                or not np.isfinite(vectors).all()
                or not np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-5)
            ):
                raise ValueError(f"{source}: неверные эмбеддинги")
            if len(pending) >= 2:
                done, pending = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    future.result()
            pending.add(executor.submit(upload, index, offset, chunks, vectors))
            offset += len(chunks)
            print(f"{source}: {offset}/{meta['count']} закодировано", flush=True)
        for future in pending:
            future.result()
    if offset != meta["count"]:
        raise ValueError(f"{source}: количество строк не совпадает с meta.json")
    client.indices.refresh(index=index)
    verify_count(index, source, offset)
    verify_vectors(index, offset)
    client.indices.put_settings(index=index, body={"index": {"refresh_interval": "1s"}})
    client.indices.put_mapping(index=index, body={"_meta": meta | {"ready": True}})
    seconds = perf_counter() - started
    return index, meta | {
        "skipped": False,
        "seconds": round(seconds, 2),
        "chunks_per_second": round(offset / seconds, 2),
    }


def publish_texts(source):
    """Опубликовать все тексты, сохранив уже записанные GPU-векторы."""
    path, meta, index = identity(source)
    client = search_client()
    if client.indices.exists(index=index):
        existing = client.indices.get_mapping(index=index)[index]["mappings"]["_meta"]
        if any(existing.get(key) != value for key, value in meta.items()):
            raise ValueError(f"{index}: метаданные чужого индекса")
    else:
        client.indices.create(
            index=index,
            body={
                "settings": SETTINGS,
                "mappings": {
                    "dynamic": "strict",
                    "_meta": meta | {"ready": False},
                    "properties": PROPERTIES,
                },
            },
        )

    def actions():
        with path.open(encoding="utf-8") as file:
            for offset, line in enumerate(file):
                chunk = json.loads(line)
                if chunk["source"] != source:
                    raise ValueError(f"{source}: чужой источник в chunks.jsonl")
                yield {
                    "_op_type": "create",
                    "_index": index,
                    "_id": str(offset),
                    "_source": {
                        key: chunk.get(key, "") for key in ("text", "title", "url", "source")
                    },
                }

    count = 0
    for ok, result in streaming_bulk(
        client,
        actions(),
        chunk_size=256,
        max_chunk_bytes=8 * 1024 * 1024,
        max_retries=3,
        raise_on_error=False,
        raise_on_exception=True,
        request_timeout=120,
    ):
        if not ok and result["create"].get("status") != 409:
            raise RuntimeError(f"{source}: ошибка загрузки текста: {result}")
        count += 1
    if count != meta["count"]:
        raise ValueError(f"{source}: количество строк не совпадает с meta.json")
    client.indices.refresh(index=index)
    verify_count(index, source, count)
    existing = client.indices.get_mapping(index=index)[index]["mappings"]["_meta"]
    client.indices.put_mapping(index=index, body={"_meta": existing | {"text_ready": True}})
    if not existing.get("ready"):
        client.indices.put_settings(index=index, body={"index": {"refresh_interval": "30s"}})
    return index, existing | {"text_ready": True}


def activate(indexes):
    """Переключить только переданные источники после проверки готовности."""
    client, actions = search_client(), []
    for source, index in indexes.items():
        target = client.indices.get_mapping(index=index)[index]["mappings"].get("_meta", {})
        if target.get("owner") != SEARCH_PREFIX or target.get("source") != source:
            raise ValueError(f"{index}: метаданные чужого индекса")
        if not (target.get("ready") or target.get("text_ready")):
            raise ValueError(f"{index}: индекс не готов")
        verify_count(index, source, target["count"])
        alias = f"{SEARCH_PREFIX}-{source}"
        previous = (
            client.indices.get_alias(name=alias) if client.indices.exists_alias(name=alias) else {}
        )
        for old in previous:
            owner = client.indices.get_mapping(index=old)[old]["mappings"].get("_meta", {})
            if owner.get("owner") != SEARCH_PREFIX or owner.get("source") != source:
                raise ValueError(f"{alias}: алиас указывает на чужой индекс")
            actions.append({"remove": {"index": old, "alias": alias}})
        actions.append({"add": {"index": index, "alias": alias}})
    client.indices.update_aliases(body={"actions": actions})


def main():
    torch.set_num_threads(4)
    started = perf_counter()
    results = {source: prepare(source) for source in SOURCES}
    activate({source: index for source, (index, _meta) in results.items()})
    model = embeddings()
    report = {
        "model": EMBEDDING_MODEL,
        "revision": EMBEDDING_REVISION,
        "device": model.device,
        "precision": "float16" if model.device == "cuda" else "float32",
        "seconds": round(perf_counter() - started, 2),
        "sources": {source: meta | {"index": index} for source, (index, meta) in results.items()},
    }
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (CACHE_DIR / "opensearch_indexing.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


if __name__ == "__main__":
    main()
