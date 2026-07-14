"""Tunable thresholds. Rationale for each value is in the README."""

HHI_WARNING_THRESHOLD = 0.25
PLATFORM_CONCENTRATION_CAP = 0.55

VOLATILITY_ROAS_THRESHOLD = 3.0          # high-ROAS floor for the volatility flag
REALLOCATION_STRENGTH = 0.30             # fraction of the way from current -> merit share
TREND_MULTIPLIER = {"rising": 1.15, "flat": 1.0, "declining": 0.80}
ACTION_HOLD_BAND = 0.03                  # hold vs scale/reduce dead-band
PAUSE_ROAS_THRESHOLD = 2.0               # below-min campaigns weaker than this are paused

CPA_SCALE_CEILING = 50.0
TOP_ROAS_CONSOLIDATE_N = 3
