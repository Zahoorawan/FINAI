"""PakLedger command line.

    python -m pakledger export --out data/synthetic [--seeds 1-5] [--start 2025-01-01] [--end 2025-12-31]
    python -m pakledger calibrate [--seeds 1-3]
"""

import argparse
import sys
from datetime import date
from pathlib import Path

from pakledger.calibration import HIES_GROUPS, TOLERANCE_PP, compare
from pakledger.dataset import rows, write_csv
from pakledger.generator import Generator
from pakledger.personas import PERSONAS


def _seeds(text: str) -> list[int]:
    if "-" in text:
        a, b = text.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(s) for s in text.split(",")]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pakledger")
    sub = parser.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export", help="write the labelled dataset as CSV")
    export.add_argument("--out", type=Path, default=Path("data/synthetic"))
    for p in (export, sub.add_parser("calibrate", help="compare generated shares with the HIES targets")):
        p.add_argument("--seeds", default="1-5")
        p.add_argument("--start", type=date.fromisoformat, default=date(2025, 1, 1))
        p.add_argument("--end", type=date.fromisoformat, default=date(2025, 12, 31))
        p.add_argument("--personas", default=",".join(PERSONAS))
    args = parser.parse_args(argv)
    personas = args.personas.split(",")

    if args.command == "export":
        data = rows(personas, _seeds(args.seeds), args.start, args.end)
        path = write_csv(data, args.out / "pakledger.csv")
        print(f"Wrote {len(data)} rows to {path}")
        return 0

    failed = 0
    for key in personas:
        persona = PERSONAS[key]
        for seed in _seeds(args.seeds):
            events = Generator(persona, seed).generate(args.start, args.end)
            result = compare(events, persona.tilt)
            misses = [r for r in result if not r[3]]
            failed += bool(misses)
            print(f"{key:<11} seed {seed}: {len(result) - len(misses)}/{len(result)} groups within {TOLERANCE_PP} pp")
            for group, target, got, _ in misses:
                print(f"    {HIES_GROUPS[group][0]}: target {target:.1f}%, generated {got:.1f}%")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
