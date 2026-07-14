#!/usr/bin/env python3
"""CLI entrypoint — produces the budget allocation plan as structured JSON.

    python run.py                       # default: brief on, mock reasoner, $0
    python run.py --llm claude          # use the Claude API for prose (optional)
    python run.py --no-brief            # deterministic principles only
    python run.py --out outputs/plan.json
"""
from __future__ import annotations

import argparse
import json
import sys

from src.engine import build_plan
from src.loader import load_campaigns


def main() -> int:
    ap = argparse.ArgumentParser(description="Budget allocation decision core")
    ap.add_argument("--campaigns", default=None)
    ap.add_argument("--llm", choices=["mock", "claude"], default="mock")
    ap.add_argument("--no-brief", action="store_true")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    campaigns, budget = load_campaigns(args.campaigns)
    plan = build_plan(campaigns, budget, use_brief=not args.no_brief, llm_backend=args.llm)

    text = json.dumps(plan, indent=2)
    if args.out:
        with open(args.out, "w") as f:
            f.write(text + "\n")
        print(f"Wrote {args.out}")
    else:
        print(text)

    assert plan["summary"]["total_allocated"] == budget, "budget constraint violated"
    return 0


if __name__ == "__main__":
    sys.exit(main())
