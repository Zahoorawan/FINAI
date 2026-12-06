# 8. Rule-based recurring detection; rules plus Isolation Forest for unusual activity

Date: 2026-12-06. Status: accepted.

## Context

Milestone 4 adds a Bills and subscriptions page and an Unusual activity panel. Both have truth in
PakLedger: it generates bills, subscriptions, transfers and weekly habits from fixed rules, and
injects four kinds of anomaly (duplicate charge, large payment at a known merchant, a new
merchant at night, a foreign charge at night).

## Decision

**Recurring payments** (`finai.recurring`) are found without a model: group payments by known
merchant (or cleaned text) and direction, split by amount (within 25%, bills may vary), and call a
cluster a series when 75% of the gaps match weekly, monthly or yearly. A lasting step of more than
3% is a price change. Next due date and amount come from the last payments. On PakLedger: 100%
precision, 99.4% recall, next due date right 121/121, price changes 27/27
(`docs/results/recurring.md`). Series are stored (`recurring_series`) so the user's confirm or
dismiss survives re-detection. Transfers between the user's own accounts and cash withdrawals are
not bills and are left out.

**Unusual activity** (`finai.anomalies`) runs explainable rules (duplicate, a new merchant at
night, several times the usual amount at a merchant, far above the usual for the category) and an
Isolation Forest over the same features, compared with a z-score baseline
(`docs/results/anomalies.md`):

| Method | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| Z-score within category | 13.7% | 48.0% | 21.3% |
| Rules | 68.1% | 75.1% | 71.4% |
| Isolation Forest | 47.1% | 27.7% | 34.9% |
| Rules + forest (the app) | 68.1% | 75.1% | 71.4% |

Each flag carries a sentence saying why. Flags are stored (`anomaly_flags`); dismissed ones stay
dismissed. Flags refresh when the panel loads and after an import is committed.

## Consequences

- The rules were tuned on PakLedger, whose anomalies were written with these four kinds in mind,
  so their scores are circular and optimistic. The real test is the gold set of real statements.
- On synthetic data the forest adds no recall beyond the rules. It stays (at 0.5% contamination)
  because it is the only part that can notice a kind of oddity no rule describes; if real data
  shows it adds only false alarms, it can be turned off in `find_anomalies`.
- Moving money between your own accounts is never flagged, so a monthly top-up of the wallet does
  not become an alert.
