"""Savings goals and what-if (report section 4.4.6).

A goal has a target amount and date. Progress is its starting amount plus contributions;
the pace is the user's real average monthly surplus (income minus spending over the last
three complete months), shared equally between goals that still need money.

`project` and `what_if` are pure functions over plain numbers, so the assistant agent of
milestone 6 can call them as tools; `goals(session, user_id)` is the per-user store.
"""

from finai.goals.plan import GoalInput, Projection, Scenario, ScenarioResult, project, share_surplus, what_if
from finai.goals.store import GoalError, Goals, GoalView, Savings


def goals(session, user_id) -> Goals:
    """The per-user store: create, update, delete, contribute, list, savings, what_if."""
    return Goals(session, user_id)


__all__ = [
    "GoalError", "GoalInput", "GoalView", "Goals", "Projection", "Savings", "Scenario", "ScenarioResult",
    "goals", "project", "share_surplus", "what_if",
]
