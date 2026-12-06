"""Transaction categorisation (report section 4.4.2).

One entry point, `Categoriser.categorise`, decides a category in this order:
the user's own correction for the merchant, a known merchant alias, a trained
text model when one is loaded, Roman Urdu / English note keywords, and finally
a rule based on direction and channel. Each answer says which step decided it,
which the evaluation harness uses to compare the steps.
"""

from finai.categorisation.categoriser import Categorisation, Categoriser, TextModel
from finai.categorisation.normalise import merchant_key, normalise_merchant

__all__ = ["Categorisation", "Categoriser", "TextModel", "merchant_key", "normalise_merchant"]
