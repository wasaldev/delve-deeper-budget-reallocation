"""Deterministic constraint correction (stretch goal 1).

Renormalizes a proposed allocation to sum to exactly `total` using the
largest-remainder method, holding `locked` campaigns fixed. Used instead of
re-prompting an LLM when spends don't sum to budget.
"""
from __future__ import annotations

import math


def normalize_to_budget(
    proposed: dict[str, float],
    total: int,
    locked: dict[str, int] | None = None,
) -> dict[str, int]:
    locked = dict(locked or {})
    free_target = total - sum(locked.values())

    free = {k: max(0.0, v) for k, v in proposed.items() if k not in locked}
    free_sum = sum(free.values())

    if free_target < 0:
        raise ValueError("Locked allocations already exceed the budget")

    if free_sum <= 0:
        result = dict(locked)
        for k in free:
            result[k] = 0
        if free_target > 0 and locked:
            biggest = max(locked, key=locked.get)
            result[biggest] += free_target
        return result

    scaled = {k: v / free_sum * free_target for k, v in free.items()}
    return _largest_remainder(scaled, free_target, locked)


def _largest_remainder(scaled: dict[str, float], target: int, locked: dict[str, int]) -> dict[str, int]:
    floors = {k: math.floor(v) for k, v in scaled.items()}
    remainder = target - sum(floors.values())
    frac_order = sorted(scaled, key=lambda k: scaled[k] - floors[k], reverse=True)
    for k in frac_order[: max(0, remainder)]:
        floors[k] += 1
    result = dict(locked)
    result.update(floors)
    return result
