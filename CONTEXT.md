# FinAI glossary

Words the code and the report use with one meaning each.

- **Ledger**: every confirmed transaction of one user. Only `finai.ledger.Ledger` writes to it.
- **Transaction**: one movement of money. Amount is always positive; **direction** (`debit` = money out, `credit` = money in) gives the sign.
- **Channel**: how the money moved: card, ibft, raast, wallet, atm, bill, cash, other.
- **Account**: a bank account, wallet (JazzCash, Easypaisa, SadaPay, NayaPay), card or cash pocket. Matched by its **last4** digits.
- **Import**: one batch of pasted SMS or one uploaded statement. It is a **preview** until the user confirms it, then **committed**.
- **ParsedTxn**: a transaction read from any source, before it is in the ledger. SMS, statements, manual entry, WhatsApp and voice all produce this one shape.
- **Dedupe key**: account + date + direction + amount + occurrence number within the import. The same payment seen by SMS and in a statement gets the same key and is stored once.
- **Reconciliation**: the statement check that opening balance plus credits minus debits gives each row's balance.
- **Categorisation source**: which step chose a category: `override` (the user's own correction for that merchant), `manual` (picked when the user added the row), `merchant` (known alias), `model` (trained classifier), `keyword` (Roman Urdu / English note words), `rule` (direction and channel). Stored on each transaction with its **confidence**; below 0.65 the row counts as **unsure**.
- **Merchant / alias**: a canonical merchant (for example K-Electric) and the spellings that point to it (`kesc`, `k electric`).
- **PakLedger**: the seeded synthetic data generator that renders one true ledger as CSV, SMS and PDF, used to score every component.
- **Persona**: one synthetic person PakLedger generates (student, salaried, family, freelancer), with income pattern, accounts, city and spending tilt.
- **HIES shares**: household consumption shares by group from HIES 2024-25 that PakLedger budgets with; **calibration** is the check that generated shares match them.
- **Leave-merchants-out split**: the evaluation split where no test merchant or payee appears in training, so scores measure generalisation to new merchants.
- **Projection**: where this month's spending will end: spent so far plus the forecast for the remaining days, with an 80% **interval**. Made by `finai.forecasting.project_month`.
- **Backtest (rolling origin)**: fit on the days before an origin date, forecast the days after, repeat for several origins. Scored by MAE, RMSE, sMAPE and **MASE** (error relative to a simple reference; below 1 beats it).
- **Recurring series**: payments to the same payee at a regular interval (weekly, monthly, yearly). Has a **next due** date, an expected amount and any **price change**. Starts as `suggested`; the user can `confirm` or `dismiss` it.
- **Anomaly flag**: an unusual debit with a **reason** (duplicate, large_for_merchant, new_merchant, large_for_category, odd_hour) and a sentence for the user. `open` until the user dismisses it.
- **Budget**: a monthly limit for one expense category, or for all spending. Its **state** is `on_track`, `watch`, `likely_over` (the early warning) or `over`.
- **Pace marker**: where spending would be today to land on a budget's limit, following how that category usually spreads over the month.
- **Chance of going over**: the share of the last six months in which spending after this day of the month would take this month over the limit.
- **Goal**: a target amount by a target date. **Saved** is its starting amount plus **contributions** (typed in, or a transfer picked from the ledger).
- **Monthly surplus**: average income minus spending over the last three complete months; transfers between own accounts are neither. Goals that still need money share it equally.
- **Assistant**: the chat agent (`finai.agent`). It reads the user's data only through **tools**, each scoped to the signed-in user on the server.
- **Pending action**: a change the assistant proposed (log a transaction, set a budget, add to a goal). Shown as a **confirm card**; nothing is saved until the user confirms it.
- **FinAI-Bench**: the assistant's benchmark on PakLedger personas: factual, multi-step, write, refusal and Roman Urdu tasks.
- **Voice chat**: a live spoken conversation with the assistant (`finai.voice`), opened with **Talk**. Same tools and pending actions as the chat; a change is confirmed by a spoken yes (**answer_pending_change**) or the card's button. Its transcript is kept in the same conversation history.
- **Linked number**: a WhatsApp number tied to one FinAI account by sending `link 123456`, the code shown on Settings.
- **Customer-service window**: the 24 hours after a user's last WhatsApp message, when FinAI may write to them freely; outside it only approved templates.
- **Barge-in**: the user talking over the assistant; it stops speaking and listens.
- **What-if scenario**: a change to monthly saving (cut a category by an amount, or save an extra amount) and the completion date it gives, next to saving as now.
- **Everyday spending**: expense categories that reflect day-to-day choices (groceries, dining, transport, shopping...). Rent, utilities, mobile, education, subscriptions, fees, family transfers, charity, health and "other" are left out of behaviour patterns because they fall on fixed dates, come in lumps or are uncategorised.
- **Behaviour insight (pattern)**: a habit in everyday spending compared with the user's own normal: **payday week**, **weekend** (a weekend day against a weekday), **weekend trend** (last four weekends against the four before), **category rising / falling** (last 28 days against the 12 weeks before), **busiest day**. Each has a tone (`watch`, `good`, `info`), one sentence with its numbers and a **monthly effect** in rupees, which ranks them. Made by `finai.coaching`.
- **Payday**: the day the largest income (salary first) arrived in a month.
- **Weekly summary**: last Monday-to-Sunday week in three lines: what changed, one **win**, one thing to **watch**.
- **Nudge**: a message for right now, at the moment of risk: a budget at risk (with the amount a day that keeps it in), salary just arrived after a costly payday week, a weekend ahead when weekends cost more, two or more bills in the next three days. Each has a **key** so WhatsApp sends it once.
