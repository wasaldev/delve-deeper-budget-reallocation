# Budget Allocation Decision Core

A system that ingests campaign performance data and a natural-language strategy
brief, reasons through a weekly reallocation of a fixed $85,000 budget across 12
campaigns and 3 platforms, and produces a structured allocation plan with
justification. It honours three financial principles (opportunity cost,
diversification vs. concentration, risk management) and reports the brief
contradictions it cannot resolve rather than hiding them.

## Setup

Requires Python 3.10 or later. The core system and the evaluation harness use
only the standard library, so no installation is needed for the default path.

```bash
python run.py                              # print the allocation plan (JSON) to stdout
python run.py --out outputs/plan.json      # write it to a file
python -m eval.harness                     # run the evaluation harness and print scores
python tests/test_engine.py                # run sanity tests
```

Options:

| Flag | Default | Effect |
|------|---------|--------|
| `--llm {mock,claude}` | `mock` | Reasoning backend for the prose fields. |
| `--no-brief` | off | Apply the financial principles only, ignoring the brief. |
| `--campaigns PATH` | `data/campaigns.json` | Alternative input file. |
| `--out PATH` | stdout | Output destination. |

The default `mock` reasoner is deterministic and runs entirely offline at no
cost. The optional Claude backend requires `pip install anthropic` and an
`ANTHROPIC_API_KEY`; it only rewords the explanatory fields and never alters a
number or a risk flag.

## Design decisions

**Deterministic math, optional model prose.** Every number, action, and risk
flag is produced by deterministic code. The language model, when enabled, writes
only the `opportunity_cost_note` and `rationale` text. Financial decisions must
be exact, repeatable, and auditable, and language is the one part of the output
a model cannot corrupt. This is why the system is fully correct and testable
with no model involved.

**Anchored, merit-based reallocation.** The ground-truth cases show the
strategist adjusting spend from its current level rather than reallocating from
zero. Each campaign is therefore moved a bounded fraction of the way toward a
merit-optimal share:

```
merit = roas * (1 - audience_saturation) * trend_multiplier
```

The `(1 - saturation)` term is the opportunity-cost mechanism: it ranks a
saturated high-ROAS campaign below a lower-ROAS campaign that still has room to
scale, so headline ROAS alone never drives the decision.

**Constraints as an iterative projection.** Minimum-viable spend, per-campaign
platform caps, and the 55% platform-concentration cap interact, so they are
applied in a loop that fixes each resolved campaign and renormalises the rest
until stable. The 55% cap is enforced only when another active platform can
absorb the redistributed budget; if pausing every alternative forces all spend
onto one platform, that concentration is treated as forced rather than chosen
and is not flagged.

**Concentration at two levels.** The Herfindahl-Hirschman Index measures
campaign-level concentration and drives the `concentration_warning` and the
diversified alternative. The 55% cap governs platform-level concentration. Both
are reported so the reviewer sees the full risk picture.

**Conflicts surfaced, not silently resolved.** The brief contradicts itself on
this data. Hard rules (the CPA ceiling and the no-scale-on-declining rule) are
enforced over soft preferences (consolidate into the top performers, scale
TikTok prospecting). Anything that could not be fully honoured is listed in
`unresolved_conflicts`, each paired with a clarifying question ranked by the
dollars its answer would move.

**Deterministic constraint correction.** When proposed spends do not sum to the
budget, the free pool is renormalised and integer rounding error is distributed
with the largest-remainder method. The total is guaranteed to equal $85,000 to
the dollar without re-prompting a model.

## Assumptions

### Explicit (stated in the brief or task)

- The budget is exactly $85,000 and the total allocated must equal it.
- Do not scale any campaign whose CPA exceeds $50.
- Do not scale any campaign on a declining trend.
- Fund a live campaign at or above its minimum viable spend, or pause it at $0.
  Half-funding is not permitted.
- No single platform may exceed 55% of the budget without justification.
- An HHI above 0.25 triggers a concentration warning and an alternative
  allocation.
- Volatility means high ROAS combined with a declining trend.

### Inferred (engineering judgment)

- **Reallocation strength (0.30):** how far spend moves from current toward the
  merit-optimal share, derived from the magnitude of the moves in the
  ground-truth cases.
- **Merit formula:** a transparent proxy for marginal return, not a fitted
  model.
- **Volatility ROAS floor (3.0):** separates a strong position that is cooling
  (flagged) from a simply weak campaign (not flagged).
- **Pause ROAS floor (2.0):** below-minimum campaigns weaker than this are
  paused rather than funded up to viability, unless the brief protects them.
- **Action dead-band (3%):** the change from current spend below which an action
  is classified as hold rather than scale or reduce.
- **Hard rules override soft preferences** where the brief self-contradicts,
  since the brief describes the CPA ceiling as a hard rule.
- **Forced concentration is not a risk flag**, as described under design
  decisions.

## Evaluation

`historical_eval_cases.json` contains no brief, so the harness exercises the
deterministic engine directly. Each campaign is scored on four dimensions:
allocation accuracy (within 10% of ground truth; a $0 target must match
exactly), action agreement, risk-flag recall, and the hard budget constraint. A
case passes only if all four pass. The required bar is at least 2 of 3 cases.

Result: **3 of 3 cases pass.** Full output is in
[outputs/eval_log.txt](outputs/eval_log.txt).

| Case | Principle exercised | Accuracy | Action | Flag recall | Budget |
|------|---------------------|----------|--------|-------------|--------|
| `case_1_min_viable_spend` | Minimum viable spend | Pass | Pass | 1.0 | Pass |
| `case_2_opportunity_cost_and_saturation` | Opportunity cost | Pass | Pass | 1.0 | Pass |
| `case_3_platform_concentration` | Concentration and the 55% cap | Pass | Pass | 1.0 | Pass |

## What I would do differently with more time

- **Learn the parameters instead of setting them by hand.** With more labelled
  weeks I would fit the reallocation strength, trend multipliers, and merit form
  rather than reverse-engineer them from three cases, which carries a risk of
  overfitting.
- **Model a real diminishing-returns curve.** `(1 - saturation)` is a linear
  stand-in; a proper saturation response curve per campaign would strengthen the
  opportunity-cost reasoning.
- **Parse the brief with a model, validated by the engine.** Rules are currently
  matched from a known brief structure. A model pass, with the deterministic
  engine still validating every number and the parsed rules shown for
  confirmation, would generalise to unseen briefs.
- **Extend the harness** with partial-credit scoring, adversarial cases, and a
  check that each rationale is faithful to its numbers.
- **Show sensitivity per clarifying question,** presenting the two candidate
  allocations side by side so the reviewer sees exactly what each answer changes.

## Project layout

```
run.py                 CLI entry point
src/config.py          Tunable thresholds
src/models.py          Campaign and Allocation types
src/loader.py          Input loading and validation
src/risk.py            Risk-flag detection
src/concentration.py   HHI and the diversified alternative
src/normalizer.py      Deterministic constraint correction
src/allocator.py       Merit-based allocation and constraint projection
src/strategy.py        Brief parsing and conflict detection
src/reasoning.py       Prose backends (mock and Claude)
src/engine.py          Orchestration into the output schema
eval/harness.py        Evaluation harness
tests/test_engine.py   Sanity tests
data/                  Provided inputs
outputs/               Generated plan and evaluation log
```
