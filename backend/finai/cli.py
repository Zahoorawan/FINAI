"""Command line tasks: `python -m finai.cli init-db`."""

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


if __name__ == "__main__":
    tasks = {"init-db": init_db}
    if len(sys.argv) != 2 or sys.argv[1] not in tasks:
        sys.exit(f"usage: python -m finai.cli [{'|'.join(tasks)}]")
    tasks[sys.argv[1]]()
