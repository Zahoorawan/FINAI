"""Render ledger events as bank and wallet SMS alerts.

The formats follow the shapes of Pakistani alerts (HBL, Meezan, UBL, MCB,
Allied, Alfalah, JazzCash, Easypaisa, SadaPay, NayaPay) with variation in
amount style (PKR 2,450.00 / Rs.2450), date style (05-Dec-26, 05/12/2026,
2026-12-05, Dec 5, 2026), word order and whether a balance or date is given.
Every text is invented; no real customer data is used.

    renderer = SmsRenderer(persona, seed=7)
    texts = [renderer.render(e) for e in events]   # None for cash events
"""

import random
from datetime import date
from decimal import Decimal

from pakledger.generator import Event
from pakledger.personas import Persona

_DATE_FORMATS = ["%d-%b-%y", "%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "MDY"]

# Bank templates by kind. Fields: {bank} {acct} {amt} {date} {time} {payee} {bal}.
_BANK = {
    "card": [
        "Dear Customer, {amt} has been debited from your {bank} A/C **{l4} for POS purchase at {payee} on {date} {time}.{bal}",
        "{bank}: Your A/C 01xx{l4} has been debited by {amt} on {date} for purchase at {payee}.{bal}",
        "{bank}: {amt} spent on Debit Card ending {l4} at {payee} on {date} {time}.{bal}",
        "Your {bank} Debit Card ending in {l4} was charged {amt} at {payee} on {date}.{bal}",
        "{bank} Alert: Purchase of {amt} at {payee} using card ***{l4} on {date} at {time}.{bal}",
    ],
    "atm": [
        "{bank}: Cash withdrawal of {amt} from ATM at {payee} on {date} {time} from A/C ...{l4}.{bal}",
        "Dear Customer, {amt} withdrawn from your {bank} A/C **{l4} at ATM {payee} on {date}.{bal}",
        "{bank}: ATM cash withdrawal {amt} on {date} {time}, card ending {l4}.{bal}",
    ],
    "transfer_out": [
        "{bank}: Your A/C 01xx{l4} has been debited by {amt} on {date} for {rail} transfer to {payee}.{bal}",
        "Dear Customer, funds transfer of {amt} to {payee} from your {bank} A/C **{l4} on {date} {time}.{bal}",
        "{bank}: {amt} transferred to {payee} from A/C ...{l4} via {rail} on {date}.{bal}",
        "{bank}: You have sent {amt} to {payee} via {rail} on {date} {time} from A/C xx{l4}.{bal}",
    ],
    "bill": [
        "{bank}: Bill payment of {amt} for {payee} bill has been made from A/C **{l4} on {date}.{bal}",
        "Dear Customer, {amt} has been debited from your {bank} A/C xx{l4} for {payee} bill payment on {date}.{bal}",
        "{bank}: {payee} bill paid {amt} on {date} {time} from A/C ...{l4}.{bal}",
    ],
    "fee": [
        "{bank}: {amt} has been debited from A/C **{l4} on {date} as SMS alert charges.{bal}",
        "Dear Customer, your {bank} A/C xx{l4} has been debited with {amt} on {date} for service charges.{bal}",
    ],
    "credit": [
        "{bank}: Your account XX{l4} has been credited with {amt} on {date}. {payee}.{bal}",
        "Dear Customer, {amt} has been credited to your {bank} A/C **{l4} from {payee} on {date} {time}.{bal}",
        "{bank}: You have received {amt} from {payee} in A/C ...{l4} on {date}.{bal}",
        "{bank}: Funds of {amt} deposited in your A/C 01xx{l4} on {date} ({payee}).{bal}",
    ],
}

_WALLET = {
    "pay": [
        "{wallet}: Your payment of {amt} to {payee} has been made successfully on {date}. Trx ID {ref}.{bal}",
        "You have paid {amt} to {payee} from your {wallet} account on {date} at {time}. TID: {ref}.{bal}",
        "{wallet}: Payment of {amt} at {payee} on {date} {time}. Ref {ref}.{bal}",
    ],
    "bill": [
        "{wallet}: Your payment of {amt} for {payee} bill has been made successfully on {date}. Trx ID {ref}.{bal}",
        "You have successfully paid {amt} for {payee} bill via {wallet} on {date} {time}. TID {ref}.{bal}",
    ],
    "send": [
        "{wallet}: You have successfully sent {amt} to {payee} 03{msisdn} on {date} at {time}. TID: {ref}. Fee Rs 0.00.{bal}",
        "You have sent {amt} to {payee} from your {wallet} account on {date}. Trx ID {ref}.{bal}",
        "{wallet}: {amt} transferred to {payee} on {date} {time}. Ref# {ref}.{bal}",
    ],
    "receive": [
        "You have received {amt} from {payee} 03{msisdn} on {date} {time} in your {wallet} account. TID {ref}.{bal}",
        "{wallet}: {amt} received from {payee} on {date}. Trx ID {ref}.{bal}",
        "{wallet}: Your account has been credited with {amt} from {payee} on {date} {time}. Ref {ref}.{bal}",
    ],
}


class SmsRenderer:
    def __init__(self, persona: Persona, seed: int = 7, opening: dict[str, Decimal] | None = None) -> None:
        self.p = persona
        self.rng = random.Random(f"sms:{persona.key}:{seed}")
        self.balance = dict(opening or {"bank": Decimal("85000.00"), "wallet": Decimal("6500.00")})

    def render(self, e: Event) -> str | None:
        if e.account not in ("bank", "wallet"):
            return None
        sign = 1 if e.direction == "credit" else -1
        self.balance[e.account] += sign * e.amount
        r = self.rng
        fields = {
            "bank": self._bank_name(),
            "wallet": self.p.wallet,
            "l4": self.p.bank_last4 if e.account == "bank" else self.p.wallet_last4,
            "amt": self._money(e.amount),
            "date": self._date(e.txn_date),
            "time": f"{e.txn_time:%H:%M}" if e.txn_time else "",
            "payee": self._payee(e),
            "bal": self._balance(e.account),
            "ref": str(r.randint(10**9, 10**12 - 1)),
            "msisdn": f"{r.randint(0, 49):02d}****{r.randint(100, 999)}",
            "rail": "Raast" if e.channel == "raast" else r.choice(["IBFT", "IBFT", "Raast"]),
        }
        template = r.choice(self._templates(e))
        if r.random() < 0.08:  # some alerts carry no date; FinAI then uses the day it was received
            template = template.replace(" on {date} at {time}", "").replace(" on {date} {time}", "").replace(" on {date}", "")
        return " ".join(template.format(**fields).split())

    # ---- choices -----------------------------------------------------------------------

    def _templates(self, e: Event) -> list[str]:
        if e.account == "wallet":
            if e.direction == "credit":
                return _WALLET["receive"]
            if e.channel == "bill":
                return _WALLET["bill"]
            if e.category in ("family", "transfer_own") or e.description.startswith("Money sent"):
                return _WALLET["send"]
            return _WALLET["pay"]
        if e.direction == "credit":
            return _BANK["credit"]
        kind = {"card": "card", "atm": "atm", "bill": "bill", "ibft": "transfer_out", "raast": "transfer_out"}.get(e.channel)
        return _BANK[kind or "fee"]

    def _bank_name(self) -> str:
        short = {"Meezan Bank": ["Meezan Bank", "Meezan"], "HBL": ["HBL"], "UBL": ["UBL"], "MCB": ["MCB"]}
        return self.rng.choice(short.get(self.p.bank, [self.p.bank]))

    def _payee(self, e: Event) -> str:
        payee = e.payee or e.description
        if e.category == "salary" and self.rng.random() < 0.6:
            return f"Salary {payee}"
        return payee

    def _money(self, amount: Decimal) -> str:
        r = self.rng
        whole = amount == amount.to_integral_value()
        style = r.choice(["PKR {:,.2f}", "Rs. {:,.2f}", "Rs {:,.2f}", "PKR {:,.0f}" if whole else "PKR {:,.2f}",
                          "Rs.{:,.0f}" if whole else "Rs.{:,.2f}", "Rs {:.2f}"])
        return style.format(amount)

    def _date(self, d: date) -> str:
        fmt = self.rng.choice(_DATE_FORMATS)
        if fmt == "MDY":
            return f"{d:%b} {d.day}, {d.year}"
        return d.strftime(fmt)

    def _balance(self, account: str) -> str:
        value = self.balance[account]
        if value < 0 or self.rng.random() < 0.2:
            return ""
        return " " + self.rng.choice(["Avl Bal PKR {:,.2f}", "Bal: Rs. {:,.2f}", "Available balance PKR {:,.2f}",
                                      "Your new balance is Rs {:,.2f}"]).format(value)
