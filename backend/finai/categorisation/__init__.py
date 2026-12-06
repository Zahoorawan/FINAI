"""Transaction categorisation (report section 4.4.2).

One entry point, `Categoriser.categorise`, decides a category in this order:
the user's own correction for the merchant, a known merchant alias, a trained
text model when one is loaded, Roman Urdu / English note keywords, and finally
a rule based on direction and channel. Each answer says which step decided it,
which the evaluation harness uses to compare the steps.

Train the model with `python -m finai.cli train-categoriser`; without a saved
model the app runs on the other steps alone.
"""

from finai.categorisation.categoriser import (
    LOW_CONFIDENCE,
    Categorisation,
    Categoriser,
    TextModel,
    fits_direction,
    model_text,
)
from finai.categorisation.normalise import merchant_key, normalise_merchant
from finai.categorisation.text_models import default_model


def app_categoriser(session) -> Categoriser:
    """The categoriser the app uses: database merchants and overrides, plus the trained model if one is saved."""
    return Categoriser(session, default_model())


__all__ = [
    "LOW_CONFIDENCE",
    "Categorisation",
    "Categoriser",
    "TextModel",
    "app_categoriser",
    "default_model",
    "fits_direction",
    "merchant_key",
    "model_text",
    "normalise_merchant",
]
