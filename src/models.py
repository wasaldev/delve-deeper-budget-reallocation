"""Typed data structures for campaigns and allocation output."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Optional


@dataclass
class Campaign:
    campaign_id: str
    platform: str
    current_weekly_spend: int
    roas: float
    trend: str
    audience_saturation_signal: float
    min_viable_spend: int
    platform_level_budget_cap: int
    campaign_type: Optional[str] = None
    cpa: Optional[float] = None
    conversion_volume: Optional[int] = None

    @staticmethod
    def from_dict(d: dict) -> "Campaign":
        return Campaign(
            campaign_id=d["campaign_id"],
            platform=d["platform"],
            current_weekly_spend=int(d.get("current_weekly_spend", 0)),
            roas=float(d["roas"]),
            trend=d.get("4_week_roas_trend", "flat"),
            audience_saturation_signal=float(d.get("audience_saturation_signal", 0.0)),
            min_viable_spend=int(d.get("min_viable_spend", 0)),
            platform_level_budget_cap=int(d.get("platform_level_budget_cap", 10**9)),
            campaign_type=d.get("campaign_type"),
            cpa=(float(d["cpa"]) if d.get("cpa") is not None else None),
            conversion_volume=d.get("conversion_volume"),
        )


@dataclass
class Allocation:
    campaign_id: str
    recommended_spend: int
    delta_vs_current: int
    action: str
    opportunity_cost_note: str = ""
    risk_flags: list = field(default_factory=list)
    rationale: str = ""

    def to_dict(self) -> dict:
        return asdict(self)
