"""The trained-model step of the categoriser, the evaluation split, and how the API shows the decision."""

from datetime import date

from pakledger.dataset import rows

from finai.categorisation import Categoriser, model_text
from finai.categorisation.text_models import TfidfModel, load_model, save_model
from finai.evaluation.split import few_shot, leave_merchants_out


class FixedModel:
    def __init__(self, slug: str, confidence: float) -> None:
        self.answer = (slug, confidence)
        self.seen: list[str] = []

    def predict(self, text: str) -> tuple[str, float]:
        self.seen.append(text)
        return self.answer


def test_order_override_merchant_model_keyword_rule() -> None:
    model = FixedModel("health", 0.9)
    c = Categoriser(None, model)
    assert c.categorise(None, "POS PURCHASE IMTIAZ SUPER MARKET").source == "merchant"
    result = c.categorise(None, "AL SHIFA MEDICOS", "dawai", "debit", "card")
    assert (result.category_slug, result.source, result.confidence) == ("health", "model", 0.9)
    assert model.seen[-1] == model_text("AL SHIFA MEDICOS", "dawai", "debit", "card")


def test_unsure_or_wrong_direction_model_falls_through() -> None:
    assert Categoriser(None, FixedModel("health", 0.3)).categorise(None, "Unknown shop", "sabzi").source == "keyword"
    salary_for_debit = Categoriser(None, FixedModel("salary", 0.99)).categorise(None, "XYZ TRADERS", None, "debit", "card")
    assert (salary_for_debit.category_slug, salary_for_debit.source) == ("other", "rule")


def test_runs_without_a_model_file(tmp_path) -> None:
    assert load_model(tmp_path) is None
    assert Categoriser(None, load_model(tmp_path)).categorise(None, "Chai and lunch", "chai").category_slug == "dining"


def test_tfidf_model_trains_saves_and_loads(tmp_path) -> None:
    data = rows(["salaried", "family"], [1], date(2025, 1, 1), date(2025, 6, 30))
    texts = [model_text(r["merchant_raw"], r["note"], r["direction"], r["channel"]) for r in data]
    model = TfidfModel.train(texts, [r["category"] for r in data])
    save_model(model, tmp_path, rows=len(data))
    loaded = load_model(tmp_path)
    slug, confidence = loaded.predict(model_text("POS PURCHASE KHAADI LAHORE", None, "debit", "card"))
    assert slug == "clothing" and 0 < confidence <= 1


def test_leave_merchants_out_has_no_overlap() -> None:
    data = rows(["student", "freelancer"], [1], date(2025, 1, 1), date(2025, 6, 30))
    train, test = leave_merchants_out(data)
    assert train and test
    assert not {r["group"] for r in train} & {r["group"] for r in test}
    shots = few_shot(train, 4)
    assert all(sum(1 for r in shots if r["category"] == c) <= 4 for c in {r["category"] for r in shots})


def test_api_shows_how_the_category_was_decided(auth_client) -> None:
    account = auth_client.post("/api/accounts", json={"kind": "cash", "institution": "Cash"}).json()
    base = {"account_id": account["id"], "txn_date": "2026-12-01", "amount": "350"}
    unsure = auth_client.post("/api/transactions", json={**base, "merchant_raw": "Rehman Traders"}).json()
    assert (unsure["category_source"], unsure["category_confidence"]) == ("rule", 0.3)
    known = auth_client.post("/api/transactions", json={**base, "merchant_raw": "KFC F-7"}).json()
    assert known["category_source"] == "merchant"

    low = auth_client.get("/api/transactions", params={"low_confidence": "true"}).json()
    assert [t["id"] for t in low] == [unsure["id"]]

    fixed = auth_client.patch(f"/api/transactions/{unsure['id']}", json={"category_slug": "household"}).json()
    assert (fixed["category_source"], fixed["category_confidence"]) == ("override", 1.0)
    assert auth_client.get("/api/transactions", params={"low_confidence": "true"}).json() == []
