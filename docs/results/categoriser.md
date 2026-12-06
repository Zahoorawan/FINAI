# Categoriser results

Data: PakLedger v2, four personas (student, salaried, family, freelancer), seeds 1-5, calendar year 2025: 16749 labelled transactions.

Split: leave-merchants-out with seed 13. About a quarter of the merchants and payees of every category are held out, so no test merchant appears in training. 12256 training rows, 4493 test rows, 147 held-out merchants and payees. Roman Urdu accuracy is on the 689 test rows whose note is in Roman Urdu.

| Model | Training rows | Accuracy | Macro-F1 | Roman Urdu accuracy | Train time (s) | ms per row | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Keyword + rule | - | 29.8% | 46.2% | 58.2% | - | - | no training |
| Merchant directory + keyword + rule (milestone 1) | - | 64.9% | 67.9% | 74.5% | - | - | no training |
| TF-IDF + LR | 12256 | 67.3% | 70.6% | 98.8% | 8.4 | 0.07 |  |
| TF-IDF + LR, 16-shot | 336 | 47.9% | 62.0% | 79.7% | 0.4 | 0.08 | same rows as SetFit |
| SetFit MiniLM-L12, 16-shot | 336 | 51.6% | 64.9% | 72.6% | 636.1 | 6.65 | paraphrase-multilingual-MiniLM-L12-v2 |
| Zero-shot LLM (Gemini) | 0 | - | - | - | - | - | not run: needs a Gemini API key |
| Full pipeline: directory + TF-IDF + LR + keyword + rule | 12256 | 81.4% | 83.5% | 99.0% | - | - | what the app runs |

Best single model by macro-F1: **TF-IDF + LR**. The app runs it inside the full pipeline (user correction, merchant directory, model, keyword, rule); the directory row shows what the milestone 1 categoriser did on the same test set.

## F1 by category

| Category | Test rows | Keyword + rule | Merchant directory + keyword + rule (milestone 1) | TF-IDF + LR | TF-IDF + LR, 16-shot | SetFit MiniLM-L12, 16-shot | Full pipeline: directory + TF-IDF + LR + keyword + rule |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cash | 168 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| charity | 58 | 89.5% | 95.5% | 100.0% | 89.5% | 89.5% | 100.0% |
| clothing | 170 | 0.0% | 38.9% | 31.9% | 14.1% | 16.4% | 58.8% |
| dining | 812 | 44.6% | 76.7% | 71.6% | 45.5% | 51.6% | 83.3% |
| education | 65 | 66.7% | 81.4% | 83.3% | 32.4% | 28.3% | 91.3% |
| entertainment | 84 | 0.0% | 25.0% | 47.2% | 25.2% | 27.2% | 58.8% |
| family | 135 | 69.8% | 72.3% | 100.0% | 100.0% | 100.0% | 100.0% |
| fees | 0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| groceries | 987 | 20.5% | 65.5% | 59.7% | 37.1% | 30.1% | 86.5% |
| health | 102 | 48.9% | 75.6% | 55.2% | 19.8% | 19.3% | 83.1% |
| household | 106 | 0.0% | 43.0% | 47.8% | 16.4% | 25.5% | 62.3% |
| income_other | 48 | 0.0% | 0.0% | 61.5% | 89.7% | 94.1% | 100.0% |
| mobile_internet | 266 | 55.0% | 90.1% | 59.7% | 45.9% | 61.4% | 95.1% |
| personal_care | 158 | 0.0% | 0.0% | 67.8% | 23.3% | 24.1% | 43.6% |
| rent | 60 | 90.9% | 90.9% | 100.0% | 100.0% | 100.0% | 100.0% |
| salary | 60 | 100.0% | 100.0% | 0.0% | 100.0% | 100.0% | 100.0% |
| subscriptions | 120 | 0.0% | 100.0% | 84.5% | 76.9% | 96.4% | 92.0% |
| transfer_in | 87 | 78.4% | 78.4% | 100.0% | 100.0% | 100.0% | 100.0% |
| transfer_own | 120 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| transport | 767 | 19.1% | 91.9% | 57.0% | 42.4% | 52.0% | 97.9% |
| utilities | 120 | 87.6% | 100.0% | 84.5% | 81.1% | 81.1% | 100.0% |

## Confusion matrix

![Confusion matrix of the full pipeline](categoriser_confusion.png)

Rows are the true category, columns the predicted one, for the full pipeline on the test set.

## Caveats

- PakLedger text is synthetic. Merchant spellings and notes follow patterns written for the generator, so scores here are an upper bound on what real statements give; the gold set of real SMS and statements is the real test.
- The split holds out merchants, not note wording. PakLedger draws notes from a fixed pool of Roman Urdu and English phrases, so test notes repeat phrases seen in training and the Roman Urdu accuracy of trained models is optimistic. Brand names of held-out merchants (for example a clothing label never seen before) carry no meaning on their own, which is why clothing and household score lowest.
- The zero-shot LLM row waits for a Gemini API key from the account owner.
- Regenerate everything with `python -m finai.evaluation categoriser` (add `--no-setfit` to skip SetFit).
