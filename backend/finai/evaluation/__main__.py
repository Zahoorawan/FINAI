import argparse
import sys
from datetime import date
from pathlib import Path

from finai.evaluation import DATA_SEEDS, DATA_YEAR, RESULTS, pakledger_rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m finai.evaluation")
    sub = parser.add_subparsers(dest="command", required=True)
    cat = sub.add_parser("categoriser", help="train and score the categorisers")
    cat.add_argument("--data", type=Path, default=None, help="PakLedger CSV export (default: generate)")
    cat.add_argument("--no-setfit", action="store_true", help="skip SetFit (no torch)")
    cat.add_argument("--out", type=Path, default=RESULTS)
    sms = sub.add_parser("sms", help="SMS round trip parse rate")
    sms.add_argument("--out", type=Path, default=RESULTS)
    for name, text in (("forecasting", "rolling-origin backtest of the spending forecasters"),
                       ("recurring", "recurring bill detection against PakLedger truth"),
                       ("anomalies", "anomaly detection against PakLedger's injected anomalies"),
                       ("budgets", "budget early warning: lead time and false alarms")):
        sub.add_parser(name, help=text).add_argument("--out", type=Path, default=RESULTS)
    agent = sub.add_parser("agent", help="FinAI-Bench: the assistant on PakLedger personas (live Gemini, test database)")
    agent.add_argument("--out", type=Path, default=RESULTS)
    agent.add_argument("--limit", type=int, default=None, help="run only the first N tasks")
    agent.add_argument("--personas", default=None, help="comma-separated persona keys (default: all four)")
    agent.add_argument("--interval", type=float, default=5.0, help="seconds between model requests (free tier)")
    voice = sub.add_parser("voice", help="live voice: latency, barge-in, spoken FinAI-Bench tasks (Gemini Live, test database)")
    voice.add_argument("--out", type=Path, default=RESULTS)
    voice.add_argument("--interval", type=float, default=4.0, help="seconds between calls (free tier)")
    voice.add_argument("--barge", type=int, default=3, help="barge-in trials")
    args = parser.parse_args(argv)

    if args.command == "voice":
        from finai.evaluation.voice_eval import evaluate as evaluate_voice

        print(evaluate_voice(args.out, args.interval, args.barge))
        return 0

    if args.command == "agent":
        from finai.evaluation.agent_bench import evaluate as evaluate_agent

        personas = args.personas.split(",") if args.personas else None
        print(evaluate_agent(args.out, args.limit, personas, args.interval))
        return 0

    if args.command == "forecasting":
        from finai.evaluation.forecast_eval import run, write

        cases, seconds, coverage = run()
        summary = write(cases, seconds, coverage, args.out)
        for horizon, model in summary["best"].items():
            print(f"{horizon}: best {model}")
        print(f"Interval coverage {summary['coverage'][0]}/{summary['coverage'][1]}; report in {args.out}")
        return 0
    if args.command == "recurring":
        from finai.evaluation.recurring_eval import evaluate as evaluate_recurring

        print(evaluate_recurring(args.out))
        return 0
    if args.command == "budgets":
        from finai.evaluation.budget_eval import evaluate as evaluate_budgets

        print(evaluate_budgets(args.out))
        return 0
    if args.command == "anomalies":
        from finai.evaluation.anomaly_eval import evaluate as evaluate_anomalies

        print(evaluate_anomalies(args.out))
        return 0

    if args.command == "sms":
        from finai.evaluation.sms_eval import sms_roundtrip, write_report

        result = sms_roundtrip(DATA_SEEDS[:3], date(DATA_YEAR, 1, 1), date(DATA_YEAR, 12, 31))
        path = write_report(result, args.out / "sms_parser.md")
        print(f"{result['exact']}/{result['total']} exact ({result['rate']:.1%}); report in {path}")
        return 0

    from finai.evaluation.categoriser_eval import evaluate, write_results

    rows, note = pakledger_rows(args.data)
    results, train, test = evaluate(rows, with_setfit=not args.no_setfit)
    summary = write_results(results, train, test, args.out, note)
    for name, s in summary["scores"].items():
        print(f"{name:<70} acc {s['accuracy']:.3f}  macro-F1 {s['macro_f1']:.3f}")
    print(f"Best model: {summary['best']}. Tables in {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
