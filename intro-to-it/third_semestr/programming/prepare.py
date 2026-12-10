"""Подготовка данных. mixed: полный Хабр/arXiv, облегчённые новости."""

import argparse
import json
import time

import httpx
from src.config import (
    DATASETS,
    INDEXES,
    LIMIT_BYTES,
    RAW,
    STORAGE,
    check_space,
    project_bytes,
    source_variant,
)
from src.documents import iter_documents


def download(source, variant):
    spec = DATASETS[source][variant]
    path = RAW / spec["file"]
    if path.exists():
        print(f"{source}: архив уже скачан ({path.stat().st_size / 1e6:.1f} МБ).", flush=True)
        return path
    check_space(spec.get("bytes", 500_000_000))
    RAW.mkdir(parents=True, exist_ok=True)
    if "id" in spec:
        import gdown
        result = gdown.download(id=spec["id"], output=str(path), quiet=False)
        if not result:
            raise RuntimeError("Google Drive не отдал архив. Скачайте его по ссылке из README в storage/raw.")
    else:
        partial = path.with_suffix(path.suffix + ".part")
        with httpx.stream("GET", spec["url"], follow_redirects=True, timeout=90) as response:
            response.raise_for_status()
            with partial.open("wb") as out:
                for block in response.iter_bytes(4 * 1024 * 1024):
                    check_space(len(block))
                    out.write(block)
        partial.replace(path)
    check_space()
    return path


def inspect(path, source):
    started = time.monotonic()
    count = characters = utf8_bytes = 0
    longest = 0
    samples = []
    for doc in iter_documents(path, source):
        count += 1
        characters += len(doc.page_content)
        utf8_bytes += len(doc.page_content.encode())
        longest = max(longest, len(doc.page_content))
        if len(samples) < 3:
            samples.append({"title": doc.metadata["title"], "url": doc.metadata["url"], "text": doc.page_content[:200]})
        if count % 100000 == 0:
            print(f"{source}: проверено {count:,} документов", flush=True)
    # Консервативная оценка: русский текст примерно 2 символа на токен.
    # Точное заполнение контролируется также перед каждой записью индекса.
    estimated_chunks = int(characters / 2 / 336) + count
    estimated_index = int(utf8_bytes*2.5 + estimated_chunks*550)
    result = {"documents": count, "characters": characters, "text_bytes": utf8_bytes,
              "estimated_index_bytes": estimated_index, "longest_characters": longest,
              "seconds": round(time.monotonic()-started, 1), "samples": samples}
    print(json.dumps({source: result}, ensure_ascii=False, indent=2), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["download", "inspect", "index", "status", "demo"])
    parser.add_argument("--source", choices=["all", *DATASETS], default="all")
    parser.add_argument("--variant", choices=["full", "mixed", "lite"], default="full")
    parser.add_argument("--limit", type=int, help="Только отладочная выборка. Не считается готовым полным корпусом.")
    args = parser.parse_args()
    if args.action == "demo":
        from src.config import ROOT
        from src.retrieval import build_index

        build_index(ROOT / "demo_corpus.json", "habr", "demo")
        return
    if args.action == "status":
        from src.retrieval import catalog
        print(json.dumps({"project_gb": round(project_bytes()/1e9, 3), "limit_gb": LIMIT_BYTES/1e9, "indexes": catalog()}, ensure_ascii=False, indent=2))
        return
    sources = ["habr", "science", "news"] if args.source == "all" else [args.source]
    def read_report(variant):
        path = STORAGE / f"inspection_{variant}.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def remaining_estimate(source):
        from src.retrieval import BACKEND, catalog
        variant = source_variant(source, args.variant)
        name = f"{source}_{variant}"
        existing = INDEXES / f"{name}.sqlite"
        entry = catalog().get(name,{})
        if existing.exists() and entry.get("complete") and entry.get("backend")==BACKEND:
            return 0
        estimate = read_report(variant).get(source,{}).get("estimated_index_bytes",0)
        written = existing.stat().st_size if existing.exists() else 0
        return max(0,estimate-written)

    if args.action == "index" and not args.limit:
        check_space(sum(remaining_estimate(s) for s in sources))
    for source in sources:
        variant = source_variant(source, args.variant)
        path = download(source, variant)
        if args.action == "inspect":
            report_path = STORAGE / f"inspection_{variant}.json"
            report = read_report(variant)
            report[source] = inspect(path, source)
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2))
        elif args.action == "index":
            from src.retrieval import build_index
            build_index(path, source, variant, args.limit)
    if args.action == "inspect":
        projected = project_bytes() + sum(remaining_estimate(s) for s in ("habr","science","news"))
        print(f"Оценка проекта с индексами: {projected/1e9:.2f} ГБ из {LIMIT_BYTES/1e9:.1f} ГБ.")
        if projected > LIMIT_BYTES:
            print("ПОЛНАЯ ИНДЕКСАЦИЯ НЕ НАЧАТА. Нужны обсуждение объёма и решение о Light.")


if __name__ == "__main__":
    main()
