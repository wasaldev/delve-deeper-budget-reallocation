"""Principle 2: HHI concentration score and a diversified alternative."""
from __future__ import annotations

from . import config
from .models import Campaign
from .normalizer import normalize_to_budget


def hhi(allocations: dict[str, int]) -> float:
    total = sum(allocations.values())
    if total <= 0:
        return 0.0
    return sum((s / total) ** 2 for s in allocations.values())


def is_concentrated(allocations: dict[str, int]) -> bool:
    return hhi(allocations) > config.HHI_WARNING_THRESHOLD


def diversified_alternative(
    allocations: dict[str, int],
    campaigns: list[Campaign],
    total: int,
) -> dict[str, int]:
    by_id = {c.campaign_id: c for c in campaigns}
    active = {cid: v for cid, v in allocations.items() if v > 0}
    if not active:
        return dict(allocations)

    equal = total / len(active)
    blended = {cid: 0.5 * v + 0.5 * equal for cid, v in active.items()}

    locked: dict[str, int] = {cid: 0 for cid in allocations if cid not in active}
    for cid, v in blended.items():
        floor = by_id[cid].min_viable_spend
        if v < floor:
            locked[cid] = floor

    return normalize_to_budget(blended, total, locked=locked)
