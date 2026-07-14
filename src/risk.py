"""Deterministic risk-flag detection (Principle 3)."""
from __future__ import annotations

from . import config
from .models import Campaign


def volatility_flag(c: Campaign) -> bool:
    return c.roas >= config.VOLATILITY_ROAS_THRESHOLD and c.trend == "declining"


def platform_share(allocations: dict[str, int], campaigns: list[Campaign]) -> dict[str, float]:
    total = sum(allocations.values()) or 1
    shares: dict[str, float] = {}
    by_id = {c.campaign_id: c for c in campaigns}
    for cid, spend in allocations.items():
        plat = by_id[cid].platform
        shares[plat] = shares.get(plat, 0.0) + spend / total
    return shares


def platform_concentration_flags(
    allocations: dict[str, int], campaigns: list[Campaign]
) -> set[str]:
    # Concentration is only a risk when it was a choice: if a single platform is
    # funded because every other campaign is paused, the concentration is forced.
    by_id = {c.campaign_id: c for c in campaigns}
    active_platforms = {by_id[cid].platform for cid, v in allocations.items() if v > 0}
    if len(active_platforms) <= 1:
        return set()
    shares = platform_share(allocations, campaigns)
    over = {p for p, s in shares.items() if s >= config.PLATFORM_CONCENTRATION_CAP - 1e-9}
    return {cid for cid in allocations if by_id[cid].platform in over and allocations[cid] > 0}
