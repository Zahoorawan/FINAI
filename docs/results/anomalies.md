# Unusual transactions

Data: PakLedger v2, four personas, seeds 1-3, 2024-01-01 to 2025-12-31: 19252 debits, of which 173 are injected anomalies (duplicate_charge 23, foreign_charge_odd_hour 46, large_at_known_merchant 58, large_new_merchant_odd_hour 46). Regenerate with `python -m finai.evaluation anomalies`.

| Method | Precision | Recall | F1 | Flagged | Recall: duplicate_charge | Recall: foreign_charge_odd_hour | Recall: large_at_known_merchant | Recall: large_new_merchant_odd_hour |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Z-score baseline (|z| > 3 within category) | 13.7% | 48.0% | 21.3% | 606 | 4% | 11% | 53% | 100% |
| Rules only | 68.1% | 75.1% | 71.4% | 191 | 87% | 65% | 59% | 100% |
| Isolation Forest only | 47.1% | 27.7% | 34.9% | 102 | 0% | 2% | 7% | 93% |
| Rules + Isolation Forest (the app) | 68.1% | 75.1% | 71.4% | 191 | 87% | 65% | 59% | 100% |

Features per debit: robust z-score of the amount within its category and within its merchant, how many times the merchant's usual amount it is, paid between midnight and 6 am, first payment to the merchant (after the first 60 days of history), and the same account, merchant and amount within a day. Rules, for payments of Rs 500 or more: a duplicate; a new merchant at night; at least 4 times the usual amount at a known merchant with z > 2.5 (Rs 1,000 or more); z > 3.5 within the category (Rs 2,000 or more). Bills, rent, school fees, family and charity skip the two size rules, and transfers between the user's own accounts are never scored. The forest (200 trees, 0.5% contamination) adds payments it isolates, explained by their strongest feature.

The rules were tuned on PakLedger, whose anomalies were written with the same four kinds in mind, so their scores here are optimistic. On this data the forest finds nothing the rules miss; it stays in the app as the general detector for kinds of oddity no rule describes.

Categories here are the true ones; in the app they come from the categoriser, so a wrong category can move a payment's z-score.
