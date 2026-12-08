from datetime import date
from decimal import Decimal

from pakledger.ledger import running_rows
from pakledger.render import to_csv

SMS = """HBL: PKR 2,450.00 has been debited from your A/C **1234 for POS purchase at IMTIAZ SUPER MARKET KARACHI on 05-Dec-26 14:32. Avl Bal PKR 45,210.55

Your OTP for online transaction of PKR 4,500 at DARAZ is 482910. Do not share it with anyone.

JazzCash: You have successfully sent Rs 1,500.00 to Ahmed Khan 0300****567 on 06-Dec-2026 at 11:45 AM. TID: 012345678901. Your new balance is Rs 3,210.50"""


def test_register_login_and_me(client) -> None:
    body = {"email": "a@example.com", "password": "longenough", "full_name": "Ali"}
    assert client.post("/api/auth/register", json=body).status_code == 201
    assert client.post("/api/auth/register", json=body).status_code == 409
    assert client.post("/api/auth/login", json={**body, "password": "wrongpass"}).status_code == 401
    token = client.post("/api/auth/login", json=body).json()["access_token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["full_name"] == "Ali"


def test_requires_sign_in(client) -> None:
    assert client.get("/api/transactions").status_code == 401


def test_manual_entry_and_category_correction_is_remembered(auth_client) -> None:
    account = auth_client.post("/api/accounts", json={"kind": "cash", "institution": "Cash"}).json()
    entry = {"account_id": account["id"], "txn_date": "2026-12-01", "amount": "350", "merchant_raw": "Bashir General Store"}
    first = auth_client.post("/api/transactions", json=entry).json()
    assert first["category_slug"] == "other"

    fixed = auth_client.patch(f"/api/transactions/{first['id']}", json={"category_slug": "groceries"}).json()
    assert fixed["category_slug"] == "groceries"

    second = auth_client.post("/api/transactions", json={**entry, "txn_date": "2026-12-03"}).json()
    assert second["category_slug"] == "groceries"


def test_note_keywords_in_roman_urdu(auth_client) -> None:
    account = auth_client.post("/api/accounts", json={"kind": "cash", "institution": "Cash"}).json()
    row = auth_client.post(
        "/api/transactions",
        json={"account_id": account["id"], "txn_date": "2026-12-01", "amount": "20000", "note": "ammi ko bheje"},
    ).json()
    assert row["category_slug"] == "family"


def test_sms_preview_commit_and_dedupe(auth_client) -> None:
    preview = auth_client.post("/api/imports/sms", json={"text": SMS, "received_on": "2026-12-06"}).json()
    assert len(preview["rows"]) == 2
    assert [s["kind"] for s in preview["summary"]["skipped"]] == ["otp"]
    assert preview["rows"][0]["category_slug"] == "groceries"

    result = auth_client.post(f"/api/imports/{preview['id']}/commit", json={"edits": []}).json()
    assert result == {"created": 2, "duplicates": 0}
    accounts = auth_client.get("/api/accounts").json()
    assert {a["institution"] for a in accounts} == {"HBL", "JazzCash"}

    again = auth_client.post("/api/imports/sms", json={"text": SMS, "received_on": "2026-12-06"}).json()
    assert all(r["duplicate"] for r in again["rows"])
    assert auth_client.post(f"/api/imports/{again['id']}/commit", json={"edits": []}).json()["created"] == 0
    assert auth_client.post(f"/api/imports/{again['id']}/commit", json={"edits": []}).status_code == 409


def test_statement_then_sms_for_same_payment_is_stored_once(auth_client) -> None:
    account = auth_client.post("/api/accounts", json={"kind": "bank", "institution": "HBL", "last4": "1234"}).json()
    rows = running_rows(Decimal("50000"), [(date(2026, 12, 5), "POS IMTIAZ SUPER MARKET", "2450.00", "debit")])
    preview = auth_client.post(
        "/api/imports/statement",
        files={"file": ("hbl.csv", to_csv(rows), "text/csv")},
        data={"account_id": account["id"]},
    ).json()
    assert preview["summary"]["reconciliation"]["ok"]
    auth_client.post(f"/api/imports/{preview['id']}/commit", json={"edits": []})

    sms = auth_client.post("/api/imports/sms", json={"text": SMS.split("\n\n")[0]}).json()
    assert sms["rows"][0]["duplicate"] is True


def test_month_summary_and_export(auth_client) -> None:
    preview = auth_client.post("/api/imports/sms", json={"text": SMS}).json()
    auth_client.post(f"/api/imports/{preview['id']}/commit", json={"edits": []})
    summary = auth_client.get("/api/summary/month", params={"year": 2026, "month": 12}).json()
    assert Decimal(summary["spent"]) == Decimal("3950.00")
    assert summary["categories"][0]["slug"] == "groceries"
    export = auth_client.get("/api/transactions/export.csv")
    assert export.text.count("\n") == 3


def test_users_cannot_see_each_other(auth_client, client) -> None:
    preview = auth_client.post("/api/imports/sms", json={"text": SMS}).json()
    other = client.post("/api/auth/register", json={"email": "b@example.com", "password": "longenough", "full_name": "B"}).json()
    headers = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get(f"/api/imports/{preview['id']}", headers=headers).status_code == 404


def test_delete_account_removes_data(auth_client) -> None:
    preview = auth_client.post("/api/imports/sms", json={"text": SMS}).json()
    auth_client.post(f"/api/imports/{preview['id']}/commit", json={"edits": []})
    assert auth_client.delete("/api/me").status_code == 204
    assert auth_client.get("/api/me").status_code == 401


def test_get_single_transaction(auth_client) -> None:
    preview = auth_client.post("/api/imports/sms", json={"text": SMS}).json()
    auth_client.post(f"/api/imports/{preview['id']}/commit", json={"edits": []})
    first = auth_client.get("/api/transactions").json()[0]
    assert auth_client.get(f"/api/transactions/{first['id']}").json()["amount"] == first["amount"]
    assert auth_client.get("/api/transactions/export.csv").status_code == 200


def test_edit_every_field_then_delete(auth_client) -> None:
    cash = auth_client.post("/api/accounts", json={"kind": "cash", "institution": "Cash"}).json()
    bank = auth_client.post("/api/accounts", json={"kind": "bank", "institution": "HBL"}).json()
    entry = {"account_id": cash["id"], "txn_date": "2026-12-01", "amount": "1200", "merchant_raw": "FOODPANDA"}
    txn = auth_client.post("/api/transactions", json=entry).json()

    edited = auth_client.patch(f"/api/transactions/{txn['id']}", json={
        "amount": "1250.50", "txn_date": "2026-11-30", "merchant_raw": "Bashir General Store",
        "note": "monthly ration", "account_id": bank["id"], "channel": "card", "category_slug": "groceries",
    })
    assert edited.status_code == 200
    got = edited.json()
    assert (got["amount"], got["txn_date"], got["note"], got["channel"]) == ("1250.50", "2026-11-30", "monthly ration", "card")
    assert got["merchant"] == "Bashir General Store"  # not the old matched name
    assert got["account_id"] == bank["id"] and got["category_slug"] == "groceries"

    assert auth_client.patch(f"/api/transactions/{txn['id']}", json={"category_slug": "nope"}).status_code == 422
    assert auth_client.get(f"/api/transactions/{txn['id']}").json()["category_slug"] == "groceries"

    assert auth_client.delete(f"/api/transactions/{txn['id']}").status_code == 204
    assert auth_client.get(f"/api/transactions/{txn['id']}").status_code == 404
