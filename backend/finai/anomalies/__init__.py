"""Unusual transactions (report section 4.4.5).

One entry point, `find_anomalies`, takes a user's payments and returns the ones that
look wrong, each with a reason in plain words: charged twice, far more than usual at a
merchant, a large first payment to a new merchant at night, and so on. Rules catch the
clear cases; an Isolation Forest over per-payment features catches the rest when
scikit-learn is available. `finai.anomalies.store` keeps the flags per user.
"""

from finai.anomalies.detect import Flag, Item, find_anomalies, features



def alerts(session, user_id):
    """The per-user store: `refresh()`, `open()`, `dismiss()`."""
    from finai.anomalies.store import Alerts

    return Alerts(session, user_id)


__all__ = ["Flag", "Item", "alerts", "features", "find_anomalies"]
