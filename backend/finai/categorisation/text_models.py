"""Trained text models behind the `TextModel` protocol, and how they are stored.

Two kinds: `tfidf` (character and word n-grams with logistic regression,
scikit-learn) and `setfit` (a small multilingual sentence-transformer tuned
with SetFit, needs torch). Both are optional: when the libraries or the model
files are missing, `default_model()` returns None and the categoriser skips
the model step.

On disk a model is a folder (default `models/categoriser/` at the repo root):
`meta.json` says which kind it is; `model.joblib` or `setfit/` hold the weights.
"""

import json
import logging
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from finai.config import get_settings

log = logging.getLogger(__name__)

SETFIT_BASE = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class TfidfModel:
    """TF-IDF over character 2-5-grams and word 1-2-grams, then logistic regression."""

    kind = "tfidf"

    def __init__(self, pipeline=None) -> None:
        self.pipeline = pipeline

    @classmethod
    def train(cls, texts: Sequence[str], labels: Sequence[str], seed: int = 13) -> "TfidfModel":
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import FeatureUnion, Pipeline

        features = FeatureUnion([
            ("chars", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True, lowercase=True)),
            ("words", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=1, sublinear_tf=True, lowercase=True,
                                      token_pattern=r"(?u)\b\w[\w'&.-]*\b")),
        ])
        classifier = LogisticRegression(C=8.0, max_iter=3000, class_weight="balanced", random_state=seed)
        pipeline = Pipeline([("features", features), ("classifier", classifier)])
        pipeline.fit(list(texts), list(labels))
        return cls(pipeline)

    def predict(self, text: str) -> tuple[str, float]:
        return self.predict_many([text])[0]

    def predict_many(self, texts: Sequence[str]) -> list[tuple[str, float]]:
        probs = self.pipeline.predict_proba(list(texts))
        classes = self.pipeline.classes_
        return [(str(classes[row.argmax()]), float(row.max())) for row in probs]

    def save(self, folder: Path) -> None:
        import joblib

        joblib.dump(self.pipeline, folder / "model.joblib")

    @classmethod
    def load(cls, folder: Path) -> "TfidfModel":
        import joblib

        return cls(joblib.load(folder / "model.joblib"))


class SetFitTextModel:
    """SetFit: contrastive tuning of a sentence-transformer, then a logistic head."""

    kind = "setfit"

    def __init__(self, model, labels: list[str]) -> None:
        self.model = model
        self.labels = labels

    @classmethod
    def train(
        cls,
        texts: Sequence[str],
        labels: Sequence[str],
        seed: int = 13,
        base: str = SETFIT_BASE,
        max_steps: int = 300,
        batch_size: int = 16,
    ) -> "SetFitTextModel":
        from datasets import Dataset
        from setfit import SetFitModel, Trainer, TrainingArguments

        names = sorted(set(labels))
        index = {n: i for i, n in enumerate(names)}
        model = SetFitModel.from_pretrained(base)
        data = Dataset.from_dict({"text": list(texts), "label": [index[l] for l in labels]})
        args = TrainingArguments(batch_size=batch_size, num_epochs=1, max_steps=max_steps, seed=seed,
                                 report_to="none", show_progress_bar=False)
        Trainer(model=model, args=args, train_dataset=data).train()
        return cls(model, names)

    def predict(self, text: str) -> tuple[str, float]:
        return self.predict_many([text])[0]

    def predict_many(self, texts: Sequence[str]) -> list[tuple[str, float]]:
        probs = self.model.predict_proba(list(texts), batch_size=64)
        out = []
        for row in probs:
            values = [float(v) for v in row]
            best = max(range(len(values)), key=values.__getitem__)
            out.append((self.labels[best], values[best]))
        return out

    def save(self, folder: Path) -> None:
        self.model.save_pretrained(str(folder / "setfit"))

    @classmethod
    def load(cls, folder: Path, labels: list[str]) -> "SetFitTextModel":
        from setfit import SetFitModel

        return cls(SetFitModel.from_pretrained(str(folder / "setfit")), labels)


def model_dir() -> Path:
    return Path(get_settings().categoriser_model_dir)


def save_model(model: TfidfModel | SetFitTextModel, folder: Path | None = None, **info) -> Path:
    folder = folder or model_dir()
    folder.mkdir(parents=True, exist_ok=True)
    for old in ("model.joblib",):
        (folder / old).unlink(missing_ok=True)
    model.save(folder)
    meta = {"kind": model.kind, "trained_at": datetime.now(UTC).isoformat(timespec="seconds"), **info}
    if isinstance(model, SetFitTextModel):
        meta["labels"] = model.labels
    (folder / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return folder


def load_model(folder: Path) -> TfidfModel | SetFitTextModel | None:
    meta_path = folder / "meta.json"
    if not meta_path.exists():
        return None
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    try:
        if meta["kind"] == "tfidf":
            return TfidfModel.load(folder)
        if meta["kind"] == "setfit":
            return SetFitTextModel.load(folder, meta["labels"])
    except Exception as exc:  # missing library, blocked DLL, corrupt file: run without the model
        log.warning("Categoriser model in %s not loaded: %s", folder, exc)
    return None


def default_model() -> TfidfModel | SetFitTextModel | None:
    """The trained model the app uses, or None when there is none.

    Reloaded when `meta.json` changes, so a newly trained model is picked up without a restart."""
    meta = model_dir() / "meta.json"
    return _cached_model(str(model_dir()), meta.stat().st_mtime if meta.exists() else 0.0)


@lru_cache(maxsize=2)
def _cached_model(folder: str, _mtime: float) -> TfidfModel | SetFitTextModel | None:
    return load_model(Path(folder))
