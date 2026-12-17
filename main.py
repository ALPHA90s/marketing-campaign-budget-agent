"""Generates output.csv, agent traces and the usage report for all scored requests."""
import csv
import json
import os
import time
from data import load_requests, ROOT
from planner import plan

HERE = os.path.dirname(os.path.abspath(__file__))
HEADER = ["case_id", "allocations_json", "unallocated_budget_usd",
          "decision_metrics_json", "creative_recommendations_json",
          "comparisons_json", "evidence_refs_json", "rationale"]


def j(x):
    return json.dumps(x, separators=(",", ":"), ensure_ascii=False)


def trace_for(req, p):
    """A compact record of what the agent retrieved and decided for one case."""
    cands = []
    for c in p["candidates"]:
        cands.append({
            "ad_id": c["ad_id"], "scope_id": c["scope"]["scope_id"],
            "spend_usd": c["spend"], "outcomes": c["outcomes"], "cost": c["cost"],
            "secondary_value": c["sec_value"], "secondary_status": c["sec_status"],
            "meets_limit": c["meets"], "projected_net": c.get("projected_net"),
            "evidence_ids": [r["source_id"] for r in c["refs"]],
        })
    return {
        "case_id": req["case_id"], "as_of": req["as_of"], "objective": req["objective"],
        "budget_usd": req["budget_usd"],
        "steps": ["load scopes, deliveries and reports published on or before as_of",
                  "compute primary and secondary metrics per ad and placement",
                  "apply eligibility, secondary limit, spend caps and ad limits",
                  "allocate by objective, leave unsupported budget unallocated",
                  "add completed comparisons and proposed tests where asked"],
        "candidates": cands, "allocations": p["allocations"],
        "unallocated_usd": p["unallocated"],
        "proposed_tests": sum(1 for c in p["comparisons"] if c.get("status") == "proposed"),
    }


def write_usage_report(n, seconds):
    text = f"""# Token usage and cost report

Source: the final full-dataset run of `python code/main.py`, which produced the submitted `output.csv`.

| Item | Value |
| --- | --- |
| Requests in the run | {n} |
| Model providers and model names used | None |
| Model calls | 0 |
| Input tokens | 0 |
| Output tokens | 0 |
| Total tokens | 0 |
| Average tokens per request | 0 |
| Estimated total cost | $0.00 |
| Estimated cost per request | $0.00 |
| Run time | {seconds:.1f} seconds |

The agent is deterministic Python code: it reads the SQLite reports, applies the as_of cutoff, computes metrics, allocates budget and fills templates for creative and test proposals. It makes no model calls, so the run has no token usage, no API cost and no nondeterminism.

An AI chat assistant was used while building the solution. That use is recorded in `log.txt` and is not part of this run.
"""
    with open(os.path.join(HERE, "evaluation", "usage_report.md"), "w",
              encoding="utf-8", newline="\n") as f:
        f.write(text)


def main():
    start = time.time()
    requests = load_requests("marketing_requests.csv")
    os.makedirs(os.path.join(HERE, "traces"), exist_ok=True)
    out_path = os.path.join(ROOT, "output.csv")
    trace_path = os.path.join(HERE, "traces", "agent_traces.jsonl")
    with open(out_path, "w", encoding="utf-8", newline="") as f, \
         open(trace_path, "w", encoding="utf-8", newline="\n") as tf:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        for i, req in enumerate(requests, 1):
            p = plan(req)
            w.writerow([req["case_id"], j(p["allocations"]), f"{p['unallocated']:g}",
                        j(p["metrics"]), j(p["creative"]), j(p["comparisons"]),
                        j(p["evidence"]), p["rationale"]])
            tf.write(j(trace_for(req, p)) + "\n")
            if i % 100 == 0:
                print(f"{i} cases done")
    write_usage_report(len(requests), time.time() - start)
    print(f"Wrote {len(requests)} rows to {out_path}")
    print("Wrote traces to code/traces/agent_traces.jsonl")
    print("Wrote code/evaluation/usage_report.md")


if __name__ == "__main__":
    main()