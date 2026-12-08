"""Command line tasks.

    python -m finai.cli init-db
    python -m finai.cli seed-demo
    python -m finai.cli train-categoriser [--kind tfidf|setfit]
    python -m finai.cli train-personality [--users 400] [--seed 7]
"""

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from finai.db import _session_factory
from finai.seed import seed_reference_data

BACKEND = Path(__file__).resolve().parent.parent


def init_db() -> None:
    command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    with _session_factory()() as session:
        seed_reference_data(session)
        session.commit()
    print("Database ready")


def seed_demo() -> None:
    from finai.demo import DEMO_EMAIL, DEMO_PASSWORD
    from finai.demo import seed_demo as run

    with _session_factory()() as session:
        count = run(session)
        session.commit()
    print(f"Demo account ready: {DEMO_EMAIL} / {DEMO_PASSWORD} with {count} transactions")


def train_categoriser(kind: str = "tfidf") -> None:
    """Train the categoriser's text model on all PakLedger rows and save it under models/categoriser."""
    from finai.categorisation import model_text
    from finai.categorisation.text_models import SetFitTextModel, TfidfModel, save_model
    from finai.evaluation import pakledger_rows
    from finai.evaluation.split import few_shot

    rows, note = pakledger_rows()
    if kind == "setfit":
        rows = few_shot(rows, 16)
    texts = [model_text(r["merchant_raw"], r["note"] or None, r["direction"], r["channel"]) for r in rows]
    labels = [r["category"] for r in rows]
    model = (SetFitTextModel if kind == "setfit" else TfidfModel).train(texts, labels)
    folder = save_model(model, rows=len(rows), data=note)
    print(f"Trained {kind} categoriser on {len(rows)} rows; saved to {folder}")


def train_personality(users: int = 400, seed: int = 7) -> None:
    """Cluster synthetic PakLedger users into money personalities; writes finai/personality/model.json."""
    from finai.personality.train import MODEL_PATH, RESULTS, train

    info = train(users, seed)
    print(f"Trained money personality on {info['users']} users: k={info['k']}, silhouette {info['silhouette']}, "
          f"held-out {info['held_out_silhouette']}, stability ARI {info['stability_ari']}")
    print(f"Saved {MODEL_PATH} and {RESULTS}")


def whatsapp_alerts() -> None:
    """Send opted-in WhatsApp alerts now (the API also does this every hour)."""
    from finai.channels.whatsapp import configured, send_alerts_now

    if not configured():
        sys.exit("WhatsApp is not set up: fill the FINAI_WA_* values in backend/.env")
    print(f"Alerts sent to {send_alerts_now()} user(s)")


if __name__ == "__main__":
    tasks = {"init-db": init_db, "seed-demo": seed_demo, "train-categoriser": train_categoriser,
             "train-personality": train_personality, "whatsapp-alerts": whatsapp_alerts}
    args = sys.argv[1:]
    if not args or args[0] not in tasks:
        sys.exit(f"usage: python -m finai.cli [{'|'.join(tasks)}]")
    if args[0] == "train-categoriser" and args[1:]:
        if args[1:2] != ["--kind"] or len(args) != 3 or args[2] not in ("tfidf", "setfit"):
            sys.exit("usage: python -m finai.cli train-categoriser [--kind tfidf|setfit]")
        train_categoriser(args[2])
    elif args[0] == "train-personality" and args[1:]:
        opts = dict(zip(args[1::2], args[2::2]))
        if len(args[1:]) % 2 or not set(opts) <= {"--users", "--seed"} or not all(v.isdigit() for v in opts.values()):
            sys.exit("usage: python -m finai.cli train-personality [--users 400] [--seed 7]")
        train_personality(int(opts.get("--users", 400)), int(opts.get("--seed", 7)))
    else:
        tasks[args[0]]()
