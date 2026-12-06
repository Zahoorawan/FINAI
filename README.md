# FinAI

AI personal finance assistant for Pakistan: reads bank and wallet SMS, PDF/CSV statements and manual entries into one ledger, categorises, forecasts, warns about budgets, and answers questions by text, live voice and WhatsApp. BSCS final-year project, Abasyn University Islamabad. The design is in `../docs/FinAI_FYP_Report_v2.docx`.

## Layout

| Folder | What it is |
| --- | --- |
| `backend/` | Python FastAPI app, PostgreSQL via SQLAlchemy and Alembic |
| `backend/finai/ingestion/` | SMS reader, statement reader (CSV, PDF), import preview and commit |
| `backend/finai/ledger/` | The only writer of transactions: account matching, dedupe, summaries |
| `backend/finai/categorisation/` | Merchant normalisation and the categoriser (override, alias, model, keyword, rule) and its trained text models |
| `backend/finai/forecasting/` | Spending forecasts: baselines, SARIMA, Prophet, LightGBM/XGBoost; `project_month` for the Overview |
| `backend/finai/recurring/` | Finds bills and subscriptions, next due date and price changes |
| `backend/finai/anomalies/` | Unusual activity: rules and Isolation Forest, each flag with a reason |
| `backend/finai/budgets/` | Monthly limits, the category's own pace, early warning (on track, watch, likely over, over), suggested limits |
| `backend/finai/goals/` | Savings goals: progress from the real monthly surplus, completion date, what-if (pure functions) |
| `backend/finai/evaluation/` | Scores FinAI against PakLedger truth: categoriser, SMS round trip, forecasts, recurring, anomalies |
| `web/` | Desktop web app: Vite, React, TypeScript, Tailwind, Base UI |
| `pakledger/` | Synthetic Pakistani ledger generator: four personas, ~330 merchants, HIES-calibrated shares, CSV/PDF/SMS renderers, labelled dataset export |
| `docs/` | ADRs, the interface design rules and `results/` (tables and figures for the FYP report). `CONTEXT.md` is the glossary |
| `models/` | Trained model files, not in git (see `models/README.md`) |

## Run it on Windows

You need Python 3.12 or newer, Node.js 22 or newer, and PostgreSQL 16 (either Docker Desktop or the normal Windows installer).

**1. Database.** With Docker Desktop, from this folder:

```powershell
docker compose up -d db
```

Without Docker, install PostgreSQL 16, then in SQL Shell (psql) as `postgres`:

```sql
CREATE USER finai WITH PASSWORD 'finai' CREATEDB;
CREATE DATABASE finai OWNER finai;
CREATE DATABASE finai_test OWNER finai;
\c finai
CREATE EXTENSION IF NOT EXISTS citext;
\c finai_test
CREATE EXTENSION IF NOT EXISTS citext;
```

**2. Backend.** In PowerShell:

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pip install -e ..\pakledger
copy .env.example .env      # then set FINAI_JWT_SECRET to a long random string
python -m finai.cli init-db
uvicorn finai.main:app --reload
```

The API runs at http://localhost:8000 and its interactive docs at http://localhost:8000/docs. Run the tests with `pytest`.

If PowerShell blocks `Activate.ps1`, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.

**3. Demo account (development only).** Creates `test@gmail.com` / `12345678` with six months of synthetic PakLedger data. Running it again resets that account.

```powershell
python -m finai.cli seed-demo
```

**4. Models (optional).** The categoriser works without its model; with it, merchants that are not in FinAI's directory are categorised by a trained text model. The same extras add LightGBM, XGBoost, SARIMA and Prophet for the forecasting backtest; the app itself projects with a monthly-profile baseline that needs none of them.

```powershell
pip install -r requirements-ml.txt --extra-index-url https://download.pytorch.org/whl/cpu
python -m finai.cli train-categoriser
python -m finai.cli seed-demo     # re-seed so the demo account uses the model
```

**5. Web app.** In a second terminal:

```powershell
cd web
npm install
npm run dev
```

Open http://localhost:5173 and sign in with the demo account, or create your own. The web app forwards `/api` to the backend on port 8000.

**Shortcut.** After the first setup, `.\start.ps1` from this folder starts the API and the web app in two windows and opens the browser.

**Windows notes.** The default install (compiled SQLAlchemy, `psycopg[binary]`, and in the ML extras Prophet and current pandas, pyarrow, statsmodels and transformers) needs Smart App Control off (Windows Security, App & browser control), because it blocks DLLs from unsigned wheels. Smart App Control cannot be turned back on without resetting Windows, so if you keep it on:

- install SQLAlchemy without its C extension: `$env:DISABLE_SQLALCHEMY_CEXT=1; pip install --no-binary sqlalchemy sqlalchemy`;
- if `psycopg-binary` is blocked, uninstall it and keep `C:\Program Files\PostgreSQL\16\bin` on `PATH` so psycopg uses the server's `libpq.dll` (`start.ps1` adds it either way);
- in the ML extras, skip Prophet and use the upper bounds noted in `requirements-ml.txt`. The app itself runs on `requirements.txt` alone.

## Milestones

1. **Done**: ledger, auth, SMS paste, PDF/CSV statements with balance check, manual entry, dedupe, rule-based categoriser, desktop web app (Overview, Transactions, import review).
2. **Done**: PakLedger v2. Four personas (student, salaried, family household, freelancer), Ramadan and Eid calendar, injected anomalies, ~330 merchants, shares calibrated to HIES 2024-25 (`pakledger/CALIBRATION.md`, `python -m pakledger calibrate`), SMS renderer with a round-trip check against the SMS reader (`docs/results/sms_parser.md`), labelled dataset export (`python -m pakledger export --out ..\data\synthetic`).
3. **Done**: categoriser training and evaluation. Leave-merchants-out split; keyword/rule baseline, TF-IDF + LR, SetFit (16-shot); zero-shot LLM is a stub waiting for a Gemini key. Results in `docs/results/categoriser.md`, choice in ADR 0006. The app shows how each category was decided and can filter rows the categoriser was unsure of.
4. **Done**: forecasting, recurring bills, unusual activity. Rolling-origin backtest of naive, seasonal-naive, moving-average and monthly-profile baselines, SARIMA, Prophet, LightGBM and XGBoost with payday and Ramadan/Eid features; results in `docs/results/forecasting.md`, choice in ADR 0007. Bills and subscriptions page with due dates, price changes, confirm and dismiss; Overview projection with an 80% band and an Unusual activity panel; flagged rows marked in Transactions. Recurring and anomaly results in `docs/results/recurring.md` and `anomalies.md`, ADR 0008. Regenerate with `python -m finai.evaluation forecasting|recurring|anomalies`.
5. **Done**: budgets and goals. Monthly limits per category or for all spending, suggested from the last three months; a pace marker that follows each category's own pattern; projected month-end from the milestone 4 forecaster; an early warning scored on PakLedger for lead time and false alarms (`docs/results/budgets.md`, ADR 0009). Savings goals paced on the real monthly surplus, with projected completion date, amount needed per month, contributions and a live what-if (cut a category, save more). Regenerate with `python -m finai.evaluation budgets`.
6. Agent on Gemini with tools over read-only views and row-level security; FinAI-Bench.
7. Live voice with Gemini Live in Pipecat; cascaded STT-LLM-TTS for comparison.
8. WhatsApp channel (Meta Cloud API).

Steps that need API keys (Gemini, Meta) wait for the account owner.

## Working rules

- Code follows `docs/DESIGN.md` for the interface and deep-module design for the backend: each package has one small entry point and keeps its details inside.
- Never commit `.env`, real statements or real SMS. Put private files in `data/private/`, which git ignores.
