import csv
import json
import os
from data import load_requests, DATASET
from planner import plan

samples = load_requests("sample_marketing_requests.csv")
with open(os.path.join(DATASET, "sample_output.csv"), encoding="utf-8", newline="") as f:
    official = {r["case_id"]: r for r in csv.DictReader(f)}


def to_map(allocs):
    return {(a["ad_variant_id"], a["scope"]["scope_id"]): round(float(a["allocation_usd"]), 2)
            for a in allocs}


good = 0
bad = []
for req in samples:
    mine = plan(req)
    mine_map = to_map(mine["allocations"])
    their_row = official[req["case_id"]]
    their_map = to_map(json.loads(their_row["allocations_json"]))
    if mine_map == their_map:
        good += 1
    else:
        bad.append((req["case_id"], req["objective"], mine_map, their_map))

print(f"Matching allocations: {good} of {len(samples)}")
for case_id, obj, mine_map, their_map in bad[:10]:
    print("\n", case_id, "| objective:", obj)
    print("   mine  :", mine_map)
    print("   theirs:", their_map)