"""Загрузка моделей перед первым запуском лабораторных 4 и 5."""

import json
import platform
import re
import tarfile
import tempfile
from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile

from gensim.models import KeyedVectors
from huggingface_hub import snapshot_download

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / ".models"
MODELS.mkdir(exist_ok=True)
data_dir = ROOT / "lab_4" / "data"
data_dir.mkdir(parents=True, exist_ok=True)

if not (MODELS / "mystem").exists():
    system = "macosx" if platform.system() == "Darwin" else "linux-64bit"
    url = f"https://download.cdn.yandex.net/mystem/mystem-3.1-{system}.tar.gz"
    print("Загрузка MyStem 3.1...", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        archive_path = Path(tmp) / "mystem.tar.gz"
        urlretrieve(url, archive_path)
        with tarfile.open(archive_path) as archive:
            member = next(m for m in archive if Path(m.name).name == "mystem")
            (MODELS / "mystem").write_bytes(archive.extractfile(member).read())
    (MODELS / "mystem").chmod(0o755)

prefix_path = data_dir / "news_prefix_1000.bin"
if not prefix_path.exists():
    print("Загрузка архива RusVectores №184 (640 МБ)...", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        archive_path = Path(tmp) / "184.zip"
        urlretrieve("https://vectors.nlpl.eu/repository/20/184.zip", archive_path)
        with ZipFile(archive_path) as archive:
            name = next(n for n in archive.namelist() if n.endswith("model.bin"))
            model_path = archive.extract(name, tmp)
            model = KeyedVectors.load_word2vec_format(model_path, binary=True, limit=1000)
        eligible = [
            key for key in model.index_to_key if re.fullmatch(r"[а-яё]+_(NOUN|VERB|ADJ|PROPN)", key)
        ]
        if len(eligible) < 100:
            raise ValueError("В префиксе недостаточно подходящих ключей.")
        model.save_word2vec_format(str(prefix_path), binary=True)
        metadata = {
            "model": "news_upos_skipgram_300_5_2019",
            "url": "https://vectors.nlpl.eu/repository/20/184.zip",
            "member": name,
            "prefix_keys": len(model),
            "dimensions": model.vector_size,
            "eligible_in_prefix": len(eligible),
            "license": "CC BY; см. каталог RusVectores/NLPL",
        }
        (data_dir / "vector_source.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

print("Загрузка RuBERT-tiny2...", flush=True)
snapshot_download(
    repo_id="cointegrated/rubert-tiny2",
    revision="e8ed3b0c8bbf4fb6984c3de043bf7d2f4e5969ae",
    local_dir=MODELS / "rubert-tiny2",
    token=False,
    allow_patterns=[
        "config.json",
        "model.safetensors",
        "modules.json",
        "1_Pooling/config.json",
        "sentence_bert_config.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "special_tokens_map.json",
        "vocab.txt",
    ],
)
print("Модели готовы.")
