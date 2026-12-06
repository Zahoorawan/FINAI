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
- **Categorisation source**: which step chose a category: `override` (the user's own correction for that merchant), `merchant` (known alias), `model` (trained classifier), `keyword` (Roman Urdu / English note words), `rule` (direction and channel).
- **Merchant / alias**: a canonical merchant (for example K-Electric) and the spellings that point to it (`kesc`, `k electric`).
- **PakLedger**: the seeded synthetic data generator that renders one true ledger as CSV, SMS and PDF, used to score every component.
