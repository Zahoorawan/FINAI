# 12. WhatsApp: the Cloud API, linked by code, the same assistant behind it

Date: 2026-12-07. Status: accepted.

## Context

Milestone 8 brings FinAI to WhatsApp, where people in Pakistan already get their bank and wallet
SMS forwarded, send voice notes and keep statements. It should answer questions, save forwarded
SMS and statements, and send a few useful alerts, without a second implementation of the
assistant and without weakening its rules: tools scoped to one user, nothing saved without the
user's yes, notes treated as data. It must run on the student's laptop for free.

## Decision

- **Meta's WhatsApp Cloud API, called directly.** `finai.channels.whatsapp` talks to the Graph API
  (`/{version}/{phone-number-id}/messages`, version in `FINAI_WA_GRAPH_VERSION`, v26.0 by default)
  with httpx; no SDK, no third-party gateway. Meta's test number and five test recipients are free.
- **Webhook security.** `POST /api/whatsapp/webhook` checks `X-Hub-Signature-256` (HMAC-SHA256 of the
  raw body with the app secret) before reading anything, and refuses when it is missing or wrong;
  without an app secret the endpoint is off. `GET` answers Meta's verify handshake only with the
  configured verify token. The answer is 200 at once and the messages are handled in the
  background; each message id is stored (`whatsapp_messages`) so Meta's redeliveries are handled
  once.
- **Linking by a short code.** Settings shows a 6-digit code (10 minutes, one use, stored hashed);
  the user sends `link 123456` from their phone, which proves they hold both the FinAI login and the
  number. Five wrong codes from a number in an hour block it for that hour. A number links to one
  account; "unlink" (in WhatsApp or Settings) removes it. Unlinked numbers only get the how-to-link
  reply.
- **One assistant.** Text goes to `finai.agent` with `channel="whatsapp"`, which adds plain-text rules
  (no tables, short); replies are converted from Markdown (`**bold**` to `*bold*`, tables to lines).
  Each linked user has one "WhatsApp chat" conversation, visible in the web Assistant. A proposed
  change is sent as an interactive message with Confirm and Cancel reply buttons whose ids carry
  the pending action; the button runs the same `Assistant.resolve`, and a second press only says it
  was already handled.
- **Imports reuse the existing flow.** A text that the SMS classifier reads as a bank or wallet
  transaction becomes an `Imports.preview_sms` batch; a PDF or CSV document becomes
  `Imports.preview_statement`. The preview lists the rows (duplicates marked) with Save and Discard
  buttons; Save is `Imports.commit`. Photos are not read yet.
- **Voice notes** are downloaded from Meta and transcribed by Gemini (the assistant's model, audio
  input), echoed back ("You said: ...") and answered like text.
- **Alerts and the 24-hour window.** WhatsApp allows free-form messages only within 24 hours of the
  user's last message; outside it, only pre-approved templates. Users opt in on Settings; every hour
  the API looks for a budget likely over, a bill due tomorrow and unusual activity, and sends each
  once (keys in `whatsapp_links.alerts_sent`): as text inside the window, as the template named in
  `FINAI_WA_ALERT_TEMPLATE` outside it, or not at all until the user writes again. Templates need
  Meta's approval (a utility template with one body variable), which the account owner applies for.
- **A free public address.** Meta needs public HTTPS. `tunnel.ps1` starts a Cloudflare quick tunnel
  (no account; installs `cloudflared` with winget if missing) and prints the callback URL. The
  address changes on every start, which is fine for a demo; a named tunnel or a server is needed
  for anything longer-lived.

## Consequences

- Tested without Meta: signed fake webhooks and a fake Graph API cover verification, signatures,
  redelivery, linking, questions, buttons, forwarded SMS, statements, voice notes, unlinked numbers
  and alerts (`tests/test_whatsapp.py`). The live check is logged in `docs/results/whatsapp.md`.
- The access token from Meta's API Setup page expires in 24 hours; a system-user token is needed
  for longer runs. Tokens and secrets live only in `backend/.env`.
- Background handling runs in the API process; a burst of messages is handled one webhook at a
  time. A queue would be the next step for real traffic.
