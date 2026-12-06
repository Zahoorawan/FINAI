# 6. TF-IDF + logistic regression as the categoriser's text model

Date: 2026-12-06. Status: accepted.

## Context

Milestone 1 categorised with the user's corrections, a merchant directory, note keywords and a
direction/channel rule. Merchants outside the directory (the long tail of kiryana stores,
karahi houses, medical stores) fell to keywords or to "Other". The report plans a trained text
model, compared against a keyword baseline, SetFit and a zero-shot LLM.

We scored them on PakLedger v2 (four personas, 16,749 labelled transactions) with a
leave-merchants-out split, so every test merchant is new to the model (`docs/results/categoriser.md`):

| Model | Accuracy | Macro-F1 |
| --- | ---: | ---: |
| Keyword + rule | 29.8% | 46.2% |
| Merchant directory + keyword + rule (milestone 1) | 64.9% | 67.9% |
| TF-IDF + LR (12,256 rows) | 67.3% | 70.6% |
| TF-IDF + LR, 16-shot | 47.9% | 62.0% |
| SetFit MiniLM-L12, 16-shot | 51.6% | 64.9% |
| Full pipeline with TF-IDF + LR | **81.4%** | **83.5%** |

## Decision

The model step uses TF-IDF over character 2-5-grams and word 1-2-grams with logistic
regression (scikit-learn), trained on all PakLedger rows by `python -m finai.cli train-categoriser`
and stored in `models/categoriser/` (not in git). It sits in the existing order: user override,
merchant directory, model (when at least 55% sure and the category fits the direction), keyword,
rule. Each transaction stores the step and its confidence; the app shows them in plain words and
can list the rows below 65% confidence.

The text the model sees is built by one function, `model_text`, used in training and prediction.

## Why not SetFit

With the same 16 examples per category, SetFit beats TF-IDF (64.9% against 62.0% macro-F1),
as few-shot learning should. With all training rows TF-IDF wins, trains in seconds instead of
ten minutes, predicts in 0.07 ms instead of 6.7 ms per row, and needs no torch at run time.
torch also needs care on Windows with Smart App Control (see `backend/requirements-ml.txt`).
SetFit stays in the harness (`--kind setfit` trains it for the app) and becomes the better
choice when real labelled data is scarce, for example per-user retraining on a few corrections.

## Consequences

- The app works without the model file and without scikit-learn: the model step is skipped.
- PakLedger text is synthetic, so the absolute scores are optimistic; the gold set of real
  statements decides the final numbers. The zero-shot LLM baseline waits for a Gemini key.
