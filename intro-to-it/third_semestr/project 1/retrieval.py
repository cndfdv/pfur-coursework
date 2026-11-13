"""OpenSearch BM25 + E5: RRF для ранжирования, cosine для отображения."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import torch
from config import (
    CANDIDATES,
    DOCUMENT_PREFIX,
    EMBEDDING_BATCH,
    EMBEDDING_DIM,
    EMBEDDING_MAX_TOKENS,
    EMBEDDING_MODEL,
    EMBEDDING_REVISION,
    OPENSEARCH_URL,
    QUERY_PREFIX,
    SEARCH_PREFIX,
    SOURCES,
    TOP_K,
)
from langchain_core.embeddings import Embeddings
from opensearchpy import OpenSearch
from sentence_transformers import SentenceTransformer


@dataclass
class RetrievedDocument:
    text: str
    title: str
    source: str
    url: str
    score: float | None


class E5Embeddings(Embeddings):
    def __init__(self):
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = SentenceTransformer(
            EMBEDDING_MODEL, revision=EMBEDDING_REVISION, device=self.device
        )
        self.model.max_seq_length = EMBEDDING_MAX_TOKENS
        if self.device == "cuda":
            self.model.half()

    def encode(self, texts, prompt):
        vectors = np.asarray(
            self.model.encode(
                texts,
                prompt=prompt,
                normalize_embeddings=True,
                batch_size=EMBEDDING_BATCH,
                show_progress_bar=False,
            ),
            dtype="float32",
        )
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors

    def embed_documents(self, texts):
        return self.encode(texts, DOCUMENT_PREFIX).tolist()

    def embed_query(self, text):
        return self.encode([text], QUERY_PREFIX)[0].tolist()


@lru_cache(maxsize=1)
def embeddings():
    return E5Embeddings()


@lru_cache(maxsize=1)
def search_client():
    return OpenSearch(
        hosts=[OPENSEARCH_URL],
        http_compress=True,
        timeout=120,
        max_retries=3,
        retry_on_timeout=True,
        pool_maxsize=4,
    )


def checked_hits(response):
    if (
        response.get("error")
        or response.get("timed_out")
        or response.get("_shards", {}).get("failed", 0)
    ):
        raise RuntimeError("OpenSearch: неполный результат поиска")
    return response["hits"]["hits"]


class IndexStore:
    def __init__(self, source):
        self.source = source
        self.alias = f"{SEARCH_PREFIX}-{source}"
        client = search_client()
        targets = client.indices.get_alias(name=self.alias)
        if len(targets) != 1:
            raise ValueError(f"{self.alias}: требуется один готовый индекс")
        self.index = next(iter(targets))
        meta = client.indices.get_mapping(index=self.index)[self.index]["mappings"]["_meta"]
        if not (
            meta.get("owner") == SEARCH_PREFIX
            and meta.get("source") == source
            and meta.get("model") == EMBEDDING_MODEL
            and meta.get("revision") == EMBEDDING_REVISION
            and meta.get("dimensions") == EMBEDDING_DIM
            and meta.get("document_prefix") == DOCUMENT_PREFIX
            and meta.get("query_prefix") == QUERY_PREFIX
            and meta.get("max_tokens") == EMBEDDING_MAX_TOKENS
            and meta.get("normalized") is True
            and (meta.get("ready") or meta.get("text_ready"))
            and meta.get("count", 0) > 0
            and client.count(index=self.index)["count"] == meta["count"]
        ):
            raise ValueError(f"{self.alias}: выполните prepare.py для текущей модели")
        self.document_count = meta.get("documents")
        self.chunk_count = meta["count"]
        self.vector_ready = bool(meta.get("ready"))

    def search(self, query, k=TOP_K):
        vector = embeddings().embed_query(query)
        body = []
        for clause in (
            {"knn": {"embedding": {"vector": vector, "k": CANDIDATES}}},
            {"multi_match": {"query": query, "fields": ["text", "text.en"]}},
        ):
            body.extend([{"index": self.index}, {"size": CANDIDATES, "query": clause}])
        response = search_client().msearch(body=body)
        if len(response.get("responses", [])) != 2:
            raise RuntimeError("OpenSearch: неполный msearch")
        scores, documents = {}, {}
        for result in response["responses"]:
            for rank, hit in enumerate(checked_hits(result), 1):
                key = hit["_id"]
                scores[key] = scores.get(key, 0) + 1 / (60 + rank)
                documents[key] = hit["_source"]
        result = []
        for key in sorted(scores, key=scores.get, reverse=True)[:k]:
            doc = documents[key]
            if doc["source"] != self.source:
                raise ValueError("OpenSearch: смешаны источники")
            cosine = (
                float(np.asarray(doc["embedding"], dtype="float32") @ vector)
                if "embedding" in doc
                else None
            )
            result.append(
                RetrievedDocument(doc["text"], doc["title"], doc["source"], doc["url"], cosine)
            )
        return result


def load_indexes():
    torch.set_num_threads(4)
    indexes = {source: IndexStore(source) for source in SOURCES}
    embeddings().embed_query("прогрев модели")
    return indexes
