import csv
import json
import os
from data import load_requests, DATASET
from planner import plan


def has_prop(comparisons):
    return any(c.get("status") == "proposed" for c in comparisons)


samples = load_requests("sample_marketing_requests.csv")
with open(os.path.join(DATASET, "sample_output.csv"), encoding="utf-8", newline="") as f:
    official = {r["case_id"]: r for r in csv.DictReader(f)}

agree, miss = 0, []
for r in samples:
    theirs = has_prop(json.loads(official[r["case_id"]]["comparisons_json"]))
    mine = has_prop(plan(r)["comparisons"])
    if theirs == mine:
        agree += 1
    else:
        miss.append((r["case_id"], "official has test" if theirs else "I added an extra test"))
print(f"Samples where test-or-no-test matches the official plan: {agree} of {len(samples)}")
for m in miss:
    print("  ", m)

allr = load_requests("marketing_requests.csv")
n = sum(1 for r in allr if has_prop(plan(r)["comparisons"]))
print(f"All 500 cases: proposed tests added in {n}")

p = plan(next(r for r in samples if r["case_id"] == "case_01"))
print("\ncase_01 creative:", json.dumps(p["creative"], ensure_ascii=False))
print("case_01 rationale:", p["rationale"])