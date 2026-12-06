# Recurring payments

Data: PakLedger v2, four personas, seeds 1-3, 2024-01-01 to 2025-12-31. Truth: the events PakLedger generates from fixed rules (salary, rent, utility and internet bills, subscriptions, school fees, transfers to family and own wallet, and one weekly habit per persona: milk, bus card, grocery box). Hand-typed cash entries other than the weekly habit are left out, as FinAI would not group them reliably. Regenerate with `python -m finai.evaluation recurring`.

| Measure | Value |
| --- | ---: |
| Transactions: precision | 100.0% |
| Transactions: recall | 99.4% |
| Transactions: F1 | 99.7% |
| Series found | 122 (monthly 110, weekly 12) |
| Series precision (most payments truly recurring) | 100.0% |
| Next due date within 3 days (detected on 2025-11-15) | 121/121 (100.0%) |
| Next amount within 5% (fixed-price series) | 97/97 (100.0%) |
| Price changes: precision | 100.0% (27 found, 0 false) |
| Price changes: recall | 100.0% (0 missed) |

Method: payments are grouped by known merchant (or cleaned description) and direction, split into clusters of similar amount (within 25%; bills may vary freely), and a cluster is a series when at least 75% of the gaps match weekly (7 +- 1 days, 4+ payments), monthly (30 +- 4, 3+) or yearly (365 +- 15, 2+). A lasting step of more than 3% is a price change.
