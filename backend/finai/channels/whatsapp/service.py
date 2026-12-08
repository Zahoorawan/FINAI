"""The WhatsApp channel's behaviour: linking a number, and answering what a linked user sends.

- "link 123456" links the sender's number to the FinAI account that showed that code.
- Text goes to the same assistant as the web chat (`finai.agent`), in its own "WhatsApp chat"
  conversation; a proposed change comes back as a message with Confirm and Cancel buttons.
- Forwarded bank or wallet SMS, and PDF or CSV statements, go through `Imports`: a preview with
  Save and Discard buttons, committed only on Save.
- A voice note is transcribed by Gemini and then answered like text.
- Opted-in alerts (budget likely over, bill due tomorrow, unusual activity) go out inside the
  24-hour customer-service window, or as an approved template when one is configured.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from finai.agent import AssistantError, Toolbox, assistant
from finai.agent.tools import rs
from finai.coaching import coach, last_week
from finai.channels.whatsapp.cloud import NOT_ALLOWED, OUTSIDE_WINDOW, Cloud, Inbound, WhatsAppError
from finai.ingestion.service import ImportClosed, Imports
from finai.ingestion.sms.parser import read_sms, split_messages
from finai.ledger import Ledger, NotFound
from finai.models import Conversation, ImportBatch, PendingAction, Reminder, User, WhatsAppLink, WhatsAppMessage

log = logging.getLogger("finai.whatsapp")

CODE_MINUTES = 10
WINDOW = timedelta(hours=24)
MAX_LINK_TRIES = 5  # wrong codes from one number per hour
LINK = re.compile(r"^\s*link\s+(\d{6})\s*$", re.I)
HOW_TO_LINK = ("Salam! This number is not linked to a FinAI account yet. Open FinAI, go to Settings, press "
               "\"Connect WhatsApp\" and send the message it shows (like: link 123456).")
SUPPORTED = ("I can answer questions, read forwarded bank or wallet SMS, voice notes, and PDF or CSV statements. "
             "Photos and other files are not supported yet.")
SORRY = "Sorry, something went wrong on my side. Please try again in a minute."

Transcriber = Callable[[bytes, str], str]


def send_error_text(exc: WhatsAppError) -> str:
    """What the user should know when WhatsApp refuses a reply."""
    if exc.code == NOT_ALLOWED:
        return ("WhatsApp refused FinAI's reply: this number is not on the test recipient list of the Meta app. "
                "Add it in Meta: WhatsApp > API Setup > To > Manage phone number list.")
    if exc.code == OUTSIDE_WINDOW:
        return "WhatsApp refused FinAI's reply: more than 24 hours since this number last wrote to FinAI."
    return f"WhatsApp refused FinAI's last reply ({exc})."


def _now() -> datetime:
    return datetime.now(UTC)


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _who(user: User) -> str:
    """An account as its owner recognises it: name and e-mail, the e-mail partly hidden."""
    name, _, domain = user.email.partition("@")
    email = f"{name[:2]}***@{domain}" if domain else user.email
    return f"{user.full_name}, {email}" if user.full_name else email


def masked(wa_id: str | None) -> str | None:
    if not wa_id:
        return None
    return f"+{wa_id[:2]} ••• {wa_id[-4:]}" if len(wa_id) > 6 else f"+{wa_id}"


def plain(text: str) -> str:
    """Assistant Markdown as WhatsApp text: *bold*, no headings or tables."""
    out = []
    for line in (text or "").splitlines():
        s = line.strip()
        if re.fullmatch(r"\|?[\s:|-]+\|?", s) and "-" in s:  # a table's separator row
            continue
        if s.startswith("|") and s.endswith("|"):
            s = " · ".join(c.strip() for c in s.strip("|").split("|"))
        s = re.sub(r"^#{1,6}\s*", "", s)
        s = re.sub(r"\*\*(.+?)\*\*", r"*\1*", s)
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        out.append(s)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


# ---- linking, for the Settings page ---------------------------------------------------------------

def link_row(session: Session, user_id: uuid.UUID, create: bool = False) -> WhatsAppLink | None:
    row = session.scalar(select(WhatsAppLink).where(WhatsAppLink.user_id == user_id))
    if row is None and create:
        row = WhatsAppLink(user_id=user_id, alerts=False, alerts_sent=[])
        session.add(row)
        session.flush()
    return row


def new_code(session: Session, user_id: uuid.UUID) -> tuple[str, datetime]:
    """A fresh 6-digit code, valid for 10 minutes. Only its hash is stored."""
    row = link_row(session, user_id, create=True)
    code = f"{secrets.randbelow(1_000_000):06d}"
    row.code_hash, row.code_expires_at = _hash(code), _now() + timedelta(minutes=CODE_MINUTES)
    session.commit()
    return code, row.code_expires_at


def unlink(session: Session, user_id: uuid.UUID) -> None:
    row = link_row(session, user_id)
    if row:
        row.wa_id = row.profile_name = row.linked_at = row.last_inbound_at = None
        row.code_hash = row.code_expires_at = None
        row.conversation_id = row.last_send_error = None
        session.commit()


def set_alerts(session: Session, user_id: uuid.UUID, enabled: bool) -> None:
    row = link_row(session, user_id, create=True)
    row.alerts = enabled
    session.commit()


# ---- one incoming message ---------------------------------------------------------------------------

class Channel:
    def __init__(self, session: Session, cloud: Cloud, llm, transcribe: Transcriber | None,
                 today: date | None = None) -> None:
        self._s = session
        self._cloud = cloud
        self._llm = llm
        self._transcribe = transcribe
        self._today = today

    @property
    def today(self) -> date:
        return self._today or date.today()

    def handle(self, msg: Inbound) -> None:
        if not self._first_time(msg):
            return  # Meta redelivered it; it was handled already
        try:
            self._cloud.mark_read(msg.id)
        except WhatsAppError:
            pass
        try:
            self._handle(msg)
        except Exception:  # noqa: BLE001 - the user must hear back, whatever broke
            log.exception("whatsapp message failed")
            self._s.rollback()
            self._reply(msg.wa_id, SORRY)

    def _first_time(self, msg: Inbound) -> bool:
        try:
            self._s.add(WhatsAppMessage(wa_message_id=msg.id, wa_id=msg.wa_id, kind=msg.kind))
            self._s.commit()
            return True
        except IntegrityError:
            self._s.rollback()
            return False

    def _reply(self, to: str, text: str) -> None:
        self._send(to, lambda: self._cloud.send_text(to, text))

    def _buttons(self, to: str, text: str, buttons: list[tuple[str, str]]) -> None:
        self._send(to, lambda: self._cloud.send_buttons(to, text, buttons))

    def _send(self, to: str, send: Callable[[], None]) -> None:
        """Send, and keep on the number's link why WhatsApp refused it, so Settings can say so."""
        try:
            send()
            error = None
        except WhatsAppError as exc:
            log.warning("whatsapp send to a number failed: %s", exc)
            error = send_error_text(exc)
        query = update(WhatsAppLink).where(WhatsAppLink.wa_id == to)
        if error is None:
            query = query.where(WhatsAppLink.last_send_error.isnot(None))
        self._s.execute(query.values(last_send_error=error))
        self._s.commit()

    def _handle(self, msg: Inbound) -> None:
        text = (msg.text or "").strip()
        code = LINK.match(text) if msg.kind == "text" else None
        if code:
            self._link(msg, code.group(1))
            return
        link = self._s.scalar(select(WhatsAppLink).where(WhatsAppLink.wa_id == msg.wa_id))
        if link is None:
            self._reply(msg.wa_id, HOW_TO_LINK)
            return
        link.last_inbound_at = _now()  # the 24-hour window starts again
        self._s.commit()
        user = self._s.get(User, link.user_id)
        if msg.kind == "text" and text.lower() in ("unlink", "disconnect"):
            unlink(self._s, user.id)
            self._reply(msg.wa_id, "Done: this number is no longer linked to FinAI. You can link it again from Settings.")
        elif msg.kind == "button":
            self._button(msg, link, user)
        elif msg.kind == "text":
            if not self._maybe_sms(msg, user, text):
                self._ask(msg, link, user, text)
        elif msg.kind == "audio":
            self._voice_note(msg, link, user)
        elif msg.kind == "document":
            self._document(msg, user)
        else:
            self._reply(msg.wa_id, SUPPORTED)

    # -- linking

    def _link(self, msg: Inbound, code: str) -> None:
        hour_ago = _now() - timedelta(hours=1)
        tries = self._s.scalar(select(func.count(WhatsAppMessage.id)).where(
            WhatsAppMessage.wa_id == msg.wa_id, WhatsAppMessage.kind == "link-failed",
            WhatsAppMessage.created_at >= hour_ago))
        if tries >= MAX_LINK_TRIES:
            self._reply(msg.wa_id, "Too many wrong codes. Wait an hour, then get a new code in FinAI's Settings.")
            return
        row = self._s.scalar(select(WhatsAppLink).where(WhatsAppLink.code_hash == _hash(code),
                                                        WhatsAppLink.code_expires_at > _now()))
        if row is None:
            self._s.add(WhatsAppMessage(wa_message_id=f"link-failed:{uuid.uuid4()}", wa_id=msg.wa_id,
                                        kind="link-failed"))
            self._s.commit()
            self._reply(msg.wa_id, "That code is wrong or has expired. Get a new one in FinAI: Settings, "
                                   "Connect WhatsApp.")
            return
        # A number belongs to one account: linking it here moves it, in the same transaction.
        before = []
        for other in self._s.scalars(select(WhatsAppLink).where(WhatsAppLink.wa_id == msg.wa_id,
                                                                WhatsAppLink.id != row.id)):
            before.append(self._s.get(User, other.user_id))
            other.wa_id = other.linked_at = other.conversation_id = other.last_inbound_at = None
            other.profile_name = other.last_send_error = None
        self._s.flush()
        row.wa_id, row.profile_name, row.linked_at = msg.wa_id, msg.name, _now()
        row.last_inbound_at, row.code_hash, row.code_expires_at = _now(), None, None
        self._s.commit()
        user = self._s.get(User, row.user_id)
        first = (user.full_name or "").split(" ")[0] or "there"
        moved = "".join(f" It is no longer linked to {_who(u)}." for u in before if u is not None)
        self._reply(msg.wa_id, f"Linked! Hi {first}, this number is now connected to your FinAI account "
                               f"({_who(user)}).{moved}\n"
                               "Ask me things like \"How much did I spend on groceries last month?\", forward a "
                               "bank SMS to save it, or send a voice note. Send \"unlink\" to disconnect.")

    # -- the assistant

    def _ask(self, msg: Inbound, link: WhatsAppLink, user: User, text: str) -> None:
        bot = assistant(self._s, user, self._llm, self._today, channel="whatsapp")
        try:
            events = list(bot.send(text, link.conversation_id))
        except AssistantError:  # the chat was deleted in the app: start a new one
            link.conversation_id = None
            events = list(bot.send(text, None))
        reply, cards, error = "", [], None
        for e in events:
            if e["type"] == "conversation":
                cid = uuid.UUID(e["id"])
                if link.conversation_id != cid:
                    link.conversation_id = cid
                    convo = self._s.get(Conversation, cid)
                    if convo is not None:
                        convo.title = "WhatsApp chat"
            elif e["type"] == "text":
                reply += e["delta"]
            elif e["type"] == "confirm":
                cards.append(e["action"])
            elif e["type"] == "error":
                error = e["message"]
        self._s.commit()
        if reply.strip():
            self._reply(msg.wa_id, plain(reply))
        elif error:
            self._reply(msg.wa_id, error)
        for card in cards:
            self._buttons(msg.wa_id, f"{plain(card['summary'])}\n\nSave this?",
                          [(f"act:{card['id']}:y", "Confirm"), (f"act:{card['id']}:n", "Cancel")])

    def _button(self, msg: Inbound, link: WhatsAppLink, user: User) -> None:
        kind, _, rest = (msg.button_id or "").partition(":")
        ident, _, answer = rest.partition(":")
        try:
            target = uuid.UUID(ident)
        except ValueError:
            self._reply(msg.wa_id, "That button has expired. Ask me again.")
            return
        accept = answer == "y"
        if kind == "act":
            earlier = self._s.get(PendingAction, target)
            if earlier is not None and earlier.user_id == user.id and earlier.status != "pending":
                self._reply(msg.wa_id, "That was already handled.")
                return
            try:
                view = assistant(self._s, user, self._llm, self._today, channel="whatsapp").resolve(target, accept)
            except AssistantError:
                self._reply(msg.wa_id, "I could not find that change. Ask me again.")
                return
            text = {"done": f"Saved: {plain(view['summary'])}", "cancelled": "Cancelled. Nothing was saved.",
                    "failed": f"Could not save that: {view.get('error') or 'unknown error'}"}.get(view["status"],
                                                                                              "That was already handled.")
            self._reply(msg.wa_id, text)
        elif kind == "imp":
            self._import_answer(msg, user, target, accept)
        elif kind == "rem":
            self._reminder_answer(msg, user, target, answer)
        else:
            self._reply(msg.wa_id, "That button has expired. Ask me again.")

    def _reminder_answer(self, msg: Inbound, user: User, reminder_id: uuid.UUID, answer: str) -> None:
        """Done or Snooze 1 hour, pressed under a reminder."""
        from finai.reminders import ReminderError, reminders, snooze_choices, when_text

        store = reminders(self._s, user.id)
        try:
            if answer == "s":
                v = store.snooze(reminder_id, snooze_choices()["hour"])
                text = f"Snoozed: I will remind you again {when_text(v.when)}."
            else:
                v = store.done(reminder_id)
                text = (f"Done: {v.reminder.text}." if v.state == "done" else
                        f"Done for now. Next reminder {when_text(v.when)}.")
        except LookupError:
            text = "That reminder was deleted."
        except ReminderError as exc:
            text = str(exc) + "."
        self._s.commit()
        self._reply(msg.wa_id, text)

    def _voice_note(self, msg: Inbound, link: WhatsAppLink, user: User) -> None:
        if self._transcribe is None:
            self._reply(msg.wa_id, "Voice notes need the assistant (Gemini) to be set up. Please type instead.")
            return
        data, mime = self._cloud.media(msg.media_id)
        heard = (self._transcribe(data, msg.mime or mime) or "").strip()
        if not heard:
            self._reply(msg.wa_id, "I could not make out that voice note. Could you say it again, or type it?")
            return
        self._reply(msg.wa_id, f"You said: “{heard}”")
        self._ask(msg, link, user, heard)

    # -- imports: forwarded SMS and statements

    def _imports(self, user: User) -> Imports:
        return Imports(self._s, Ledger(self._s, user.id), user.id)

    def _maybe_sms(self, msg: Inbound, user: User, text: str) -> bool:
        """A forwarded bank or wallet SMS (one or several) becomes an import preview."""
        if not any(read_sms(m, self.today).txn for m in split_messages(text)):
            return False
        batch = self._imports(user).preview_sms(text, self.today)
        self._s.commit()
        self._preview(msg, batch, "message")
        return True

    def _document(self, msg: Inbound, user: User) -> None:
        name = msg.filename or "statement"
        mime = (msg.mime or "").lower()
        if "pdf" in mime and not name.lower().endswith(".pdf"):
            name += ".pdf"
        elif ("csv" in mime or "comma-separated" in mime) and not name.lower().endswith(".csv"):
            name += ".csv"
        if not name.lower().endswith((".pdf", ".csv")):
            self._reply(msg.wa_id, SUPPORTED)
            return
        data, _ = self._cloud.media(msg.media_id)
        try:
            batch = self._imports(user).preview_statement(name, data, None)
        except Exception:  # noqa: BLE001 - an unreadable file is the user's news, not a crash
            self._s.rollback()
            log.info("whatsapp statement not readable", exc_info=True)
            self._reply(msg.wa_id, "I could not read that statement. Make sure it is the PDF or CSV your bank or "
                                   "wallet gave you, or upload it in the FinAI app.")
            return
        self._s.commit()
        self._preview(msg, batch, "statement")

    def _preview(self, msg: Inbound, batch: ImportBatch, what: str) -> None:
        rows = batch.rows
        fresh = [r for r in rows if not r["duplicate"]]
        if not rows:
            self._imports_user_discard(batch)
            self._reply(msg.wa_id, f"I could not find any transactions in that {what}.")
            return
        if not fresh:
            self._imports_user_discard(batch)
            self._reply(msg.wa_id, f"Everything in that {what} is already in FinAI. Nothing to add.")
            return
        lines = []
        for r in rows[:8]:
            t = r["txn"]
            when = date.fromisoformat(t["txn_date"]).strftime("%d %b")
            sign = "in" if t["direction"] == "credit" else "out"
            name = t.get("merchant_raw") or t.get("note") or t.get("institution") or "?"
            category = (r.get("category_slug") or "other").replace("_", " ")
            dup = " (already saved, skipped)" if r["duplicate"] else ""
            lines.append(f"- {when}: {rs(Decimal(str(t['amount'])))} {sign}, {name} ({category}){dup}")
        if len(rows) > 8:
            lines.append(f"...and {len(rows) - 8} more")
        n = len(fresh)
        head = f"Found {n} new transaction{'s' if n != 1 else ''} in that {what}:"
        warnings = (batch.summary or {}).get("warnings") or []
        tail = f"\n\nNote: {warnings[0]}" if warnings else ""
        self._buttons(msg.wa_id, f"{head}\n" + "\n".join(lines) + tail + "\n\nSave them?",
                      [(f"imp:{batch.id}:y", "Save"), (f"imp:{batch.id}:n", "Discard")])

    def _imports_user_discard(self, batch: ImportBatch) -> None:
        batch.status = "discarded"
        self._s.commit()

    def _import_answer(self, msg: Inbound, user: User, batch_id: uuid.UUID, accept: bool) -> None:
        imports = self._imports(user)
        try:
            if accept:
                created, duplicates = imports.commit(batch_id, [])
                self._s.commit()
                extra = f" ({duplicates} already there, skipped)" if duplicates else ""
                self._reply(msg.wa_id, f"Saved {created} transaction{'s' if created != 1 else ''} to FinAI{extra}.")
            else:
                imports.discard(batch_id)
                self._s.commit()
                self._reply(msg.wa_id, "Discarded. Nothing was saved.")
        except ImportClosed:
            self._reply(msg.wa_id, "That was already handled.")
        except NotFound:
            self._reply(msg.wa_id, "I could not find that import. Send it again.")


# ---- proactive alerts -----------------------------------------------------------------------------

def _alert_items(session: Session, user: User, today: date) -> list[tuple[str, str]]:
    """(key, line) for each thing worth a message today; the key stops it being sent twice."""
    box = Toolbox(session, user.id, today)
    items: list[tuple[str, str]] = []
    for b in box.run("budget_status", {}).get("budgets", []):
        if b["state"] in ("likely over", "over"):
            verb = "is over" if b["state"] == "over" else "is likely to go over"
            items.append((f"budget:{b['category']}:{today:%Y-%m}:{b['state']}",
                          f"- Your {b['category']} budget {verb} ({rs(b['spent'])} of {rs(b['limit'])})."))
    tomorrow = (today + timedelta(days=1)).isoformat()
    for bill in box.run("recurring_bills", {}).get("bills", []):
        if bill["next_due"] == tomorrow and bill["direction"] == "out":
            items.append((f"bill:{bill['name']}:{bill['next_due']}",
                          f"- {bill['name']} ({rs(bill['amount'])}) is due tomorrow."))
    for a in box.run("unusual_activity", {}).get("alerts", [])[:3]:
        t = a["transaction"]
        items.append((f"unusual:{t['date']}:{t['amount']}:{t['description']}",
                      f"- Unusual: {rs(t['amount'])} at {t['description'] or 'unknown'} on {t['date']}. {a['reason']}"))
    # Coaching nudges at the moment of risk. Budget nudges are left out: the budget lines above cover them.
    for n in coach(session, user.id, today).nudges():
        if n.kind != "budget":
            items.append((n.key, f"- {n.text}"))
    return items


def _weekly_item(session: Session, user: User, today: date, sent: list[str]) -> tuple[str, str] | None:
    """Last week's three-line summary, once a week, when there was any spending to sum up."""
    start, _ = last_week(today)
    key = f"weekly:{start.isoformat()}"
    if key in sent:
        return None
    w = coach(session, user.id, today).weekly()
    if w is None or w.spent == 0:
        return None
    return key, w.text()


def send_alerts(session: Session, cloud: Cloud, template: str | None = None, language: str = "en",
                today: date | None = None, now: datetime | None = None) -> int:
    """Message every opted-in, linked user about new alerts. Returns how many users were messaged.

    Free-form text is allowed only within 24 hours of the user's last message to us; outside it,
    WhatsApp requires an approved template, so without one the alert waits for the next window."""
    today, now = today or date.today(), now or _now()
    sent = 0
    for link in session.scalars(select(WhatsAppLink).where(WhatsAppLink.alerts.is_(True),
                                                           WhatsAppLink.wa_id.is_not(None))):
        user = session.get(User, link.user_id)
        items = [(k, line) for k, line in _alert_items(session, user, today) if k not in (link.alerts_sent or [])]
        weekly = _weekly_item(session, user, today, link.alerts_sent or [])
        if not items and not weekly:
            continue
        inside = link.last_inbound_at is not None and now - link.last_inbound_at < WINDOW
        done: list[str] = []
        try:
            if inside:
                if items:
                    cloud.send_text(link.wa_id, "FinAI alert\n" + "\n".join(line for _, line in items[:6]))
                    done += [k for k, _ in items]
                if weekly:
                    cloud.send_text(link.wa_id, "Your week with FinAI\n" + weekly[1])
                    done.append(weekly[0])
            elif template:
                if items:
                    summary = "; ".join(line.removeprefix("- ") for _, line in items[:3])
                    cloud.send_template(link.wa_id, template, language, [summary[:900]])
                    done += [k for k, _ in items]
                if weekly:
                    cloud.send_template(link.wa_id, template, language, [weekly[1].replace("\n", " ")[:900]])
                    done.append(weekly[0])
            else:
                continue
        except WhatsAppError as exc:
            if exc.code != OUTSIDE_WINDOW:
                log.warning("whatsapp alert failed: %s", exc)
            if not done:
                continue
        link.alerts_sent = [*(link.alerts_sent or []), *done][-200:]
        session.commit()
        sent += 1
    return sent


def send_reminders(session: Session, cloud: Cloud, template: str | None = None, language: str = "en",
                   now: datetime | None = None) -> int:
    """Send each due reminder once to its owner's linked number, with Done and Snooze buttons.

    A reminder goes out when it falls due and again only if it is snoozed or moves to its next time.
    Like alerts, free text needs the 24-hour window; outside it an approved template is used when one is
    set up, and otherwise the reminder waits (it still shows in the app). Reminders more than a day late
    are not sent, so a server that was off does not flood the user."""
    from finai.reminders import REPEAT_TEXT, ReminderView

    now = now or _now()
    when = func.coalesce(Reminder.snoozed_until, Reminder.due_at)
    rows = session.execute(
        select(Reminder, WhatsAppLink)
        .join(WhatsAppLink, WhatsAppLink.user_id == Reminder.user_id)
        .where(Reminder.done_at.is_(None), WhatsAppLink.wa_id.is_not(None), when <= now, when > now - WINDOW)
        .order_by(when)
    ).all()
    sent = 0
    for r, link in rows:
        due = r.snoozed_until or r.due_at
        if r.notified_for == due:
            continue
        label = ReminderView(r, due, "due").label
        repeat = REPEAT_TEXT[r.repeat]
        text = f"Reminder: {label}" + (f"\n(repeats {repeat})" if repeat else "")
        inside = link.last_inbound_at is not None and now - link.last_inbound_at < WINDOW
        try:
            if inside:
                cloud.send_buttons(link.wa_id, text, [(f"rem:{r.id}:d", "Done"), (f"rem:{r.id}:s", "Snooze 1 hour")])
            elif template:
                cloud.send_template(link.wa_id, template, language, [f"Reminder: {label}"[:900]])
            else:
                continue
        except WhatsAppError as exc:
            if exc.code != OUTSIDE_WINDOW:
                log.warning("whatsapp reminder failed: %s", exc)
            continue
        r.notified_for = due
        session.commit()
        sent += 1
    return sent

