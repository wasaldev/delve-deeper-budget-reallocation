"""Merit-based anchored allocation core.

Each campaign is moved a bounded fraction of the way from its current spend
toward its merit-optimal share, then the result is projected onto the hard
constraints (min-viable, per-campaign cap, 55% platform cap) and renormalized
to exactly the budget. The core is brief-agnostic; brief preferences and hard
gates arrive via an optional BriefRules. See README for the design rationale.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import config
from .models import Campaign
from .normalizer import normalize_to_budget
from .risk import platform_share


@dataclass
class BriefRules:
    protected_ids: set = field(default_factory=set)      # scale regardless of ROAS
    merit_boost: dict = field(default_factory=dict)
    no_scale_ids: set = field(default_factory=set)        # cannot exceed current spend

    def protects(self, c: Campaign) -> bool:
        return c.campaign_id in self.protected_ids


@dataclass
class AllocationResult:
    spends: dict
    paused: set
    below_min_paused: set


def compute_merit(c: Campaign, rules: BriefRules | None) -> float:
    # (1 - saturation) is the opportunity-cost core: it demotes saturated
    # high-ROAS campaigns below lower-ROAS campaigns that still have room.
    base = c.roas * (1.0 - c.audience_saturation_signal) * config.TREND_MULTIPLIER[c.trend]
    base = max(base, 1e-6)
    if rules:
        base *= rules.merit_boost.get(c.campaign_id, 1.0)
    return base


def _merit_targets(
    campaigns: list[Campaign],
    total: int,
    merit: dict,
    locked: dict,
) -> dict:
    free_target = total - sum(locked.values())
    active = [c for c in campaigns if c.campaign_id not in locked]
    if not active or free_target <= 0:
        out = dict(locked)
        for c in active:
            out[c.campaign_id] = 0
        return out

    merit_sum = sum(merit[c.campaign_id] for c in active) or 1.0
    raw = {}
    for c in active:
        share = merit[c.campaign_id] / merit_sum
        cur = c.current_weekly_spend
        raw[c.campaign_id] = cur + config.REALLOCATION_STRENGTH * (share * free_target - cur)
    return normalize_to_budget(raw, total, locked=locked)


def allocate(
    campaigns: list[Campaign],
    total: int,
    rules: BriefRules | None = None,
) -> AllocationResult:
    by_id = {c.campaign_id: c for c in campaigns}
    merit = {c.campaign_id: compute_merit(c, rules) for c in campaigns}

    locked: dict = {}
    paused: set = set()
    below_min_paused: set = set()

    for c in campaigns:
        below = c.current_weekly_spend < c.min_viable_spend
        protected = rules.protects(c) if rules else False
        if below and c.roas < config.PAUSE_ROAS_THRESHOLD and not protected:
            locked[c.campaign_id] = 0
            paused.add(c.campaign_id)
            below_min_paused.add(c.campaign_id)

    for _ in range(50):
        alloc = _merit_targets(campaigns, total, merit, locked)
        changed = False

        # A no-scale campaign below its min-viable floor can't be scaled up to
        # viability and half-funding is disallowed, so it must be paused. This
        # is the brief's CPA-ceiling-vs-scale-TikTok conflict resolving toward
        # the hard rule.
        if rules:
            for cid in rules.no_scale_ids:
                if cid in locked:
                    continue
                c = by_id[cid]
                if c.current_weekly_spend < c.min_viable_spend:
                    locked[cid] = 0
                    paused.add(cid)
                    below_min_paused.add(cid)
                    changed = True
                elif alloc[cid] > c.current_weekly_spend:
                    locked[cid] = c.current_weekly_spend
                    changed = True

        for c in campaigns:
            if c.campaign_id in locked:
                continue
            v = alloc[c.campaign_id]
            if 0 < v < c.min_viable_spend:
                protected = rules.protects(c) if rules else False
                if c.roas >= config.PAUSE_ROAS_THRESHOLD or protected:
                    locked[c.campaign_id] = c.min_viable_spend
                else:
                    locked[c.campaign_id] = 0
                    paused.add(c.campaign_id)
                    below_min_paused.add(c.campaign_id)
                changed = True

        for c in campaigns:
            if c.campaign_id in locked:
                continue
            if alloc[c.campaign_id] > c.platform_level_budget_cap:
                locked[c.campaign_id] = c.platform_level_budget_cap
                changed = True

        # The 55% cap is only enforceable when another active platform can
        # absorb the redistribution; otherwise concentration is forced, not
        # chosen, and is left unflagged.
        active_platforms = {by_id[cid].platform for cid in alloc if alloc[cid] > 0}
        if len(active_platforms) > 1:
            shares = platform_share(alloc, campaigns)
            cap_amt = config.PLATFORM_CONCENTRATION_CAP * total
            for plat, share in shares.items():
                if share > config.PLATFORM_CONCENTRATION_CAP + 1e-9:
                    unlocked_on_plat = [
                        c for c in campaigns
                        if c.platform == plat and c.campaign_id not in locked
                    ]
                    plat_target_sum = sum(alloc[c.campaign_id] for c in unlocked_on_plat) or 1
                    locked_on_plat = sum(
                        v for cid, v in locked.items() if by_id[cid].platform == plat
                    )
                    room = max(0, cap_amt - locked_on_plat)
                    for c in unlocked_on_plat:
                        locked[c.campaign_id] = int(round(room * alloc[c.campaign_id] / plat_target_sum))
                    changed = True

        if not changed:
            break

    final = normalize_to_budget(
        {c.campaign_id: float(alloc[c.campaign_id]) for c in campaigns},
        total,
        locked=dict(locked),
    )
    return AllocationResult(final, paused, below_min_paused)


def classify_action(recommended: int, current: int) -> str:
    if recommended == 0:
        return "pause"
    band = config.ACTION_HOLD_BAND * max(current, 1)
    if recommended > current + band:
        return "scale"
    if recommended < current - band:
        return "reduce"
    return "hold"
