"""Evaluation harness: scores FinAI components against PakLedger ground truth.

    python -m finai.evaluation categoriser [--no-setfit] [--data data/synthetic/pakledger.csv]
    python -m finai.evaluation sms

Results go to `docs/results/` for the FYP report.
"""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
RESULTS = REPO / "docs" / "results"

DATA_SEEDS = [1, 2, 3, 4, 5]
DATA_YEAR = 2025


def pakledger_rows(path: Path | None = None) -> tuple[list[dict], str]:
    """The labelled dataset: from a CSV export if given, else generated in memory (same seeds)."""
    from datetime import date

    from pakledger.dataset import read_csv, rows

    if path:
        return read_csv(path), f"Data: PakLedger export `{path.name}`."
    data = rows(["student", "salaried", "family", "freelancer"], DATA_SEEDS, date(DATA_YEAR, 1, 1), date(DATA_YEAR, 12, 31))
    note = (f"Data: PakLedger v2, four personas (student, salaried, family, freelancer), seeds "
            f"{DATA_SEEDS[0]}-{DATA_SEEDS[-1]}, calendar year {DATA_YEAR}: {len(data)} labelled transactions.")
    return data, note
