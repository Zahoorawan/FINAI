"""Recurring payments: rent, bills, subscriptions, salary (report section 4.4.4).

One entry point, `detect`, takes a user's payments and returns the series that repeat:
grouped by merchant and similar amount, with a weekly, monthly or yearly interval,
the next due date and amount, and any price change. It knows nothing about the
database; `finai.recurring.store` keeps the results per user.
"""

from finai.recurring.detect import Payment, PriceChange, Series, detect, series_key



def recurring_bills(session, user_id):
    """The per-user store: `refresh()`, `list()`, `set_status()`."""
    from finai.recurring.store import RecurringBills

    return RecurringBills(session, user_id)


__all__ = ["Payment", "PriceChange", "Series", "detect", "recurring_bills", "series_key"]
