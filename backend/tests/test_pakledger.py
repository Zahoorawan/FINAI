"""PakLedger v2: personas, HIES calibration, merchant pool, SMS round trip, dataset export."""

from datetime import date

from pakledger.calibration import compare
from pakledger.dataset import COLUMNS, rows
from pakledger.generator import Generator
from pakledger.merchants import BY_NAME, MERCHANTS
from pakledger.personas import PERSONAS
from pakledger.sms import SmsRenderer

from finai.evaluation.sms_eval import sms_roundtrip
from finai.ingestion.sms import read_sms
from finai.reference_data import MERCHANTS as DIRECTORY


def test_four_personas_each_reproducible() -> None:
    assert set(PERSONAS) == {"student", "salaried", "family", "freelancer"}
    for persona in PERSONAS.values():
        a = Generator(persona, 4).generate(date(2025, 1, 1), date(2025, 3, 31))
        b = Generator(persona, 4).generate(date(2025, 1, 1), date(2025, 3, 31))
        assert [(e.txn_date, e.description, e.amount) for e in a] == [(e.txn_date, e.description, e.amount) for e in b]
        assert len(a) > 150


def test_shares_match_hies_targets_within_tolerance() -> None:
    for persona in PERSONAS.values():
        events = Generator(persona, 1).generate(date(2025, 1, 1), date(2025, 12, 31))
        misses = [(g, round(t, 1), round(got, 1)) for g, t, got, ok in compare(events, persona.tilt) if not ok]
        assert misses == [], persona.key


def test_merchant_pool_and_directory_agree() -> None:
    assert len(MERCHANTS) >= 300
    for name, slug, _, _ in DIRECTORY:
        assert name in BY_NAME, f"{name} is in the backend directory but not in the PakLedger pool"
        assert BY_NAME[name].category == slug, name


def test_rendered_sms_read_back() -> None:
    persona = PERSONAS["family"]
    renderer = SmsRenderer(persona, 2)
    checked = exact = 0
    for e in Generator(persona, 2).generate(date(2025, 4, 1), date(2025, 6, 30)):
        text = renderer.render(e)
        if text is None:
            assert e.account == "cash"
            continue
        checked += 1
        txn = read_sms(text, e.txn_date).txn
        exact += bool(txn and (txn.amount, txn.txn_date, txn.direction) == (e.amount, e.txn_date, e.direction))
    assert checked > 100 and exact / checked >= 0.95


def test_roundtrip_report_covers_every_institution() -> None:
    result = sms_roundtrip([1], date(2025, 1, 1), date(2025, 2, 28))
    assert result["rate"] >= 0.95
    assert set(result["by_institution"]) == {"Meezan Bank", "JazzCash", "HBL", "UBL", "Easypaisa", "MCB", "SadaPay"}


def test_dataset_rows_carry_labels() -> None:
    data = rows(["student"], [1], date(2025, 1, 1), date(2025, 1, 31))
    assert data and set(data[0]) == set(COLUMNS)
    assert {r["persona"] for r in data} == {"student"}
    assert any(r["note_lang"] == "roman_urdu" for r in data)
    assert all(r["sms"] == "" for r in data if r["account"] == "cash")
