"""SMS round trip: PakLedger renders events as SMS, FinAI reads them back."""

from collections import Counter
from datetime import date
from pathlib import Path

from pakledger.generator import Generator
from pakledger.personas import PERSONAS
from pakledger.sms import SmsRenderer

from finai.ingestion.sms import read_sms


def sms_roundtrip(seeds: list[int], start: date, end: date) -> dict:
    """Share of rendered SMS whose amount, date and direction come back exactly."""
    total = exact = merchant = account = 0
    misses: Counter[str] = Counter()
    by_institution: Counter[str] = Counter()
    ok_by_institution: Counter[str] = Counter()
    for key, persona in PERSONAS.items():
        for seed in seeds:
            renderer = SmsRenderer(persona, seed)
            for e in Generator(persona, seed).generate(start, end):
                text = renderer.render(e)
                if not text:
                    continue
                institution = persona.bank if e.account == "bank" else persona.wallet
                total += 1
                by_institution[institution] += 1
                txn = read_sms(text, e.txn_date).txn
                if txn is None:
                    misses["not read as a transaction"] += 1
                    continue
                wrong = [name for name, got, want in (("amount", txn.amount, e.amount), ("date", txn.txn_date, e.txn_date),
                                                      ("direction", txn.direction, e.direction)) if got != want]
                if wrong:
                    misses["wrong " + " and ".join(wrong)] += 1
                    continue
                exact += 1
                ok_by_institution[institution] += 1
                if txn.merchant_raw and e.payee and e.payee.lower()[:6] in txn.merchant_raw.lower():
                    merchant += 1
                want_last4 = persona.bank_last4 if e.account == "bank" else persona.wallet_last4
                if txn.account_hint == want_last4:
                    account += 1
    return {
        "total": total,
        "exact": exact,
        "rate": exact / total if total else 0.0,
        "merchant_rate": merchant / total if total else 0.0,
        "account_rate": account / total if total else 0.0,
        "misses": dict(misses),
        "by_institution": {k: (ok_by_institution[k], v) for k, v in sorted(by_institution.items())},
    }


def write_report(result: dict, path: Path) -> Path:
    lines = [
        "# SMS round trip on PakLedger",
        "",
        "PakLedger renders every bank and wallet event of the four personas as an SMS alert; "
        "`finai.ingestion.sms.read_sms` reads it back. A message counts when amount, date and direction "
        "all match the true event. Regenerate with `python -m finai.evaluation sms`.",
        "",
        f"- Messages: {result['total']}",
        f"- Amount, date and direction exact: **{result['exact']} ({result['rate']:.1%})**",
        f"- Payee name found in the merchant field: {result['merchant_rate']:.1%}",
        f"- Account last four digits found: {result['account_rate']:.1%} (wallet alerts carry no account number)",
        "",
        "| Institution | Exact | Messages |",
        "| --- | ---: | ---: |",
        *[f"| {k} | {ok} | {n} |" for k, (ok, n) in result["by_institution"].items()],
    ]
    if result["misses"]:
        lines += ["", "Misses: " + ", ".join(f"{k}: {v}" for k, v in result["misses"].items())]
    lines += ["", "These SMS are synthetic: the formats imitate real alerts but were written for PakLedger, so this "
              "measures the parser against known variation, not against real bank traffic (see ADR 0003)."]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
