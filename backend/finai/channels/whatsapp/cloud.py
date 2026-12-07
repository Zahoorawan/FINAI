"""Talking to Meta: the WhatsApp Cloud API (Graph API) for sending and media, and reading webhooks.

Nothing here logs or returns the access token or the app secret.
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Protocol

import httpx

GRAPH = "https://graph.facebook.com"
BODY_LIMIT = 4096  # a text message
BUTTON_BODY_LIMIT = 1024  # the text above reply buttons
BUTTON_TITLE_LIMIT = 20


class WhatsAppError(Exception):
    """Meta refused a call. `code` is Meta's error code when there is one (131047: outside the 24-hour window)."""

    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


OUTSIDE_WINDOW = 131047
NOT_ALLOWED = 131030  # Meta's test number may only write to the numbers on its recipient list


# ---- webhooks ---------------------------------------------------------------------------------

def signature_ok(body: bytes, header: str | None, app_secret: str | None) -> bool:
    """Meta signs every webhook body with the app secret: `X-Hub-Signature-256: sha256=<hex>`."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


@dataclass
class Inbound:
    """One message a user sent to the business number."""

    id: str
    wa_id: str  # the sender's number, digits only
    kind: str  # text, button, audio, document, image, other
    name: str | None = None
    text: str | None = None
    button_id: str | None = None
    media_id: str | None = None
    mime: str | None = None
    filename: str | None = None
    forwarded: bool = False


def parse(payload: dict) -> list[Inbound]:
    """The messages in a webhook call (delivery and read statuses are ignored)."""
    out: list[Inbound] = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            names = {c.get("wa_id"): (c.get("profile") or {}).get("name") for c in value.get("contacts") or []}
            for m in value.get("messages") or []:
                sender = str(m.get("from") or "")
                if not m.get("id") or not sender:
                    continue
                kind = m.get("type") or "other"
                msg = Inbound(m["id"], sender, kind, names.get(sender),
                              forwarded=bool((m.get("context") or {}).get("forwarded")))
                if kind == "text":
                    msg.text = (m.get("text") or {}).get("body", "")
                elif kind == "interactive":
                    reply = (m.get("interactive") or {}).get("button_reply") or {}
                    msg.kind, msg.button_id, msg.text = "button", reply.get("id"), reply.get("title")
                elif kind == "button":  # a quick-reply button on a template
                    msg.button_id, msg.text = (m.get("button") or {}).get("payload"), (m.get("button") or {}).get("text")
                elif kind in ("audio", "document", "image", "video", "sticker"):
                    media = m.get(kind) or {}
                    msg.media_id, msg.mime, msg.filename = media.get("id"), media.get("mime_type"), media.get("filename")
                    msg.text = media.get("caption")
                    if kind in ("video", "sticker"):
                        msg.kind = "other"
                else:
                    msg.kind = "other"
                out.append(msg)
    return out


# ---- sending ------------------------------------------------------------------------------------

class Cloud(Protocol):
    def send_text(self, to: str, text: str) -> None: ...
    def send_buttons(self, to: str, text: str, buttons: list[tuple[str, str]]) -> None: ...
    def send_template(self, to: str, name: str, language: str, params: list[str]) -> None: ...
    def mark_read(self, message_id: str) -> None: ...
    def media(self, media_id: str) -> tuple[bytes, str]: ...
    def display_number(self) -> str | None: ...


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


class GraphCloud:
    """The real thing: https://graph.facebook.com/{version}/{phone-number-id}/messages."""

    def __init__(self, token: str, phone_number_id: str, version: str, timeout: float = 20.0) -> None:
        self._base = f"{GRAPH}/{version}"
        self._number = phone_number_id
        self._http = httpx.Client(timeout=timeout, headers={"Authorization": f"Bearer {token}"})
        self._display: str | None = None

    def _post(self, payload: dict) -> dict:
        r = self._http.post(f"{self._base}/{self._number}/messages", json={"messaging_product": "whatsapp", **payload})
        return self._check(r)

    @staticmethod
    def _check(r: httpx.Response) -> dict:
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code >= 400:
            err = data.get("error") or {}
            raise WhatsAppError(err.get("message") or f"Meta answered {r.status_code}", err.get("code"))
        return data

    def send_text(self, to: str, text: str) -> None:
        self._post({"recipient_type": "individual", "to": to, "type": "text",
                    "text": {"preview_url": False, "body": _clip(text, BODY_LIMIT)}})

    def send_buttons(self, to: str, text: str, buttons: list[tuple[str, str]]) -> None:
        self._post({"recipient_type": "individual", "to": to, "type": "interactive", "interactive": {
            "type": "button", "body": {"text": _clip(text, BUTTON_BODY_LIMIT)},
            "action": {"buttons": [{"type": "reply", "reply": {"id": bid, "title": _clip(title, BUTTON_TITLE_LIMIT)}}
                                   for bid, title in buttons[:3]]}}})

    def send_template(self, to: str, name: str, language: str, params: list[str]) -> None:
        component = {"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}
        self._post({"to": to, "type": "template", "template": {
            "name": name, "language": {"code": language}, "components": [component] if params else []}})

    def mark_read(self, message_id: str) -> None:
        self._post({"status": "read", "message_id": message_id})

    def media(self, media_id: str) -> tuple[bytes, str]:
        meta = self._check(self._http.get(f"{self._base}/{media_id}"))
        r = self._http.get(meta["url"])
        if r.status_code >= 400:
            raise WhatsAppError(f"Could not download the file ({r.status_code})")
        return r.content, meta.get("mime_type") or r.headers.get("content-type", "")

    def display_number(self) -> str | None:
        if self._display is None:
            try:
                data = self._check(self._http.get(f"{self._base}/{self._number}",
                                                  params={"fields": "display_phone_number"}))
                self._display = data.get("display_phone_number") or ""
            except (WhatsAppError, httpx.HTTPError):
                return None
        return self._display or None


@dataclass
class FakeCloud:
    """For tests and for running without Meta: records what would be sent."""

    sent: list[dict] = field(default_factory=list)
    files: dict[str, tuple[bytes, str]] = field(default_factory=dict)
    read: list[str] = field(default_factory=list)
    outside_window: set[str] = field(default_factory=set)  # numbers whose 24-hour window is closed
    not_allowed: set[str] = field(default_factory=set)  # numbers missing from the test recipient list

    def _guard(self, to: str) -> None:
        if to in self.not_allowed:
            raise WhatsAppError("Recipient phone number not in allowed list", NOT_ALLOWED)
        if to in self.outside_window:
            raise WhatsAppError("Re-engagement message", OUTSIDE_WINDOW)

    def send_text(self, to: str, text: str) -> None:
        self._guard(to)
        self.sent.append({"to": to, "type": "text", "text": _clip(text, BODY_LIMIT)})

    def send_buttons(self, to: str, text: str, buttons: list[tuple[str, str]]) -> None:
        self._guard(to)
        self.sent.append({"to": to, "type": "buttons", "text": _clip(text, BUTTON_BODY_LIMIT), "buttons": buttons})

    def send_template(self, to: str, name: str, language: str, params: list[str]) -> None:
        self.sent.append({"to": to, "type": "template", "name": name, "params": params})

    def mark_read(self, message_id: str) -> None:
        self.read.append(message_id)

    def media(self, media_id: str) -> tuple[bytes, str]:
        if media_id not in self.files:
            raise WhatsAppError("No such media")
        return self.files[media_id]

    def display_number(self) -> str | None:
        return "+92 300 0000000"
