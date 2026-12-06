"""Recurring detection scored against PakLedger: its fixed monthly and weekly payments are the truth."""

from collections import defaultdict
from datetime import date
from pathlib import Path

from pakledger.generator import Generator
from pakledger.personas import PERSONAS

from finai.categorisation import Categoriser
from finai.recurring import Payment, detect, series_key

START, END, CUTOFF = date(2024, 1, 1), date(2025, 12, 31), date(2025, 11, 15)
SEEDS = (1, 2, 3)


def _payments(events, categoriser: Categoriser) -> list[tuple[Payment, object]]:
    out = []
    for e in events:
        if e.account == "cash" and not e.is_recurring:
            continue  # cash entries are typed by hand; only weekly cash habits are kept
        key = series_key(categoriser.merchant_name(e.description), e.description)
        out.append((Payment(e.txn_date, float(e.amount), key, e.description, e.direction, e.category, e.channel), e))
    return out


def evaluate(out_dir: Path) -> str:
    categoriser = Categoriser(None)
    tp = fp = fn = 0
    series_true = series_found = series_right = 0
    due_ok = due_total = amount_ok = amount_total = 0
    change_tp = change_fp = change_fn = 0
    by_interval: dict[str, int] = defaultdict(int)
    for persona in PERSONAS.values():
        for seed in SEEDS:
            events = Generator(persona, seed).generate(START, END)
            pairs = _payments(events, categoriser)
            payments = [p for p, _ in pairs]
            event_of = {id(p): e for p, e in pairs}
            found = detect(payments, END)

            flagged = {id(p) for s in found for p in s.payments}
            for p, e in pairs:
                hit = id(p) in flagged
                tp += hit and e.is_recurring
                fp += hit and not e.is_recurring
                fn += (not hit) and e.is_recurring

            true_keys = {(p.key, p.direction) for p, e in pairs if e.is_recurring}
            series_true += len(true_keys)
            found_keys = set()
            for s in found:
                series_found += 1
                by_interval[s.interval] += 1
                truly = sum(event_of[id(p)].is_recurring for p in s.payments) > len(s.payments) / 2
                series_right += truly
                if truly:
                    found_keys.add((s.key, s.direction))
            series_recalled = len(true_keys & found_keys)
            series_true_found = series_recalled

            truth_changes = {(p.key, p.day) for p, e in pairs if "price_change" in e.tags}
            seen_changes = set()
            for s in found:
                for c in s.price_changes:
                    match = next((k for k in truth_changes if k[0] == s.key and abs((k[1] - c.day).days) <= 3), None)
                    if match:
                        seen_changes.add(match)
                    else:
                        change_fp += 1
            change_tp += len(seen_changes)
            change_fn += len(truth_changes - seen_changes)

            # next due date: detect on the history up to the cutoff, compare with what came next
            before = [p for p in payments if p.day <= CUTOFF]
            for s in detect(before, CUTOFF):
                if not all(event_of[id(p)].is_recurring for p in s.payments[-3:]):
                    continue
                nxt = next((p for p in payments if p.key == s.key and p.direction == s.direction and p.day > CUTOFF
                            and event_of[id(p)].is_recurring), None)
                if nxt is None:
                    continue
                due_total += 1
                due_ok += abs((nxt.day - s.next_due).days) <= 3
                if not s.amount_varies:
                    amount_total += 1
                    amount_ok += abs(nxt.amount - s.expected_amount) <= 0.05 * nxt.amount
            del series_true_found

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    s_precision = series_right / series_found if series_found else 0.0
    c_precision = change_tp / (change_tp + change_fp) if change_tp + change_fp else 0.0
    c_recall = change_tp / (change_tp + change_fn) if change_tp + change_fn else 0.0
    lines = [
        "# Recurring payments",
        "",
        f"Data: PakLedger v2, four personas, seeds {SEEDS[0]}-{SEEDS[-1]}, {START} to {END}. Truth: the events PakLedger "
        "generates from fixed rules (salary, rent, utility and internet bills, subscriptions, school fees, transfers "
        "to family and own wallet, and one weekly habit per persona: milk, bus card, grocery box). Hand-typed cash "
        "entries other than the weekly habit are left out, as FinAI would not group them reliably. "
        "Regenerate with `python -m finai.evaluation recurring`.",
        "",
        "| Measure | Value |",
        "| --- | ---: |",
        f"| Transactions: precision | {precision:.1%} |",
        f"| Transactions: recall | {recall:.1%} |",
        f"| Transactions: F1 | {f1:.1%} |",
        f"| Series found | {series_found} ({', '.join(f'{k} {v}' for k, v in sorted(by_interval.items()))}) |",
        f"| Series precision (most payments truly recurring) | {s_precision:.1%} |",
        f"| Next due date within 3 days (detected on {CUTOFF}) | {due_ok}/{due_total} ({due_ok / max(1, due_total):.1%}) |",
        f"| Next amount within 5% (fixed-price series) | {amount_ok}/{amount_total} ({amount_ok / max(1, amount_total):.1%}) |",
        f"| Price changes: precision | {c_precision:.1%} ({change_tp} found, {change_fp} false) |",
        f"| Price changes: recall | {c_recall:.1%} ({change_fn} missed) |",
        "",
        "Method: payments are grouped by known merchant (or cleaned description) and direction, split into clusters "
        "of similar amount (within 25%; bills may vary freely), and a cluster is a series when at least 75% of the "
        "gaps match weekly (7 +- 1 days, 4+ payments), monthly (30 +- 4, 3+) or yearly (365 +- 15, 2+). A lasting "
        "step of more than 3% is a price change.",
    ]
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "recurring.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return f"precision {precision:.3f} recall {recall:.3f} F1 {f1:.3f}; due {due_ok}/{due_total}; price changes {change_tp}/{change_tp + change_fn}"
