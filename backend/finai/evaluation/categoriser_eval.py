"""Categoriser evaluation on PakLedger with a leave-merchants-out split.

Compares the rule steps (milestone 1), TF-IDF + logistic regression, SetFit and
the full pipeline with the chosen model, and writes the tables and confusion
matrix the FYP report uses to `docs/results/`.
"""

import csv
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from finai.categorisation import Categoriser, model_text
from finai.categorisation.text_models import SetFitTextModel, TfidfModel
from finai.evaluation.split import few_shot, leave_merchants_out
from finai.evaluation.zero_shot import GeminiZeroShot

SEED = 13
FEW_SHOT = 16


@dataclass
class Result:
    name: str
    train_rows: int | None
    predictions: list[str] = field(default_factory=list)
    train_seconds: float | None = None
    ms_per_row: float | None = None
    note: str = ""
    model: object | None = None


def _text(r: dict) -> str:
    return model_text(r["merchant_raw"], r["note"] or None, r["direction"], r["channel"])


class _Cached:
    """Hands precomputed model answers to the Categoriser, so the pipeline row is cheap."""

    def __init__(self, answers: dict[str, tuple[str, float]]) -> None:
        self.answers = answers

    def predict(self, text: str) -> tuple[str, float]:
        return self.answers[text]


def _pipeline(test: list[dict], model=None, use_merchants: bool = True) -> list[str]:
    categoriser = Categoriser(None, model, use_merchants=use_merchants)
    return [
        categoriser.categorise(None, r["merchant_raw"], r["note"] or None, r["direction"], r["channel"]).category_slug
        for r in test
    ]


def _run_model(name: str, train_fn: Callable, train: list[dict], test: list[dict], note: str = "") -> Result:
    start = time.perf_counter()
    model = train_fn([_text(r) for r in train], [r["category"] for r in train])
    trained = time.perf_counter() - start
    texts = [_text(r) for r in test]
    start = time.perf_counter()
    answers = model.predict_many(texts)
    per_row = (time.perf_counter() - start) * 1000 / max(1, len(texts))
    return Result(name, len(train), [a[0] for a in answers], trained, per_row, note, model)


def evaluate(rows: list[dict], with_setfit: bool = True, log=print) -> tuple[list[Result], list[dict], list[dict]]:
    train, test = leave_merchants_out(rows, seed=SEED)
    log(f"Split: {len(train)} train rows, {len(test)} test rows, "
        f"{len({r['group'] for r in test})} held-out merchants and payees")
    results = [
        Result("Keyword + rule", None, _pipeline(test, use_merchants=False), note="no training"),
        Result("Merchant directory + keyword + rule (milestone 1)", None, _pipeline(test), note="no training"),
    ]
    log("Training TF-IDF + LR")
    results.append(_run_model("TF-IDF + LR", lambda x, y: TfidfModel.train(x, y, SEED), train, test))
    shots = few_shot(train, FEW_SHOT, SEED)
    results.append(_run_model(f"TF-IDF + LR, {FEW_SHOT}-shot", lambda x, y: TfidfModel.train(x, y, SEED), shots, test,
                              note="same rows as SetFit"))
    if with_setfit:
        log(f"Training SetFit on {len(shots)} rows (CPU, a few minutes)")
        try:
            results.append(_run_model(f"SetFit MiniLM-L12, {FEW_SHOT}-shot",
                                      lambda x, y: SetFitTextModel.train(x, y, SEED), shots, test,
                                      note="paraphrase-multilingual-MiniLM-L12-v2"))
        except Exception as exc:  # torch blocked or model download failed
            results.append(Result(f"SetFit MiniLM-L12, {FEW_SHOT}-shot", len(shots), note=f"not run: {exc}"))
    zero = GeminiZeroShot()
    results.append(Result(zero.name, 0, note="not run: needs a Gemini API key" if not zero.available else "not run"))

    trained = [r for r in results if r.model is not None and r.predictions]
    best = max(trained, key=lambda r: _macro_f1(test, r.predictions))
    answers = dict(zip([_text(r) for r in test], best.model.predict_many([_text(r) for r in test]), strict=True))
    results.append(Result(f"Full pipeline: directory + {best.name} + keyword + rule", best.train_rows,
                          _pipeline(test, _Cached(answers)), note="what the app runs"))
    return results, train, test


def _macro_f1(test: list[dict], predictions: list[str]) -> float:
    from sklearn.metrics import f1_score

    return f1_score([r["category"] for r in test], predictions, average="macro", zero_division=0)


def _scores(test: list[dict], predictions: list[str]) -> dict:
    from sklearn.metrics import accuracy_score, f1_score

    truth = [r["category"] for r in test]
    roman = [i for i, r in enumerate(test) if r["note_lang"] == "roman_urdu"]
    return {
        "accuracy": accuracy_score(truth, predictions),
        "macro_f1": f1_score(truth, predictions, average="macro", zero_division=0),
        "roman_urdu_accuracy": accuracy_score([truth[i] for i in roman], [predictions[i] for i in roman]) if roman else None,
        "roman_urdu_rows": len(roman),
    }


def write_results(results: list[Result], train: list[dict], test: list[dict], out_dir: Path, data_note: str) -> dict:
    from sklearn.metrics import f1_score

    out_dir.mkdir(parents=True, exist_ok=True)
    labels = sorted({r["category"] for r in test} | {r["category"] for r in train})
    truth = [r["category"] for r in test]
    ran = [r for r in results if r.predictions]
    scores = {r.name: _scores(test, r.predictions) for r in ran}
    per_class = {r.name: f1_score(truth, r.predictions, labels=labels, average=None, zero_division=0) for r in ran}
    support = {label: truth.count(label) for label in labels}

    with (out_dir / "categoriser.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["model", "train_rows", "accuracy", "macro_f1", "roman_urdu_accuracy", "train_seconds", "ms_per_row", "note"])
        for r in results:
            s = scores.get(r.name, {})
            w.writerow([r.name, r.train_rows if r.train_rows is not None else "",
                        _f(s.get("accuracy")), _f(s.get("macro_f1")), _f(s.get("roman_urdu_accuracy")),
                        _f(r.train_seconds, 1), _f(r.ms_per_row, 2), r.note])
    with (out_dir / "categoriser_per_class.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["category", "test_rows", *[r.name for r in ran]])
        for i, label in enumerate(labels):
            w.writerow([label, support[label], *[_f(per_class[r.name][i]) for r in ran]])

    best_model = max((r for r in ran if r.model is not None), key=lambda r: scores[r.name]["macro_f1"])
    pipeline = ran[-1]
    _confusion_png(truth, pipeline.predictions, labels, out_dir / "categoriser_confusion.png", pipeline.name)

    roman_n = next(iter(scores.values()))["roman_urdu_rows"]
    lines = [
        "# Categoriser results",
        "",
        data_note,
        "",
        f"Split: leave-merchants-out with seed {SEED}. About a quarter of the merchants and payees of every category "
        f"are held out, so no test merchant appears in training. {len(train)} training rows, {len(test)} test rows, "
        f"{len({r['group'] for r in test})} held-out merchants and payees. Roman Urdu accuracy is on the {roman_n} test "
        "rows whose note is in Roman Urdu.",
        "",
        "| Model | Training rows | Accuracy | Macro-F1 | Roman Urdu accuracy | Train time (s) | ms per row | Note |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for r in results:
        s = scores.get(r.name)
        cells = [_pct(s["accuracy"]), _pct(s["macro_f1"]), _pct(s["roman_urdu_accuracy"])] if s else ["-", "-", "-"]
        lines.append(f"| {r.name} | {r.train_rows if r.train_rows is not None else '-'} | {' | '.join(cells)} | "
                     f"{_f(r.train_seconds, 1) or '-'} | {_f(r.ms_per_row, 2) or '-'} | {r.note} |")
    lines += [
        "",
        f"Best single model by macro-F1: **{best_model.name}**. The app runs it inside the full pipeline "
        "(user correction, merchant directory, model, keyword, rule); the directory row shows what the "
        "milestone 1 categoriser did on the same test set.",
        "",
        "## F1 by category",
        "",
        "| Category | Test rows | " + " | ".join(r.name for r in ran) + " |",
        "| --- | ---: | " + " | ".join("---:" for _ in ran) + " |",
    ]
    for i, label in enumerate(labels):
        lines.append(f"| {label} | {support[label]} | " + " | ".join(_pct(per_class[r.name][i]) for r in ran) + " |")
    lines += [
        "",
        "## Confusion matrix",
        "",
        f"![Confusion matrix of the full pipeline](categoriser_confusion.png)",
        "",
        "Rows are the true category, columns the predicted one, for the full pipeline on the test set.",
        "",
        "## Caveats",
        "",
        "- PakLedger text is synthetic. Merchant spellings and notes follow patterns written for the generator, so "
        "scores here are an upper bound on what real statements give; the gold set of real SMS and statements is "
        "the real test.",
        "- The split holds out merchants, not note wording. PakLedger draws notes from a fixed pool of Roman Urdu "
        "and English phrases, so test notes repeat phrases seen in training and the Roman Urdu accuracy of trained "
        "models is optimistic. Brand names of held-out merchants (for example a clothing label never seen before) "
        "carry no meaning on their own, which is why clothing and household score lowest.",
        "- The zero-shot LLM row waits for a Gemini API key from the account owner.",
        "- Regenerate everything with `python -m finai.evaluation categoriser` (add `--no-setfit` to skip SetFit).",
    ]
    (out_dir / "categoriser.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"scores": scores, "best": best_model.name}


def _f(value, digits: int = 4) -> str:
    return "" if value is None else f"{value:.{digits}f}"


def _pct(value) -> str:
    return "-" if value is None else f"{100 * value:.1f}%"


def _confusion_png(truth: list[str], predicted: list[str], labels: list[str], path: Path, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from sklearn.metrics import confusion_matrix

    matrix = confusion_matrix(truth, predicted, labels=labels)
    share = matrix / matrix.sum(axis=1, keepdims=True).clip(min=1)
    fig, ax = plt.subplots(figsize=(11, 9.5), dpi=150)
    ax.imshow(share, cmap="Greens", vmin=0, vmax=1)
    ax.set_xticks(range(len(labels)), labels, rotation=55, ha="right", fontsize=8, color="#3d3a35")
    ax.set_yticks(range(len(labels)), labels, fontsize=8, color="#3d3a35")
    ax.set_xlabel("Predicted category", color="#3d3a35")
    ax.set_ylabel("True category", color="#3d3a35")
    ax.set_title(f"{title}\nshare of each true category, counts in cells", fontsize=10, color="#1f1d1a", loc="left")
    for i in range(len(labels)):
        for j in range(len(labels)):
            if matrix[i, j]:
                ax.text(j, i, str(matrix[i, j]), ha="center", va="center", fontsize=6.5,
                        color="white" if share[i, j] > 0.55 else "#1f1d1a")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
