"""Budgets with early warnings (report section 4.4.5).

A budget is a monthly limit for one spending category, or for all spending. Its status
says how much is spent, where spending usually is by this day of the month (the
category's own pattern, so rent paid on the 3rd is not "ahead of pace"), where the month
is heading (the milestone 4 forecaster) and a state: on track, watch, likely over, over.
"Likely over" fires when the projection says the limit will probably be passed, which
is the early warning (ADR 0009).

`assess` is the pure function the evaluation scores; `budgets(session, user_id)` is the
per-user store the API uses.
"""

from finai.budgets.pace import Assessment, State, assess, chance_over, classify, month_shape, suggest_limit
from finai.budgets.store import BudgetError, Budgets, BudgetStatus, Suggestion


def budgets(session, user_id) -> Budgets:
    """The per-user store: `list()`, `set()`, `update()`, `delete()`, `status()`, `suggest()`."""
    return Budgets(session, user_id)


__all__ = [
    "Assessment", "BudgetError", "BudgetStatus", "Budgets", "State", "Suggestion",
    "assess", "budgets", "chance_over", "classify", "month_shape", "suggest_limit",
]
