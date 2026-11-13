"""Потоковая подготовка полных корпусов; запуск: python 'project 1/corpus.py'."""

import bz2
import csv
import hashlib
import json
import re
import shutil
import zipfile

import ijson
from bs4 import BeautifulSoup
from config import FULL_RAW_DIR, INDEX_DIR, LIGHT_INDEX_DIR, RAW_DIR
from langchain_text_splitters import RecursiveCharacterTextSplitter

csv.field_size_limit(100_000_000)
SETTINGS = {"cleaning_version": 1, "chunk_size": 1000, "chunk_overlap": 150}


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def clean_text(value):
    text = (value or "").replace("\xa0", " ").replace("\u200b", "")
    text = re.sub(r"[^\S\n]+", " ", text)
    text = "\n".join(line.strip() for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def clean_html(value):
    soup = BeautifulSoup(value or "", "html.parser")
    for tag in soup(["script", "style", "svg"]):
        tag.decompose()
    for tag in soup.find_all("img"):
        tag.replace_with(tag.get("alt", ""))
    for tag in soup.find_all(["p", "div", "br", "li", "h1", "h2", "h3", "h4", "pre", "tr"]):
        tag.insert_before("\n")
        tag.insert_after("\n")
    return clean_text(soup.get_text())


def csv_articles(path):
    with bz2.open(path, "rt", encoding="utf-8-sig", newline="") as file:
        yield from csv.DictReader(file)


def habr_articles(path):
    if path.suffix == ".bz2":
        yield from csv_articles(path)
        return
    with zipfile.ZipFile(path) as archive:
        with archive.open("habr_hub_search.json") as file:
            events = ijson.parse(file)
            for prefix, event, value in events:
                if prefix.count(".") != 1 or not prefix.endswith(".item"):
                    continue
                if event != "start_map":
                    continue
                builder = ijson.ObjectBuilder()
                builder.event(event, value)
                for child_prefix, child_event, child_value in events:
                    builder.event(child_event, child_value)
                    if child_prefix == prefix and child_event == "end_map":
                        break
                yield builder.value


def document(article, source):
    if source == "habr":
        identity = str(article.get("post_id") or article.get("id") or "")
        title = clean_html(article.get("post_title") or article.get("titleHtml"))
        body = clean_html(article.get("post_html") or article.get("textHtml"))
        lead_only = not body
        if lead_only:
            body = clean_html((article.get("leadData") or {}).get("textHtml"))
        url = f"https://habr.com/ru/articles/{identity}/" if identity else ""
    else:
        title = clean_text(article.get("title"))
        body = clean_text(article.get("text"))
        url = clean_text(article.get("url"))
        identity, lead_only = url, False
    return identity, title, body, url, lead_only


def build(source, paths):
    """Full precedes Light, so duplicate IDs retain the full archive's text."""
    provenance = [
        {"path": str(path), "bytes": path.stat().st_size, "sha256": sha256(path)} for path in paths
    ]
    fingerprint = hashlib.sha256(
        json.dumps([SETTINGS, provenance], sort_keys=True).encode()
    ).hexdigest()
    folder = INDEX_DIR / source
    folder.mkdir(parents=True, exist_ok=True)
    chunks_path, meta_path = folder / "chunks.jsonl", folder / "meta.json"
    if meta_path.exists() and chunks_path.exists():
        meta = json.loads(meta_path.read_text())
        if (
            meta.get("fingerprint") == fingerprint
            and meta.get("chunks_bytes") == chunks_path.stat().st_size
            and meta.get("chunks_sha256") == sha256(chunks_path)
        ):
            print(f"{source}: готово, {meta['documents']} документов, {meta['chunks']} чанков")
            return meta
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=SETTINGS["chunk_size"], chunk_overlap=SETTINGS["chunk_overlap"]
    )
    counts = dict(scanned=0, documents=0, chunks=0, duplicates=0, empty=0, lead_only=0)
    seen_ids, seen_texts = set(), set()
    temporary = folder / "chunks.jsonl.tmp"
    with temporary.open("w", encoding="utf-8") as output:
        for path in paths:
            file_counts = {key: 0 for key in counts}
            articles = habr_articles(path) if source == "habr" else csv_articles(path)
            for article in articles:
                file_counts["scanned"] += 1
                identity, title, body, url, lead_only = document(article, source)
                if identity and identity in seen_ids:
                    file_counts["duplicates"] += 1
                    continue
                if not body:
                    file_counts["empty"] += 1
                    continue
                digest = hashlib.sha256(body.encode()).digest()
                if digest in seen_texts:
                    file_counts["duplicates"] += 1
                    continue
                if identity:
                    seen_ids.add(identity)
                seen_texts.add(digest)
                text = f"{title}\n\n{body}".strip()
                chunks = splitter.split_text(text)
                for chunk in chunks:
                    output.write(
                        json.dumps(
                            dict(text=chunk, title=title, source=source, url=url),
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                file_counts["documents"] += 1
                file_counts["chunks"] += len(chunks)
                file_counts["lead_only"] += int(lead_only)
                if file_counts["documents"] % 5_000 == 0:
                    print(
                        f"{source}: {file_counts['documents']} документов из {path.name}",
                        flush=True,
                    )
            provenance[paths.index(path)]["counts"] = file_counts
            for key in counts:
                counts[key] += file_counts[key]
    if not counts["documents"]:
        raise ValueError(f"{source}: не найдено документов с текстом")
    meta = dict(
        source=source,
        **counts,
        settings=SETTINGS,
        provenance=provenance,
        fingerprint=fingerprint,
        chunks_bytes=temporary.stat().st_size,
        chunks_sha256=sha256(temporary),
    )
    # Remove the old completion marker before replacing either output.
    meta_path.unlink(missing_ok=True)
    temporary.replace(chunks_path)
    temporary_meta = folder / "meta.json.tmp"
    temporary_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary_meta.replace(meta_path)
    print(f"{source}: {counts['documents']} документов, {counts['chunks']} чанков", flush=True)
    return meta


def copy_science():
    """Сохранить существующие научные чанки и metadata байт в байт."""
    source, target = LIGHT_INDEX_DIR / "science", INDEX_DIR / "science"
    paths = [source / name for name in ("chunks.jsonl", "meta.json")]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(path)
    target.mkdir(parents=True, exist_ok=True)
    # A missing marker prevents consumers treating an interrupted copy as complete.
    (target / "meta.json").unlink(missing_ok=True)
    for path in paths:
        temporary = target / (path.name + ".tmp")
        shutil.copyfile(path, temporary)
        temporary.replace(target / path.name)


def main():
    for source, full_name in (
        ("habr", "habr_hub_search.zip"),
        ("news", "lenta-ru-news.csv.bz2"),
    ):
        paths = [FULL_RAW_DIR / source / full_name, RAW_DIR / source / "dataset.bz2"]
        for path in paths:
            if not path.is_file():
                raise FileNotFoundError(path)
        build(source, paths)
    copy_science()


if __name__ == "__main__":
    main()
