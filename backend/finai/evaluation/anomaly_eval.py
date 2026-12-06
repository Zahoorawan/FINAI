"""Anomaly detection scored against the anomalies PakLedger injects."""

from collections import Counter
from datetime import date
from pathlib import Path

from pakledger.generator import Generator
from pakledger.personas import PERSONAS

from finai.anomalies import Item, find_anomalies
from finai.categorisation import Categoriser
from finai.recurring import series_key

START, END = date(2024, 1, 1), date(2025, 12, 31)
SEEDS = (1, 2, 3)
METHODS = {
    "zscore": "Z-score baseline (|z| > 3 within category)",
    "rules": "Rules only",
    "forest": "Isolation Forest only",
    "combined": "Rules + Isolation Forest (the app)",
}


def evaluate(out_dir: Path) -> str:
    categoriser = Categoriser(None)
    counts = {m: Counter() for m in METHODS}
    by_type = {m: Counter() for m in METHODS}
    truth_types: Counter[str] = Counter()
    debits = 0
    for persona in PERSONAS.values():
        for seed in SEEDS:
            events = [e for e in Generator(persona, seed).generate(START, END) if e.direction == "debit"]
            debits += len(events)
            items = [Item(i, e.txn_date, e.txn_time, float(e.amount),
                          series_key(categoriser.merchant_name(e.description), e.description), e.payee or e.description,
                          e.category, e.account) for i, e in enumerate(events)]
            truth = {i for i, e in enumerate(events) if e.anomaly}
            truth_types.update(e.anomaly for e in events if e.anomaly)
            for method in METHODS:
                flagged = {f.ref for f in find_anomalies(items, method)}
                counts[method]["tp"] += len(flagged & truth)
                counts[method]["fp"] += len(flagged - truth)
                counts[method]["fn"] += len(truth - flagged)
                by_type[method].update(events[i].anomaly for i in flagged & truth)

    lines = [
        "# Unusual transactions",
        "",
        f"Data: PakLedger v2, four personas, seeds {SEEDS[0]}-{SEEDS[-1]}, {START} to {END}: {debits} debits, of which "
        f"{sum(truth_types.values())} are injected anomalies ({', '.join(f'{k} {v}' for k, v in sorted(truth_types.items()))}). "
        "Regenerate with `python -m finai.evaluation anomalies`.",
        "",
        "| Method | Precision | Recall | F1 | Flagged | " + " | ".join(f"Recall: {t}" for t in sorted(truth_types)) + " |",
        "| --- | ---: | ---: | ---: | ---: | " + " | ".join("---:" for _ in truth_types) + " |",
    ]
    summary = []
    for method, name in METHODS.items():
        c = counts[method]
        p = c["tp"] / (c["tp"] + c["fp"]) if c["tp"] + c["fp"] else 0.0
        r = c["tp"] / (c["tp"] + c["fn"]) if c["tp"] + c["fn"] else 0.0
        f1 = 2 * p * r / (p + r) if p + r else 0.0
        per_type = " | ".join(f"{by_type[method][t] / truth_types[t]:.0%}" for t in sorted(truth_types))
        lines.append(f"| {name} | {p:.1%} | {r:.1%} | {f1:.1%} | {c['tp'] + c['fp']} | {per_type} |")
        summary.append(f"{method}: P {p:.3f} R {r:.3f} F1 {f1:.3f}")
    lines += [
        "",
        "Features per debit: robust z-score of the amount within its category and within its merchant, how many "
        "times the merchant's usual amount it is, paid between midnight and 6 am, first payment to the merchant "
        "(after the first 60 days of history), and the same account, merchant and amount within a day. Rules, for "
        "payments of Rs 500 or more: a duplicate; a new merchant at night; at least 4 times the usual amount at a "
        "known merchant with z > 2.5 (Rs 1,000 or more); z > 3.5 within the category (Rs 2,000 or more). Bills, rent, "
        "school fees, family and charity skip the two size rules, and transfers between the user's own accounts "
        "are never scored. The forest (200 trees, 0.5% contamination) adds payments it isolates, explained by "
        "their strongest feature.",
        "",
        "The rules were tuned on PakLedger, whose anomalies were written with the same four kinds in mind, so their "
        "scores here are optimistic. On this data the forest finds nothing the rules miss; it stays in the app as "
        "the general detector for kinds of oddity no rule describes.",
        "",
        "Categories here are the true ones; in the app they come from the categoriser, so a wrong category can "
        "move a payment's z-score.",
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "anomalies.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "; ".join(summary)
