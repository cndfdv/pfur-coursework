"""Потоковое чтение корпусов: архивы не распаковываются на диск."""

import bz2
import csv
import gzip
import hashlib
import io
import json
import re
import tarfile
import zipfile
from pathlib import Path

import ijson
from bs4 import BeautifulSoup
from langchain_core.documents import Document

csv.field_size_limit(100_000_000)
TEXT_KEYS = ("text", "textHtml", "post_html", "content", "body", "article", "full_text", "fulltext", "html", "abstract", "Текст", "текст")
TITLE_KEYS = ("title", "titleHtml", "post_title", "name", "heading", "Название", "Заголовок")
URL_KEYS = ("url", "link", "source_url", "id", "URL")


def plain_text(text: str) -> str:
    if re.search(r"</?(?:p|div|br|html|body|article|span)\b", text, re.I):
        text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    return re.sub(r"[ \t]+", " ", text.replace("\x00", "")).strip()


def as_document(row: dict, source: str, origin: str, number: int) -> Document | None:
    """Приводим разные форматы преподавателя к одному Document LangChain."""
    if "meta" in row:
        meta = row["meta"]
        row = {"text": meta.get("81", ""), "title": meta.get("202", ""), "url": meta.get("url", meta.get("217", "")), **row}
    body = next((row[k] for k in TEXT_KEYS if row.get(k)), "")
    if isinstance(body, list):
        body = "\n".join(str(x.get("text", x)) if isinstance(x, dict) else str(x) for x in body)
    if isinstance(body, dict):
        body = json.dumps(body, ensure_ascii=False)
    body = plain_text(str(body))
    if not body:
        return None
    title = plain_text(str(next((row[k] for k in TITLE_KEYS if row.get(k)), f"{origin} · {number}")))
    url = str(next((row[k] for k in URL_KEYS if row.get(k)), ""))
    if not url.startswith(("https://", "http://")):
        post_id = row.get("post_id") or row.get("id")
        url = f"https://habr.com/ru/articles/{post_id}/" if source == "habr" and post_id else ""
    uid = hashlib.sha1((url or f"{origin}:{number}").encode()).hexdigest()
    return Document(page_content=body, metadata={"id": uid, "title": title, "url": url, "source": source, "origin": origin})


def read_stream(stream, name: str, source: str):
    """Считывает записи из одного файла внутри или вне архива."""
    lower = name.lower()
    if lower.endswith(".bz2"):
        with bz2.BZ2File(stream) as f:
            yield from read_stream(f, name[:-4], source)
        return
    if lower.endswith(".gz") and not lower.endswith(".tar.gz"):
        with gzip.GzipFile(fileobj=stream) as f:
            yield from read_stream(f, name[:-3], source)
        return
    if lower.endswith(".csv"):
        wrapper = io.TextIOWrapper(stream, encoding="utf-8-sig", errors="replace", newline="")
        # В учебных CSV встречаются как запятая, так и точка с запятой.
        first = wrapper.readline()
        delimiter = ";" if first.count(";") > first.count(",") else ","
        import itertools
        rows = csv.DictReader(itertools.chain([first], wrapper), delimiter=delimiter)
        for n, row in enumerate(rows, 1):
            doc = as_document(row, source, name, n)
            if doc:
                yield doc
        return
    if lower.endswith((".jsonl", ".ndjson")):
        for n, line in enumerate(stream, 1):
            if line.strip():
                doc = as_document(json.loads(line), source, name, n)
                if doc:
                    yield doc
        return
    if lower.endswith(".json"):
        # JSON-объекты отдельных статей обычно невелики. Массивы читаем потоком.
        buffered = io.BufferedReader(stream) if not hasattr(stream, "peek") else stream
        first = buffered.peek(256).lstrip()[:1]
        if "habr_hub_search" in lower:
            builder = None
            depth = 0
            number = 0
            seen = set()
            for prefix, event, value in ijson.parse(buffered):
                if builder is None and prefix.endswith(".item") and prefix.count(".") == 1 and event == "start_map":
                    builder = ijson.ObjectBuilder()
                    depth = 0
                if builder is not None:
                    builder.event(event, value)
                    if event in ("start_map", "start_array"):
                        depth += 1
                    elif event in ("end_map", "end_array"):
                        depth -= 1
                    if depth == 0:
                        number += 1
                        doc = as_document(builder.value, source, name, number)
                        builder = None
                        if doc and doc.metadata["id"] not in seen:
                            seen.add(doc.metadata["id"])
                            yield doc
        elif first == b"[":
            for n, row in enumerate(ijson.items(buffered, "item"), 1):
                doc = as_document(row, source, name, n)
                if doc:
                    yield doc
        else:
            row = json.load(buffered)
            if isinstance(row, dict):
                doc = as_document(row, source, name, 1)
                if doc:
                    yield doc
        return
    if lower.endswith(".pdf"):
        from pypdf import PdfReader
        text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(stream.read())).pages)
    elif lower.endswith(".docx"):
        from docx import Document as WordDocument
        doc = WordDocument(io.BytesIO(stream.read()))
        text = "\n".join([p.text for p in doc.paragraphs] + [" | ".join(c.text for c in r.cells) for t in doc.tables for r in t.rows])
    elif lower.endswith((".txt", ".md", ".html", ".htm")):
        text = stream.read().decode("utf-8-sig", errors="replace")
    else:
        return
    doc = as_document({"text": text, "title": Path(name).stem}, source, name, 1)
    if doc:
        yield doc


def iter_documents(path: Path, source: str):
    if path.suffix == ".zip":
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if not info.is_dir() and not info.filename.startswith("__MACOSX/"):
                    with archive.open(info) as stream:
                        yield from read_stream(stream, info.filename, source)
    elif path.name.endswith((".tar.gz", ".tgz", ".tar")):
        metadata = {}
        if source == "science":
            # В архиве arXiv полные тексты и метаданные лежат отдельными файлами.
            with tarfile.open(path, "r|*") as archive:
                for info in archive:
                    if info.isfile() and info.name.endswith(".json"):
                        metadata[Path(info.name).stem] = json.load(archive.extractfile(info))
        with tarfile.open(path, "r|*") as archive:
            for info in archive:
                if info.isfile():
                    with archive.extractfile(info) as stream:
                        if source == "science" and metadata:
                            if info.name.endswith(".txt"):
                                row = {**metadata.get(Path(info.name).stem, {}), "text": stream.read().decode("utf-8", errors="replace")}
                                doc = as_document(row, source, info.name, 1)
                                if doc:
                                    yield doc
                        else:
                            yield from read_stream(stream, info.name, source)
    else:
        with path.open("rb") as stream:
            yield from read_stream(stream, path.name, source)


def uploaded_documents(name: str, data: bytes) -> list[Document]:
    docs = list(read_stream(io.BytesIO(data), name, "uploads"))
    if not docs:
        raise ValueError(f"В файле {name} не найден текст. Для PDF требуется текстовый слой.")
    # Различаем одноимённые пользовательские файлы по содержимому.
    digest = hashlib.sha1(data).hexdigest()
    for n, doc in enumerate(docs):
        doc.metadata["id"] = f"upload-{digest}-{n}"
    return docs


def chunks(doc: Document, tokenizer, size: int = 384, overlap: int = 48):
    tokens = tokenizer.encode(doc.page_content, add_special_tokens=False, verbose=False)
    for index, start in enumerate(range(0, len(tokens), size - overlap)):
        content = tokenizer.decode(tokens[start:start + size], skip_special_tokens=True).strip()
        if content:
            yield {**doc.metadata, "id": f"{doc.metadata['id']}:{index}", "text": content, "chunk": index}
        if start + size >= len(tokens):
            break
