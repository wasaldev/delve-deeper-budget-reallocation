"""Orchestrator: turn campaigns + brief into the required structured plan."""
from __future__ import annotations

from . import config
from .allocator import allocate, classify_action, BriefRules
from .concentration import hhi, is_concentrated, diversified_alternative
from .models import Campaign, Allocation
from .reasoning import get_reasoner
from .risk import volatility_flag, platform_concentration_flags, platform_share
from .strategy import build_brief_rules, detect_conflicts


def _risk_flags(c: Campaign, spend: int, conc_flags: set, below_min_paused: set) -> list[str]:
    flags = []
    if volatility_flag(c):
        flags.append("volatility")
    if c.campaign_id in conc_flags:
        flags.append("platform_concentration")
    if (spend == 0 and c.campaign_id in below_min_paused) or (0 < spend < c.min_viable_spend):
        flags.append("below_min_spend")
    return flags


def build_plan(
    campaigns: list[Campaign],
    total: int,
    use_brief: bool = True,
    llm_backend: str = "mock",
) -> dict:
    rules: BriefRules | None = build_brief_rules(campaigns) if use_brief else None
    conflicts = detect_conflicts(campaigns) if use_brief else []
    reasoner = get_reasoner(llm_backend)

    result = allocate(campaigns, total, rules)
    spends = result.spends
    conc_flags = platform_concentration_flags(spends, campaigns)

    allocations = []
    for c in campaigns:
        spend = spends[c.campaign_id]
        delta = spend - c.current_weekly_spend
        action = classify_action(spend, c.current_weekly_spend)
        flags = _risk_flags(c, spend, conc_flags, result.below_min_paused)
        allocations.append(Allocation(
            campaign_id=c.campaign_id,
            recommended_spend=spend,
            delta_vs_current=delta,
            action=action,
            opportunity_cost_note=reasoner.opportunity_cost_note(c, action, delta),
            risk_flags=flags,
            rationale=reasoner.rationale(c, action, delta, flags),
        ).to_dict())

    score = hhi(spends)
    warned = is_concentrated(spends)
    summary = {
        "concentration_score": round(score, 4),
        "concentration_warning": warned,
        "platform_shares": {p: round(s, 4) for p, s in platform_share(spends, campaigns).items()},
        "total_allocated": sum(spends.values()),
        "unresolved_conflicts": [
            {"conflict": c["description"], "resolution": c["resolution"]} for c in conflicts
        ],
    }
    if warned:
        alt = diversified_alternative(spends, campaigns, total)
        summary["alternative_diversified_allocation"] = {
            "note": (
                f"Primary HHI {score:.3f} exceeds {config.HHI_WARNING_THRESHOLD}. This "
                f"alternative blends merit with an equal-weight split to lower "
                f"concentration; trade-off is lower expected short-term ROAS for reduced "
                f"single-campaign/platform risk."
            ),
            "allocations": alt,
            "concentration_score": round(hhi(alt), 4),
            "total_allocated": sum(alt.values()),
        }

    if conflicts:
        summary["clarifying_questions"] = [
            {
                "rank": i + 1,
                "question": c["question"],
                "impact_dollars": int(c["impact_score"]),
                "affected_campaigns": c["affected_campaigns"],
            }
            for i, c in enumerate(conflicts)
        ]

    return {"allocations": allocations, "summary": summary}
