"""Load and validate campaign data and the strategy brief."""
from __future__ import annotations

import json
import os

from .models import Campaign

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


def load_campaigns(path: str | None = None) -> tuple[list[Campaign], int]:
    path = path or os.path.join(DATA_DIR, "campaigns.json")
    with open(path) as f:
        raw = json.load(f)
    budget = int(raw.get("total_weekly_budget", 85_000))
    campaigns = [Campaign.from_dict(c) for c in raw["campaigns"]]
    _validate(campaigns)
    return campaigns, budget


def load_eval_cases(path: str | None = None) -> list[dict]:
    path = path or os.path.join(DATA_DIR, "historical_eval_cases.json")
    with open(path) as f:
        return json.load(f)


def _validate(campaigns: list[Campaign]) -> None:
    ids = [c.campaign_id for c in campaigns]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate campaign_id in input data")
    for c in campaigns:
        if c.trend not in ("rising", "flat", "declining"):
            raise ValueError(f"{c.campaign_id}: bad trend '{c.trend}'")
        if not (0.0 <= c.audience_saturation_signal <= 1.0):
            raise ValueError(f"{c.campaign_id}: saturation out of [0,1]")
        if c.roas < 0:
            raise ValueError(f"{c.campaign_id}: negative ROAS")
