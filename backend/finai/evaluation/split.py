"""Leave-merchants-out split: no merchant (or payee) in the test set is seen in training."""

import random
from collections import Counter, defaultdict


def leave_merchants_out(rows: list[dict], test_share: float = 0.25, seed: int = 13) -> tuple[list[dict], list[dict]]:
    """Hold out about `test_share` of the merchant groups of every category.

    Groups are assigned to the category most of their rows carry. Categories with a
    single group keep it in training, so every class is learnable.
    """
    by_group: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        by_group[r["group"]][r["category"]] += 1
    groups_of: dict[str, list[str]] = defaultdict(list)
    for group, counts in by_group.items():
        groups_of[counts.most_common(1)[0][0]].append(group)

    rng = random.Random(seed)
    test_groups: set[str] = set()
    for category in sorted(groups_of):
        groups = sorted(groups_of[category])
        if len(groups) < 2:
            continue
        rng.shuffle(groups)
        test_groups.update(groups[: max(1, round(len(groups) * test_share))])
    train = [r for r in rows if r["group"] not in test_groups]
    test = [r for r in rows if r["group"] in test_groups]
    return train, test


def few_shot(rows: list[dict], per_class: int, seed: int = 13) -> list[dict]:
    """Up to `per_class` rows of every category, drawn across as many merchants as possible."""
    rng = random.Random(seed)
    by_category: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_category[r["category"]].append(r)
    out = []
    for category in sorted(by_category):
        items = by_category[category][:]
        rng.shuffle(items)
        seen: set[str] = set()
        first = [r for r in items if not (r["group"] in seen or seen.add(r["group"]))]
        rest = [r for r in items if r not in first]
        out.extend((first + rest)[:per_class])
    return out
