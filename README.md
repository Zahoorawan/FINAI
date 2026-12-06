# FinAI

AI personal finance assistant for Pakistan: reads bank and wallet SMS, PDF/CSV statements and manual entries into one ledger, categorises, forecasts, warns about budgets, and answers questions by text, live voice and WhatsApp. BSCS final-year project, Abasyn University Islamabad. The design is in `../docs/FinAI_FYP_Report_v2.docx`.

## Layout

| Folder | What it is |
| --- | --- |
| `backend/` | Python FastAPI app, PostgreSQL via SQLAlchemy and Alembic |
| `backend/finai/ingestion/` | SMS reader, statement reader (CSV, PDF), import preview and commit |
| `backend/finai/ledger/` | The only writer of transactions: account matching, dedupe, summaries |
| `backend/finai/categorisation/` | Merchant normalisation and the categoriser (override, alias, model, keyword, rule) |
| `app/` | Expo (React Native) app, run as a web app now; Android later |
| `pakledger/` | Synthetic Pakistani ledger generator and renderers (CSV, PDF; SMS next) |
| `docs/` | ADRs and the interface design rules. `CONTEXT.md` is the glossary |

## Run it on Windows

You need Python 3.12 or newer, Node.js 22 LTS, and PostgreSQL 16 (either Docker Desktop or the normal Windows installer).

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

**3. App.** In a second terminal:

```powershell
cd app
npm install
copy .env.example .env
npx expo start --web
```

Open http://localhost:8081, create an account, then use **Add transactions** to paste SMS or upload a statement.

## Milestones

1. **Done**: ledger, auth, SMS paste, PDF/CSV statements with balance check, manual entry, dedupe, rule-based categoriser, Home and Transactions screens.
2. PakLedger generator v1 (personas, HIES shares, calendar, ~300 merchants, SMS and PDF renderers) and the calibration table.
3. Categoriser training: keyword baseline, TF-IDF + LR, SetFit, zero-shot LLM; evaluation harness.
4. Forecasting (naive, seasonal-naive, moving average, ARIMA, Prophet, XGBoost), recurring bills, Isolation Forest anomalies.
5. Budgets with early warnings, savings goals and what-if.
6. Agent on Gemini with tools over read-only views and row-level security; FinAI-Bench.
7. Live voice with Gemini Live in Pipecat; cascaded STT-LLM-TTS for comparison.
8. WhatsApp channel (Meta Cloud API).

Steps that need API keys (Gemini, Meta) wait for the account owner.

## Working rules

- Code follows `docs/DESIGN.md` for the interface and deep-module design for the backend: each package has one small entry point and keeps its details inside.
- Never commit `.env`, real statements or real SMS. Put private files in `data/private/`, which git ignores.
