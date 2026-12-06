"""SMS reader tests. Formats are representative of Pakistani bank and wallet
alerts; every name, number and amount is made up."""

from datetime import date, time
from decimal import Decimal

import pytest

from finai.ingestion.sms import classify, read_sms, split_messages

TODAY = date(2026, 12, 6)

TRANSACTIONS = [
    (
        "Dear Customer, PKR 2,450.00 has been debited from your HBL A/C **1234 for POS purchase at "
        "IMTIAZ SUPER MARKET KARACHI on 05-Dec-26 14:32. Avl Bal PKR 45,210.55",
        dict(amount="2450.00", direction="debit", channel="card", txn_date=date(2026, 12, 5),
             txn_time=time(14, 32), account_hint="1234", balance_after="45210.55",
             institution="HBL", merchant_contains="IMTIAZ"),
    ),
    (
        "Meezan Bank: Your A/C 01xx5678 has been debited by Rs. 1,200.00 on 06/12/2026 for Raast transfer "
        "to Ali Raza. Ref# RST98123. Bal: Rs. 22,340.00",
        dict(amount="1200.00", direction="debit", channel="raast", txn_date=date(2026, 12, 6),
             account_hint="5678", reference="RST98123", balance_after="22340.00", merchant_contains="Ali Raza"),
    ),
    (
        "UBL: Your account XX9012 has been credited with PKR 85,000.00 on 01-Dec-2026. Salary ABC Pvt Ltd. "
        "Available balance PKR 101,230.00",
        dict(amount="85000.00", direction="credit", txn_date=date(2026, 12, 1), account_hint="9012",
             balance_after="101230.00", merchant_contains="Salary"),
    ),
    (
        "JazzCash: You have successfully sent Rs 1,500.00 to Ahmed Khan 0300****567 on 06-Dec-2026 at 11:45 AM. "
        "TID: 012345678901. Fee Rs 0.00. Your new balance is Rs 3,210.50",
        dict(amount="1500.00", direction="debit", channel="wallet", txn_time=time(11, 45),
             reference="012345678901", balance_after="3210.50", merchant_contains="Ahmed Khan",
             institution="JazzCash"),
    ),
    (
        "You have received Rs 2,000.00 from Usman Ali 0312****890 on 04-12-2026 18:02 in your JazzCash account. "
        "TID 019283746501. Your JazzCash balance is Rs 5,210.50",
        dict(amount="2000.00", direction="credit", txn_date=date(2026, 12, 4), merchant_contains="Usman Ali",
             balance_after="5210.50"),
    ),
    (
        "Easypaisa: Your payment of Rs. 3,456 for K-Electric bill has been made successfully on 05-12-2026. "
        "Trx ID 2938475610. Avl Bal Rs. 1,234.00",
        dict(amount="3456", direction="debit", channel="bill", merchant_contains="K-Electric",
             reference="2938475610"),
    ),
    (
        "MCB: Cash withdrawal of PKR 10,000 from ATM at F-10 Markaz Islamabad on 03-Dec-26 19:20 "
        "from A/C ...4321. Balance PKR 12,000.00",
        dict(amount="10000", direction="debit", channel="atm", account_hint="4321", balance_after="12000.00"),
    ),
    (
        "Bank Alfalah: Funds transfer of Rs.25,000.00 from A/C ***7788 to HBL A/C ***1122 (SANA KHAN) "
        "done on 02-Dec-2026. Ref No 778899.",
        dict(amount="25000.00", direction="debit", channel="ibft", account_hint="7788",
             merchant_contains="SANA KHAN", reference="778899"),
    ),
    (
        "Your Debit Card ending 4455 was charged PKR 1,450.00 at NETFLIX.COM on 01/12/2026. "
        "If not done by you call 111-000-000",
        dict(amount="1450.00", direction="debit", channel="card", account_hint="4455",
             merchant_contains="NETFLIX"),
    ),
    (
        "You paid Rs. 850 at Careem using your SadaPay card on 6 Dec 2026",
        dict(amount="850", direction="debit", channel="card", txn_date=date(2026, 12, 6),
             merchant_contains="Careem", institution="SadaPay"),
    ),
    (
        "Rs. 3,000 received from Bilal Ahmed via Raast on 06 Dec 2026 at 10:15 PM. NayaPay balance: Rs. 4,500",
        dict(amount="3000", direction="credit", channel="raast", txn_time=time(22, 15),
             merchant_contains="Bilal Ahmed", balance_after="4500"),
    ),
]

NEGATIVES = [
    ("Your OTP for online transaction of PKR 4,500 at DARAZ is 482910. Do not share it with anyone.", "otp"),
    ("Get 20% cashback on foodpanda orders with your HBL card! Offer valid till 31 Dec. T&Cs apply.", "promo"),
    ("Your transaction of Rs. 2,000 to Ahmed Khan has failed. Amount will not be deducted.", "failed"),
    ("Your transaction of PKR 1,200 at KFC has been reversed.", "failed"),
    ("Dear customer, your available balance as of 06-Dec-26 is PKR 12,345.00", "balance"),
]


@pytest.mark.parametrize(("text", "expected"), TRANSACTIONS)
def test_reads_transaction_fields(text: str, expected: dict) -> None:
    result = read_sms(text, TODAY)
    assert result.kind == "transaction"
    txn = result.txn
    assert txn is not None
    assert txn.amount == Decimal(expected["amount"])
    assert txn.direction == expected["direction"]
    for key in ("channel", "txn_date", "txn_time", "account_hint", "reference", "institution"):
        if key in expected:
            assert getattr(txn, key) == expected[key], key
    if "balance_after" in expected:
        assert txn.balance_after == Decimal(expected["balance_after"])
    if "merchant_contains" in expected:
        assert txn.merchant_raw and expected["merchant_contains"].lower() in txn.merchant_raw.lower()


@pytest.mark.parametrize(("text", "kind"), NEGATIVES)
def test_never_logs_otp_promo_failed_or_balance(text: str, kind: str) -> None:
    result = read_sms(text, TODAY)
    assert result.kind == kind
    assert result.txn is None


def test_missing_date_falls_back_to_received_day_and_says_so() -> None:
    result = read_sms("Rs. 500 load to 0345*****12 successful via Easypaisa. Trx ID 2938475611.", TODAY)
    assert result.txn is not None
    assert result.txn.txn_date == TODAY
    assert result.txn.issues


def test_split_messages_on_blank_lines() -> None:
    blob = "first line\ncontinues\n\n\nsecond\r\n\r\nthird"
    assert split_messages(blob) == ["first line continues", "second", "third"]


def test_classify_plain_chat_is_unknown() -> None:
    assert classify("Kal milte hain inshallah") == "unknown"


def test_masked_phone_number_is_not_an_account() -> None:
    result = read_sms("JazzCash: You have sent Rs 1,500.00 to Ahmed Khan 0300****567 on 06-Dec-2026.", TODAY)
    assert result.txn is not None
    assert result.txn.account_hint is None
