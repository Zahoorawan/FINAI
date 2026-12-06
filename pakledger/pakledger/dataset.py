"""Labelled dataset export for training and scoring the categoriser.

    python -m pakledger export --out data/synthetic --seeds 1-5 --start 2025-01-01 --end 2025-12-31

One CSV row per ground-truth transaction: the text FinAI would see (merchant
string and note), direction, channel, amount, the true category, the persona
and seed, the canonical merchant (the key for leave-merchants-out splits) and
the SMS the event renders as (empty for cash entries).
"""

import csv
from collections.abc import Iterable
from datetime import date
from pathlib import Path

from pakledger.generator import Generator
from pakledger.personas import PERSONAS
from pakledger.sms import SmsRenderer

COLUMNS = ["id", "persona", "seed", "txn_date", "account", "source", "channel", "direction", "amount", "text",
           "merchant_raw", "note", "note_lang", "merchant", "group", "category", "sms", "anomaly"]


def rows(personas: Iterable[str], seeds: Iterable[int], start: date, end: date) -> list[dict]:
    out: list[dict] = []
    for key in personas:
        persona = PERSONAS[key]
        for seed in seeds:
            renderer = SmsRenderer(persona, seed)
            for i, e in enumerate(Generator(persona, seed).generate(start, end)):
                group = e.merchant or f"payee:{(e.payee or e.description).lower()}"
                out.append({
                    "id": f"{key}-{seed}-{i}",
                    "persona": key,
                    "seed": seed,
                    "txn_date": e.txn_date.isoformat(),
                    "account": e.account,
                    "source": e.source,
                    "channel": e.channel,
                    "direction": e.direction,
                    "amount": str(e.amount),
                    "text": " ".join(t for t in (e.description, e.note) if t),
                    "merchant_raw": e.description,
                    "note": e.note or "",
                    "note_lang": e.note_lang or "",
                    "merchant": e.merchant or "",
                    "group": group,
                    "category": e.category,
                    "sms": renderer.render(e) or "",
                    "anomaly": e.anomaly or "",
                })
    return out


def write_csv(data: list[dict], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, COLUMNS)
        writer.writeheader()
        writer.writerows(data)
    return path


def read_csv(path: Path) -> list[dict]:
    with Path(path).open(encoding="utf-8") as f:
        return list(csv.DictReader(f))
