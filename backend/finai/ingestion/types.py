from dataclasses import asdict, dataclass, field
from datetime import date, time
from decimal import Decimal
from typing import Literal

Direction = Literal["debit", "credit"]
Channel = Literal["card", "ibft", "raast", "wallet", "atm", "bill", "cash", "other"]


@dataclass
class ParsedTxn:
    """One transaction extracted from any source, before it reaches the ledger."""

    txn_date: date
    amount: Decimal
    direction: Direction
    channel: Channel = "other"
    txn_time: time | None = None
    merchant_raw: str | None = None
    note: str | None = None
    account_hint: str | None = None
    institution: str | None = None
    reference: str | None = None
    balance_after: Decimal | None = None
    parser: str = "manual"
    issues: list[str] = field(default_factory=list)

    def to_json(self) -> dict:
        data = asdict(self)
        data["txn_date"] = self.txn_date.isoformat()
        data["txn_time"] = self.txn_time.isoformat() if self.txn_time else None
        data["amount"] = str(self.amount)
        data["balance_after"] = str(self.balance_after) if self.balance_after is not None else None
        return data

    @classmethod
    def from_json(cls, data: dict) -> "ParsedTxn":
        return cls(
            **{
                **data,
                "txn_date": date.fromisoformat(data["txn_date"]),
                "txn_time": time.fromisoformat(data["txn_time"]) if data.get("txn_time") else None,
                "amount": Decimal(data["amount"]),
                "balance_after": Decimal(data["balance_after"]) if data.get("balance_after") else None,
                "issues": list(data.get("issues") or []),
            }
        )
