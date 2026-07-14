"""Prose layer: opportunity-cost notes and rationale per campaign.

MockReasoner (default) is deterministic and offline. ClaudeReasoner (optional,
--llm claude) calls the Claude API for richer wording. Either way the
deterministic engine owns every number and flag, so the model only phrases the
decision and can never change one.
"""
from __future__ import annotations

import os

from .models import Campaign


class MockReasoner:
    def opportunity_cost_note(self, c: Campaign, action: str, delta: int) -> str:
        sat = c.audience_saturation_signal
        if sat >= 0.85:
            room = f"audience is nearly saturated ({sat:.0%}); extra dollars chase diminishing returns"
        elif sat >= 0.5:
            room = f"moderate saturation ({sat:.0%}); some headroom but not open-ended"
        else:
            room = f"low saturation ({sat:.0%}); clear room to scale"
        if action == "reduce":
            return (
                f"Despite ROAS {c.roas}, {room}. Dollars pulled here are redeployed to "
                f"lower-saturation campaigns with higher marginal return."
            )
        if action == "scale":
            return (
                f"ROAS {c.roas} and {room}. The next dollar buys more incremental return "
                f"here than at the campaigns it is drawn from."
            )
        if action == "pause":
            return (
                f"Freed budget (ROAS {c.roas}) is worth more elsewhere; funding this below "
                f"its viable floor would waste spend on an unviable position."
            )
        return f"Held: ROAS {c.roas}, {room}. Marginal return roughly matches alternatives."

    def rationale(self, c: Campaign, action: str, delta: int, flags: list[str]) -> str:
        parts = [f"{action.upper()} {'+' if delta >= 0 else ''}{delta}."]
        if "volatility" in flags:
            parts.append(f"Volatility: strong ROAS ({c.roas}) but declining trend — not scaled.")
        if "platform_concentration" in flags:
            parts.append(f"On {c.platform}, held to the 55% platform cap.")
        if "below_min_spend" in flags:
            parts.append(f"Below min-viable (${c.min_viable_spend}); resolved by pausing, not half-funding.")
        if c.cpa is not None and c.cpa > 50:
            parts.append(f"CPA ${c.cpa:.0f} over ceiling — scaling gated.")
        return " ".join(parts)


class ClaudeReasoner:
    MODEL = "claude-sonnet-5"

    def __init__(self):
        try:
            import anthropic  # noqa: F401
        except ImportError as e:
            raise RuntimeError("pip install anthropic to use --llm claude") from e
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY not set")
        from anthropic import Anthropic
        self.client = Anthropic()
        self.fallback = MockReasoner()

    def _ask(self, prompt: str) -> str:
        try:
            msg = self.client.messages.create(
                model=self.MODEL,
                max_tokens=200,
                messages=[{"role": "user", "content": prompt}],
            )
            return msg.content[0].text.strip()
        except Exception:
            return ""

    def opportunity_cost_note(self, c: Campaign, action: str, delta: int) -> str:
        prompt = (
            f"One tight sentence stating the opportunity-cost trade-off for a budget "
            f"decision. Campaign {c.campaign_id}: ROAS {c.roas}, saturation "
            f"{c.audience_saturation_signal:.0%}, trend {c.trend}, action {action}, "
            f"delta ${delta}. State what is being given up. No preamble."
        )
        return self._ask(prompt) or self.fallback.opportunity_cost_note(c, action, delta)

    def rationale(self, c: Campaign, action: str, delta: int, flags: list[str]) -> str:
        prompt = (
            f"One or two sentences justifying: {action} campaign {c.campaign_id} by "
            f"${delta}. ROAS {c.roas}, CPA {c.cpa}, trend {c.trend}, risk flags {flags}. "
            f"Be concrete. No preamble."
        )
        return self._ask(prompt) or self.fallback.rationale(c, action, delta, flags)


def get_reasoner(backend: str):
    if backend == "claude":
        return ClaudeReasoner()
    return MockReasoner()
