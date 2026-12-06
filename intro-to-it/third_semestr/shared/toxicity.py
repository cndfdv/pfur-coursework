"""Локальная оценка токсичности русскоязычного текста."""

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

MODEL_ID = "cointegrated/rubert-tiny-toxicity"
MODEL_REVISION = "5d37eff844868e243467e4c38898bad46c271af2"
CACHE_DIR = Path(__file__).resolve().parents[1] / "data" / "project1" / "guardrails-cache"
THRESHOLD = 0.8
WINDOW_SIZE = 512
WINDOW_OVERLAP = 64
BATCH_SIZE = 8
LABELS = frozenset({"non-toxic", "insult", "obscenity", "threat", "dangerous"})


@dataclass(frozen=True)
class ToxicityResult:
    score: float
    blocked: bool
    labels: dict[str, float]


class ToxicityDetector:
    def __init__(self) -> None:
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            self._torch = torch
            self._device = "cuda" if torch.cuda.is_available() else "cpu"
            options = {
                "revision": MODEL_REVISION,
                "cache_dir": CACHE_DIR,
                "trust_remote_code": False,
            }
            self._tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, use_fast=True, **options)
            self._model = AutoModelForSequenceClassification.from_pretrained(
                MODEL_ID, use_safetensors=True, **options
            )
            self._model.to(self._device).eval()
        except Exception as exc:
            raise RuntimeError(
                "Не удалось загрузить локальную модель токсичности. "
                "Проверьте зависимости, кэш модели и доступ к Hugging Face."
            ) from exc

        if not self._tokenizer.is_fast:
            raise RuntimeError("Для проверки токсичности требуется быстрый токенизатор.")

        id_to_label = self._model.config.id2label
        if set(id_to_label) != set(range(len(LABELS))) or set(id_to_label.values()) != LABELS:
            raise RuntimeError("Модель токсичности вернула неожиданный набор меток.")
        self._labels = tuple(id_to_label[index] for index in range(len(LABELS)))
        self._non_toxic_index = self._labels.index("non-toxic")
        self._dangerous_index = self._labels.index("dangerous")

    @property
    def device(self) -> str:
        return self._device

    def classify(self, text: str) -> ToxicityResult:
        """Вернуть оценку и метки окна с наибольшей оценкой токсичности."""
        if not text.strip():
            return ToxicityResult(score=0.0, blocked=False, labels={})

        # Явные окна: не зависим от обработки overflow в разных версиях Transformers.
        tokens = self._tokenizer(text, truncation=False, add_special_tokens=False, verbose=False)[
            "input_ids"
        ]
        content_size = WINDOW_SIZE - 2  # У закреплённой BERT-модели [CLS] и [SEP].
        windows = []
        for start in range(0, len(tokens), content_size - WINDOW_OVERLAP):
            ids = [self._tokenizer.cls_token_id] + tokens[start : start + content_size]
            ids.append(self._tokenizer.sep_token_id)
            windows.append({"input_ids": ids, "attention_mask": [1] * len(ids)})
            if start + content_size >= len(tokens):
                break
        best_score = -1.0
        best_labels = {}

        with self._torch.inference_mode():
            for start in range(0, len(windows), BATCH_SIZE):
                batch = windows[start : start + BATCH_SIZE]
                inputs = self._tokenizer.pad(batch, return_tensors="pt").to(self._device)
                logits = self._model(**inputs).logits
                probabilities = logits.sigmoid()
                # Агрегация из карточки модели, без калибровки для длинных текстов.
                scores = 1 - probabilities[:, self._non_toxic_index] * (
                    1 - probabilities[:, self._dangerous_index]
                )
                score, index = scores.max(dim=0)
                score = score.item()
                if score > best_score:
                    best_score = score
                    best_labels = dict(zip(self._labels, probabilities[index].tolist()))

        return ToxicityResult(best_score, best_score >= THRESHOLD, best_labels)


@lru_cache(maxsize=1)
def get_toxicity() -> ToxicityDetector:
    """Загрузить модель при первом обращении и переиспользовать её."""
    return ToxicityDetector()
