#!/usr/bin/env python3
"""Evaluation harness.

Runs the brief-less deterministic engine over each ground-truth case and scores
four dimensions: allocation accuracy (+/-10%, $0 exact), action agreement,
risk-flag recall, and the hard budget constraint. A case passes only if all
four pass; overall bar is >= 2 of 3 cases.

Run: python -m eval.harness
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.allocator import allocate, classify_action           # noqa: E402
from src.loader import load_eval_cases                          # noqa: E402
from src.models import Campaign                                 # noqa: E402
from src.risk import volatility_flag, platform_concentration_flags  # noqa: E402

TOLERANCE = 0.10


def system_flags(c: Campaign, spend: int, conc_flags: set) -> set:
    flags = set()
    if volatility_flag(c):
        flags.add("volatility")
    if c.campaign_id in conc_flags:
        flags.add("platform_concentration")
    if (spend == 0 and c.current_weekly_spend < c.min_viable_spend) or (0 < spend < c.min_viable_spend):
        flags.add("below_min_spend")
    return flags


def within_tolerance(rec: int, target: int) -> bool:
    if target == 0:
        return rec == 0
    return abs(rec - target) <= TOLERANCE * target


def score_case(case: dict) -> dict:
    camps = [Campaign.from_dict(c) for c in case["input_campaigns"]]
    total = case["total_budget"]
    res = allocate(camps, total)
    conc = platform_concentration_flags(res.spends, camps)
    gt = case["ground_truth_output"]

    rows, acc_ok, act_ok, flag_hits, flag_total = [], True, True, 0, 0
    for c in camps:
        rec = res.spends[c.campaign_id]
        g = gt[c.campaign_id]
        act = classify_action(rec, c.current_weekly_spend)
        sflags = system_flags(c, rec, conc)
        gflags = set(g["expected_risk_flags"])

        a_ok = within_tolerance(rec, g["target_spend"])
        ac_ok = act == g["action"]
        flag_hits += len(gflags & sflags)
        flag_total += len(gflags)
        acc_ok &= a_ok
        act_ok &= ac_ok
        rows.append({
            "campaign_id": c.campaign_id, "recommended": rec, "ground_truth": g["target_spend"],
            "accuracy_ok": a_ok, "action": act, "gt_action": g["action"], "action_ok": ac_ok,
            "sys_flags": sorted(sflags), "gt_flags": sorted(gflags),
            "flag_recall_ok": gflags.issubset(sflags),
        })

    total_alloc = sum(res.spends.values())
    budget_ok = total_alloc == total
    recall = 1.0 if flag_total == 0 else flag_hits / flag_total
    flags_ok = recall == 1.0
    passed = acc_ok and act_ok and flags_ok and budget_ok
    return {
        "case": case["eval_case_id"], "passed": passed, "rows": rows,
        "accuracy_ok": acc_ok, "action_ok": act_ok, "risk_flag_recall": round(recall, 3),
        "flags_ok": flags_ok, "total_allocated": total_alloc, "budget_ok": budget_ok,
    }


def run() -> int:
    cases = load_eval_cases()
    results = [score_case(c) for c in cases]

    print("=" * 74)
    print("EVAL HARNESS — 4 dimensions per case (accuracy / action / flags / budget)")
    print("=" * 74)
    for r in results:
        status = "PASS" if r["passed"] else "FAIL"
        print(f"\n[{status}] {r['case']}")
        print(f"  accuracy_ok={r['accuracy_ok']}  action_ok={r['action_ok']}  "
              f"flag_recall={r['risk_flag_recall']}  budget_ok={r['budget_ok']} "
              f"(total=${r['total_allocated']})")
        for row in r["rows"]:
            print(f"    - {row['campaign_id']:24} rec=${row['recommended']:<7} "
                  f"gt=${row['ground_truth']:<7} acc={row['accuracy_ok']!s:5} "
                  f"act={row['action']}/{row['gt_action']} "
                  f"flags={row['sys_flags']} gt={row['gt_flags']}")

    n_pass = sum(1 for r in results if r["passed"])
    print("\n" + "=" * 74)
    print(f"RESULT: {n_pass}/{len(results)} cases passed  (minimum bar: 2/3)")
    print("VERDICT:", "PASS" if n_pass >= 2 else "FAIL")
    print("=" * 74)
    return 0 if n_pass >= 2 else 1


if __name__ == "__main__":
    sys.exit(run())
