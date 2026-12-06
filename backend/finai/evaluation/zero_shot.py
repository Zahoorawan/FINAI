"""Zero-shot LLM baseline (Gemini). A stub until the account owner adds a Gemini key.

With `FINAI_GEMINI_API_KEY` set, `GeminiZeroShot.predict` will ask the model to pick
one category slug for a transaction from the list, with a strict JSON answer. It is
not implemented yet, so the evaluation lists it as "not run".
"""

from finai.config import get_settings
from finai.reference_data import CATEGORIES


class GeminiZeroShot:
    name = "Zero-shot LLM (Gemini)"

    def __init__(self) -> None:
        self.api_key = get_settings().gemini_api_key
        self.labels = [slug for slug, *_ in CATEGORIES]

    @property
    def available(self) -> bool:
        return bool(self.api_key)

    def prompt(self, text: str) -> str:
        return (
            "You categorise Pakistani bank, wallet and cash transactions. Notes may be Roman Urdu.\n"
            f"Categories: {', '.join(self.labels)}.\n"
            f'Transaction: "{text}"\n'
            'Answer with JSON only: {"category": "<one slug>", "confidence": <0..1>}'
        )

    def predict(self, text: str) -> tuple[str, float]:
        raise NotImplementedError("Needs a Gemini API key (FINAI_GEMINI_API_KEY) and the client code")
