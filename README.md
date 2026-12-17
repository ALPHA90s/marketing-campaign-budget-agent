# Are the Campaigns Working? - HackerRank Orchestrate, December 2026

A deterministic agent plus an independent evaluator for the 500 scored marketing requests.

## Setup

Python 3.10 or newer. No third-party packages are needed (standard library only), so there is nothing to install.

The code expects this layout. Extract this archive into a folder named `code` next to the supplied `dataset/` folder:

    <checkout>/
      dataset/        (supplied inputs, not included in this archive)
      code/           (this archive)

## Reproduce the results

From `<checkout>`:

    python code/main.py             # writes output.csv, code/traces/agent_traces.jsonl, code/evaluation/usage_report.md
    python code/evaluation/main.py  # re-checks output.csv and writes code/evaluation/evaluation.md

`python code/check_samples.py` compares the allocations with the 37 worked sample plans (37 of 37 match). `python code/check_proposals.py` compares where proposed tests appear (37 of 37 match).

## How the agent works

1. `data.py` loads one case: its scopes, ad limits, deliveries, outcome and secondary reports. Anything with a `reported_on`, `effective_on` or delivery date after `as_of` is dropped, so later data cannot leak in.
2. `planner.py` computes the primary and secondary metrics for each ad and placement from raw counts. When several snapshots exist, it uses the newest one visible at the cutoff. A secondary rate that is pending or missing never counts as a pass. It excludes ineligible scopes, other brands' ads and ads that miss the limit.
3. Allocation depends on the objective: lowest cost per outcome, most confirmed outcomes, or highest net value per dollar. Money is capped by the scope cap, the ad limit and the remaining budget. Budget the evidence does not support stays unallocated.
4. Special cases handled in code: per-ad contribution values written in the question text, signed contribution terms in ad limits, full-budget reservations (pick at most one, projected outcomes rounded down), and an extra live-mode misroute check when the question demands one.
5. `proposals.py` fills templates for creative recommendations and proposed A/B tests only when the question asks for them. It picks the video segment with the most CTA clicks per 100 playbacks, cites its timestamp and report ID, and for priced tests compares the cost of both arms with the budget left after rollout.

## How comparisons are used

Completed comparisons from `ab_tests.sqlite` visible at `as_of` are reported with both arms' cost and secondary results, and what was varied and held fixed. Where more evidence would help, a future test is proposed with its arms, what changes, what stays fixed and a decision rule. The proposal never changes today's allocation.

## How the evaluator reviews decisions

`evaluation/main.py` does not import the planner. It reads `output.csv` and the raw databases and checks for every case: the header and row count, valid JSON arrays, allocations plus unallocated budget equal the request budget, funded scopes are eligible and belong to the case, funded ads belong to the client's campaign, scope caps and ad limits hold, funded placements have a confirmed pass on the secondary limit, and every cited source exists and was published on or before `as_of`. Verdicts are in `evaluation/evaluation.md`.

## Costs and reproducibility

The run makes no model calls, so there are no tokens, no API cost and no nondeterminism. See `evaluation/usage_report.md`. Scored agent traces are in `traces/agent_traces.jsonl`.

## Known limits

- The evaluator checks validity, not optimality. Plan quality was checked against the 37 worked samples only.
- How `incentive_cost_usd` enters net value, and ranking net value per dollar, are assumptions from few samples.
- Creative and test text comes from templates. Images and video pixels are not interpreted. Only timestamps, CTA rates and ad copy are used.
- Rationales are generic. They do not yet answer every extra ask in a question (for example stress tests or remaining room).
- `fits_deadline` is not computed.
- An AI chat assistant helped write this code. That use is recorded in `log.txt`.