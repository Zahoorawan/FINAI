# WhatsApp channel: results

Milestone 8. Design in `docs/adr/0012-whatsapp-channel.md`.

## Automated tests (no Meta account needed)

`backend/tests/test_whatsapp.py` posts webhook payloads signed with a test app secret, in the shape
Meta sends them, and records outgoing messages on a fake Graph API. The assistant runs on a scripted
model, and the voice-note transcriber is a stub.

| Area | What is checked |
|---|---|
| Verify handshake | the right token returns the challenge; a wrong one gets 403 |
| Signature | a missing or wrong `X-Hub-Signature-256` gets 401 and nothing is handled; no app secret gets 503 |
| Redelivery | the same message id twice gets one reply |
| Unlinked number | gets the how-to-link reply and nothing else |
| Linking | `link 123456` links the right account; expired, reused and wrong codes fail; five wrong tries lock the number for an hour |
| Unlink | "unlink" in WhatsApp and Disconnect in Settings both remove the link |
| Questions | text goes to the shared assistant; the reply is plain WhatsApp text; the chat shows in the web history |
| Confirm button | a proposed change arrives with Confirm and Cancel; Confirm saves it once; a second press says it was already handled |
| Forwarded SMS | a bank SMS becomes a preview with Save and Discard; Save commits through Imports; Discard leaves the ledger alone |
| Foreign buttons | buttons for another user's action or import do nothing |
| Voice note | transcribed, echoed, answered |
| Files | a PDF statement becomes a preview; an image gets "not supported" |
| Alerts | only opted-in, linked users; text inside the 24-hour window, the template outside it, nothing without one; each alert once |

Result on 2026-12-07: all 20 pass (full suite in the commit message).

## Live test log

Filled in after the Meta app credentials are in `backend/.env` and the tunnel is running.

| Step | Expected | Result |
|---|---|---|
| Webhook "Verify and save" in Meta | verified | not yet run |
| Message from an unlinked phone | how-to-link reply | not yet run |
| `link` + code from Settings | "Linked" reply, Settings shows the number | not yet run |
| A question ("how much did I spend on food this month?") | short plain answer | not yet run |
| "I spent 500 on petrol cash" | Confirm/Cancel; Confirm saves it | not yet run |
| A forwarded bank SMS | preview, Save commits | not yet run |
| A voice note | "You said: ..." and an answer | not yet run |
| A PDF statement | preview, Save commits | not yet run |
| "unlink" | unlinked reply, Settings updates | not yet run |
