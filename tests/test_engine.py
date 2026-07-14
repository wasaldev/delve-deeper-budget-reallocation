"""Sanity tests. Run: python tests/test_engine.py  (or python -m pytest tests/ -q)"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.concentration import hhi, diversified_alternative
from src.engine import build_plan
from src.loader import load_campaigns
from src.models import Campaign
from src.normalizer import normalize_to_budget


def test_budget_sums_exactly():
    campaigns, budget = load_campaigns()
    plan = build_plan(campaigns, budget)
    assert plan["summary"]["total_allocated"] == budget
    assert sum(a["recommended_spend"] for a in plan["allocations"]) == budget


def test_recommended_spends_are_ints():
    campaigns, budget = load_campaigns()
    plan = build_plan(campaigns, budget)
    for a in plan["allocations"]:
        assert isinstance(a["recommended_spend"], int)
        assert isinstance(a["delta_vs_current"], int)
        assert a["action"] in {"scale", "hold", "reduce", "pause"}


def test_normalizer_hits_target_with_locks():
    proposed = {"a": 10.4, "b": 20.6, "c": 5.0}
    out = normalize_to_budget(proposed, 100, locked={"c": 0})
    assert sum(out.values()) == 100
    assert out["c"] == 0
    assert all(isinstance(v, int) for v in out.values())


def test_diversified_alternative_lowers_hhi():
    camps = [
        Campaign("big", "Meta", 60000, 4.0, "flat", 0.5, 5000, 85000),
        Campaign("mid", "Google", 20000, 3.0, "flat", 0.4, 3000, 85000),
        Campaign("small", "TikTok", 5000, 2.0, "flat", 0.2, 2000, 85000),
    ]
    alloc = {"big": 60000, "mid": 20000, "small": 5000}
    alt = diversified_alternative(alloc, camps, 85000)
    assert sum(alt.values()) == 85000
    assert hhi(alt) < hhi(alloc)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("PASS", name)
    print("all tests passed")
