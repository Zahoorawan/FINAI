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
| `backend/finai/personality/` | Money personality: seven habit numbers per user, k-means clusters learned on synthetic PakLedger users (`train.py`, numpy), matched to the nearest type on the server (`model.py`, `model.json`) |
| `backend/finai/reminders/` | Reminders the user sets for themself: once or daily/weekly/monthly, Done and Snooze, times in Pakistan time stored as UTC; sent to WhatsApp by a background loop |
| `backend/finai/coaching/` | Behaviour insights (payday week, weekends, categories rising or falling, busiest day) and proactive coaching (three-line weekly summary, nudges at the moment of risk) |
| `backend/finai/agent/` | The assistant: Gemini agent, user-scoped tools, confirm-before-write actions, chat history, starter questions |
| `backend/finai/channels/whatsapp/` | WhatsApp: Meta Cloud API webhook (signed, deduplicated), number linking, the same assistant, SMS and statement previews, voice notes, alerts |
| `backend/finai/voice/` | Live voice: Pipecat pipeline with Gemini Live native audio over SmallWebRTC, the assistant's own tools, spoken confirmations |
| `backend/finai/evaluation/` | Scores FinAI against PakLedger truth: categoriser, SMS round trip, forecasts, recurring, anomalies, budgets, FinAI-Bench, live voice |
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
copy .env.example .env      # then set FINAI_JWT_SECRET, and FINAI_GEMINI_API_KEY for the assistant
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

**5. Voice chat (optional).** The Talk button on the Assistant page needs Pipecat in the backend venv and the same `FINAI_GEMINI_API_KEY`:

```powershell
pip install -r requirements-voice.txt
```

Restart the API, open Assistant, press **Talk** and allow the microphone. Speak in English or Urdu; FinAI answers out loud, you can talk over it to interrupt, and a change (log an expense, set a budget, add to a goal) is read back and saved only when you say yes or press Confirm. The call's transcript stays in the chat history.

**6. WhatsApp (optional).** Needs a Meta developer app with the WhatsApp product (Meta's free test number is enough):

1. In [Meta for Developers](https://developers.facebook.com/apps), create an app (type Business), add **WhatsApp**, and open **WhatsApp > API Setup**. Add your own phone as a test recipient.
2. Put these in `backend/.env` (never commit it): `FINAI_WA_ACCESS_TOKEN` (the access token on API Setup; it lasts 24 hours, a system-user token lasts longer), `FINAI_WA_PHONE_NUMBER_ID` (API Setup), `FINAI_WA_APP_SECRET` (App settings > Basic), and `FINAI_WA_VERIFY_TOKEN` (any random string you choose). Restart the API.
3. Run `powershell -ExecutionPolicy Bypass -File .\tunnel.ps1` from this folder. It installs `cloudflared` if needed, opens a free public HTTPS address and prints the callback URL.
4. In Meta, **WhatsApp > Configuration > Webhook > Edit**: paste the callback URL (`https://....trycloudflare.com/api/whatsapp/webhook`) and your verify token, press **Verify and save**, then subscribe to the **messages** field.
5. In FinAI, open **Settings > Connect WhatsApp**, press **Get a link code**, and send the message it shows (`link 123456`) from your phone to the test number.

Then ask questions, forward bank SMS, send PDF statements or voice notes. Alerts (opt in on Settings) are sent within 24 hours of your last message; outside that window WhatsApp needs an approved template, set with `FINAI_WA_ALERT_TEMPLATE`. The tunnel's address changes every time it starts, so update the callback URL in Meta each time.

**7. Web app.** In a second terminal:

```powershell
cd web
npm install
npm run dev
```

Open http://localhost:5173 and sign in with the demo account, or create your own. The web app forwards `/api` to the backend on port 8000.

**Shortcut.** After the first setup, `powershell -ExecutionPolicy Bypass -File .\start.ps1` from this folder starts the API and the web app in two windows and opens the browser.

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
6. **Done**: the assistant. A Gemini agent (google-genai, `gemini-3.5-flash-lite` by default) with nine read tools and three write tools over the signed-in user's own data, scoped on the server; writes (log an expense or income, set a budget, add to a goal) become confirm cards and run only when the user confirms. Replies stream to the Assistant page with tool activity, Markdown tables and amounts in Geist Mono; English, Urdu and Roman Urdu; no investment advice. Chats are kept per user. FinAI-Bench scores it on four PakLedger personas (`docs/results/agent.md`, ADR 0010). Needs `FINAI_GEMINI_API_KEY` in `backend/.env`; run the bench with `python -m finai.evaluation agent`.
7. **Done**: live voice. A Talk button opens a full-panel voice chat (orb that follows the mic and the voice, listening, thinking and speaking states, mute, end, live transcript, tool chips, confirm cards). Pipecat 1.18 runs inside the API: SmallWebRTC in and out, Gemini Live native audio (`gemini-4-live`), the assistant's own tools for the signed-in user, writes read back and confirmed by a spoken yes, barge-in, English and Urdu, transcripts saved to the same chat history. Scored end to end with a WebRTC client and text-to-speech clips: median 1.66 s from the end of speech to the reply (p90 2.39 s), barge-in stops in 0.59 s, 13/15 spoken FinAI-Bench tasks (`docs/results/voice.md`, ADR 0011). Run with `python -m finai.evaluation voice`. The cascaded STT-LLM-TTS comparison is not done: there is no free hosted option and a local one needs model downloads.
8. **Done (waiting for the live test)**: WhatsApp channel on the Meta Cloud API. Signed, deduplicated webhook; link a number with a 6-digit code from Settings; the same assistant and tools answer in plain WhatsApp text, with Confirm and Cancel buttons for changes; forwarded bank SMS and PDF or CSV statements become a preview with Save and Discard; voice notes are transcribed by Gemini; opt-in alerts respect the 24-hour window or use an approved template. `tunnel.ps1` gives a free public HTTPS address. ADR 0012, `docs/results/whatsapp.md`.

9. **Done**: behaviour insights and proactive coaching. `finai.coaching` finds habits in everyday spending against the user's own normal: the week after payday, weekend against weekday days, weekend spending rising or falling, categories up or down over four weeks, a stand-out weekday. Each is one sentence with its numbers and its effect in rupees a month; rent, bills, fees and other fixed or lumpy payments are left out so they do not look like habits. A three-line weekly summary (what changed, one win, one thing to watch) and nudges for right now (a budget at risk with the daily amount that keeps it in, salary just arrived, a costly weekend ahead, bills bunching up). Shown on the Overview (Your week, Your spending patterns, nudge banners), answered by the assistant through two new read tools (`spending_patterns`, `weekly_summary`), and sent on WhatsApp to opted-in users: nudges with the hourly alerts and the weekly summary once each Monday. API: `GET /api/insights/patterns`, `/api/coaching/weekly`, `/api/coaching/nudges`. Tests in `backend/tests/test_coaching.py`.

10. **Done**: money personality. Each user is described by seven habit numbers from the last six months (share of income saved, months over income, fixed-cost share, eating out/shopping/fun share, weekend against weekday, payday week against the rest, share spent in big one-off purchases). k-means, trained on 1,200 varied synthetic PakLedger users, groups them into types (Steady Saver, Steady Pacer, Weekday Spender, Stretched Spender, Lifestyle Spender at k = 5); the app matches a user to the nearest cluster centre and explains it with the habits that define that type, with the user's numbers against the typical ones, plus one tip. Worked out on the server without Gemini; only when the user asks the assistant does the result (type, reasons, tip, no transactions) go to Gemini to be phrased. Train with `python -m finai.cli train-personality --users 1200` (writes `backend/finai/personality/model.json`, kept in git, and `docs/results/personality.md`: silhouette and stability per k, a held-out check, and whether the habit numbers recover the habits planted in PakLedger). Shown on the Overview (Your money personality, with How it works), answered by the assistant through `money_personality`. API: `GET /api/insights/personality`. Decision: `docs/adr/0013-money-personality.md`. Tests in `backend/tests/test_personality.py`.

11. **Done**: reminders. The user sets reminders for themself (pay a bill, move money to savings, check a refund) on the Reminders page or by asking the assistant (web, voice or WhatsApp: "remind me to pay the electricity bill on the 10th"); the assistant shows the reminder and saves it only after the user confirms. Each has text, a date and time (Pakistan time), an optional amount, and repeats once, daily, weekly or monthly (a monthly one on the 31st falls on the last day of short months). When one is due it shows as a pop-up and a banner on the Overview while FinAI is open, as a Windows notification if allowed, and on WhatsApp with Done and Snooze 1 hour buttons. WhatsApp only allows free messages within 24 hours of the user's last message; outside that window FinAI uses the approved template if `FINAI_WA_ALERT_TEMPLATE` is set, and otherwise the reminder waits in the app. Done on a repeating reminder moves it to its next time. Reminders more than a day late are not sent to WhatsApp, and nothing is sent while the server is off. API: `/api/reminders` (list, create, change, delete, `/done`, `/snooze`). Decision: `docs/adr/0014-reminders.md`. Tests in `backend/tests/test_reminders.py`.

Steps that need API keys (Gemini, Meta) wait for the account owner.

## Working rules

- Code follows `docs/DESIGN.md` for the interface and deep-module design for the backend: each package has one small entry point and keeps its details inside.
- Never commit `.env`, real statements or real SMS. Put private files in `data/private/`, which git ignores.
