"""Translate the strategy brief into machine rules and detect its contradictions.

Hard rules (CPA ceiling, no-scale-declining) are enforced; soft preferences
(consolidate top-3, scale TikTok prospecting) are applied as merit boosts.
Anything that couldn't be fully honored is reported as an unresolved conflict
with a clarifying question ranked by dollar impact (stretch goal 2).
"""
from __future__ import annotations

from . import config
from .allocator import BriefRules
from .models import Campaign


TOP_ROAS_BOOST = 1.4
TIKTOK_PROSPECTING_BOOST = 1.5


def build_brief_rules(campaigns: list[Campaign]) -> BriefRules:
    rules = BriefRules()

    top = sorted(campaigns, key=lambda c: c.roas, reverse=True)[: config.TOP_ROAS_CONSOLIDATE_N]
    for c in top:
        rules.merit_boost[c.campaign_id] = TOP_ROAS_BOOST

    for c in campaigns:
        if c.platform.lower() == "tiktok" and (c.campaign_type or "").lower() == "prospecting":
            rules.protected_ids.add(c.campaign_id)
            rules.merit_boost[c.campaign_id] = (
                rules.merit_boost.get(c.campaign_id, 1.0) * TIKTOK_PROSPECTING_BOOST
            )

    for c in campaigns:
        if c.cpa is not None and c.cpa > config.CPA_SCALE_CEILING:
            rules.no_scale_ids.add(c.campaign_id)
        if c.trend == "declining":
            rules.no_scale_ids.add(c.campaign_id)

    return rules


def detect_conflicts(campaigns: list[Campaign]) -> list[dict]:
    conflicts: list[dict] = []
    by_id = {c.campaign_id: c for c in campaigns}

    for c in campaigns:
        is_tt_prospect = c.platform.lower() == "tiktok" and (c.campaign_type or "").lower() == "prospecting"
        if is_tt_prospect and c.cpa is not None and c.cpa > config.CPA_SCALE_CEILING:
            conflicts.append({
                "id": "tiktok_scale_vs_cpa_ceiling",
                "description": (
                    f"Brief says scale TikTok prospecting regardless of ROAS, but "
                    f"{c.campaign_id} has CPA ${c.cpa:.0f} (> ${config.CPA_SCALE_CEILING:.0f} "
                    f"no-scale ceiling). These instructions directly contradict."
                ),
                "affected_campaigns": [c.campaign_id],
                "impact_score": float(max(c.min_viable_spend, c.current_weekly_spend)),
                "resolution": (
                    "Applied the hard CPA ceiling (funded to min-viable, not scaled). "
                    "The 'regardless of ROAS' preference was overridden by the explicit "
                    "hard CPA rule."
                ),
                "question": (
                    f"For {c.campaign_id} (CPA ${c.cpa:.0f}), does the 'scale TikTok "
                    f"prospecting regardless' directive override the ${config.CPA_SCALE_CEILING:.0f} "
                    f"CPA ceiling, or does the ceiling win?"
                ),
            })

    top = sorted(campaigns, key=lambda c: c.roas, reverse=True)[: config.TOP_ROAS_CONSOLIDATE_N]
    plat_counts: dict[str, list[str]] = {}
    for c in top:
        plat_counts.setdefault(c.platform, []).append(c.campaign_id)
    dominant = max(plat_counts.items(), key=lambda kv: len(kv[1]))
    if len(dominant[1]) >= 2:
        at_stake = sum(by_id[cid].current_weekly_spend for cid in dominant[1])
        conflicts.append({
            "id": "consolidate_vs_platform_concentration",
            "description": (
                f"Brief says aggressively consolidate into the top-{config.TOP_ROAS_CONSOLIDATE_N} "
                f"ROAS performers, but {len(dominant[1])} of them are on {dominant[0]} "
                f"({', '.join(dominant[1])}). Full consolidation would breach the 55% "
                f"platform concentration cap."
            ),
            "affected_campaigns": dominant[1],
            "impact_score": float(at_stake),
            "resolution": (
                f"Honored the 55% cap: boosted the top performers' merit but held "
                f"{dominant[0]} at 55% of budget. Concentration warning surfaced with a "
                f"diversified alternative."
            ),
            "question": (
                f"The top ROAS performers cluster on {dominant[0]}. Do you accept "
                f"concentrating up to the 55% cap on {dominant[0]}, or should we cap it "
                f"lower to diversify platform risk?"
            ),
        })

    declining_winners = [c for c in top if c.trend == "declining"]
    if declining_winners:
        ids = [c.campaign_id for c in declining_winners]
        at_stake = sum(c.current_weekly_spend for c in declining_winners)
        conflicts.append({
            "id": "feed_winners_vs_no_scale_declining",
            "description": (
                f"Brief says feed the top-ROAS winners, but {', '.join(ids)} are top "
                f"performers on a DECLINING trend — which the brief also says never to "
                f"scale. Cannot both feed and freeze them."
            ),
            "affected_campaigns": ids,
            "impact_score": float(at_stake),
            "resolution": (
                "Applied the hard no-scale-declining rule: held these at (or below) "
                "current spend and flagged volatility. Did not scale despite high ROAS."
            ),
            "question": (
                f"{', '.join(ids)} have high ROAS but declining trends. Hold them flat "
                f"(risk-off), or make an exception and scale the proven winners despite "
                f"the decline?"
            ),
        })

    conflicts.sort(key=lambda c: c["impact_score"], reverse=True)
    return conflicts
