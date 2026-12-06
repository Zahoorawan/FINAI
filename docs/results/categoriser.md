# Categoriser results

Data: PakLedger v2, four personas (student, salaried, family, freelancer), seeds 1-5, calendar year 2025: 16811 labelled transactions.

Split: leave-merchants-out with seed 13. About a quarter of the merchants and payees of every category are held out, so no test merchant appears in training. 12182 training rows, 4629 test rows, 147 held-out merchants and payees. Roman Urdu accuracy is on the 671 test rows whose note is in Roman Urdu.

| Model | Training rows | Accuracy | Macro-F1 | Roman Urdu accuracy | Train time (s) | ms per row | Note |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Keyword + rule | - | 28.9% | 42.7% | 56.8% | - | - | no training |
| Merchant directory + keyword + rule (milestone 1) | - | 63.5% | 71.3% | 75.6% | - | - | no training |
| TF-IDF + LR | 12182 | 64.2% | 61.4% | 100.0% | 7.6 | 0.07 |  |
| TF-IDF + LR, 16-shot | 352 | 42.9% | 56.5% | 72.7% | 0.3 | 0.10 | same rows as SetFit |
| SetFit MiniLM-L12, 16-shot | 352 | 46.6% | 48.8% | 65.9% | 662.4 | 11.59 | paraphrase-multilingual-MiniLM-L12-v2 |
| Zero-shot LLM (Gemini) | 0 | - | - | - | - | - | not run: needs a Gemini API key |
| Full pipeline: directory + TF-IDF + LR + keyword + rule | 12182 | 77.1% | 83.1% | 98.7% | - | - | what the app runs |

Best single model by macro-F1: **TF-IDF + LR**. The app runs it inside the full pipeline (user correction, merchant directory, model, keyword, rule); the directory row shows what the milestone 1 categoriser did on the same test set.

## F1 by category

| Category | Test rows | Keyword + rule | Merchant directory + keyword + rule (milestone 1) | TF-IDF + LR | TF-IDF + LR, 16-shot | SetFit MiniLM-L12, 16-shot | Full pipeline: directory + TF-IDF + LR + keyword + rule |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cash | 220 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| charity | 55 | 85.4% | 98.1% | 100.0% | 91.1% | 72.1% | 100.0% |
| clothing | 108 | 0.0% | 55.0% | 17.9% | 9.7% | 14.6% | 63.9% |
| dining | 824 | 47.1% | 77.2% | 62.5% | 37.1% | 56.2% | 83.9% |
| education | 57 | 60.0% | 71.6% | 46.2% | 46.4% | 24.4% | 78.9% |
| entertainment | 81 | 0.0% | 41.2% | 42.5% | 16.7% | 28.6% | 63.9% |
| family | 129 | 64.5% | 68.1% | 100.0% | 100.0% | 100.0% | 100.0% |
| fees | 0 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| groceries | 1291 | 15.4% | 56.2% | 57.4% | 26.1% | 22.0% | 75.4% |
| health | 131 | 46.8% | 88.0% | 48.8% | 16.3% | 25.0% | 87.6% |
| household | 62 | 0.0% | 54.1% | 40.4% | 29.8% | 14.8% | 68.1% |
| income_other | 82 | 0.0% | 0.0% | 73.2% | 98.8% | 71.6% | 100.0% |
| mobile_internet | 126 | 17.4% | 72.7% | 29.7% | 18.4% | 43.7% | 72.7% |
| other | 14 | 0.9% | 1.8% | 0.0% | 0.0% | 0.0% | 2.8% |
| personal_care | 137 | 0.0% | 63.7% | 58.8% | 24.6% | 12.8% | 76.6% |
| rent | 60 | 88.9% | 88.9% | 100.0% | 100.0% | 98.4% | 100.0% |
| salary | 60 | 100.0% | 100.0% | 0.0% | 100.0% | 0.0% | 100.0% |
| subscriptions | 60 | 0.0% | 100.0% | 64.5% | 53.1% | 0.0% | 75.9% |
| transfer_in | 86 | 67.7% | 67.7% | 100.0% | 100.0% | 100.0% | 100.0% |
| transfer_own | 120 | 100.0% | 100.0% | 100.0% | 96.8% | 100.0% | 100.0% |
| transport | 806 | 22.5% | 92.4% | 63.6% | 41.5% | 52.3% | 94.6% |
| utilities | 120 | 80.0% | 100.0% | 82.8% | 81.1% | 88.6% | 100.0% |

## Confusion matrix

![Confusion matrix of the full pipeline](categoriser_confusion.png)

Rows are the true category, columns the predicted one, for the full pipeline on the test set.

## Caveats

- PakLedger text is synthetic. Merchant spellings and notes follow patterns written for the generator, so scores here are an upper bound on what real statements give; the gold set of real SMS and statements is the real test.
- The split holds out merchants, not note wording. PakLedger draws notes from a fixed pool of Roman Urdu and English phrases, so test notes repeat phrases seen in training and the Roman Urdu accuracy of trained models is optimistic. Brand names of held-out merchants (for example a clothing label never seen before) carry no meaning on their own, which is why clothing and household score lowest.
- The zero-shot LLM row waits for a Gemini API key from the account owner.
- Regenerate everything with `python -m finai.evaluation categoriser` (add `--no-setfit` to skip SetFit).
