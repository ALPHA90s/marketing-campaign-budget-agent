"""Planner: pure code, no AI. Builds allocations, metrics, comparisons, evidence."""
import re
import math
from data import load_case, query, visible
from proposals import build_proposals


def newest(rows):
    """Reports can be repeated snapshots; use the newest visible one."""
    return max(rows, key=lambda r: r["reported_on"]) if rows else None
def money(x):
    return float(x) if x not in (None, "") else 0.0


def unit_values(req):
    """Per-ad contribution stated in the question, e.g. '$22 per qualifying unit for ad_09'."""
    found = {}
    pattern = r"\$(\d+(?:\.\d+)?)(?:\s+per\s+[\w\- ]+?)?\s+for\s+(ad_\d+)"
    for m in re.finditer(pattern, req["question"]):
        found[m.group(2)] = float(m.group(1))
    return found


def primary_value(c, req):
    """The number the client wants to improve, per the request's objective."""
    if c["outcomes"] is None:
        return None
    obj = req["objective"]
    if obj == "cost_per_outcome":
        return c["cost"]
    if obj == "max_confirmed_outcomes":
        return c["outcomes"]
    if obj == "net_value":
        per_ad = unit_values(req)
        if c["ad_id"] in per_ad:
            unit = per_ad[c["ad_id"]]  # already reflects returns and credits
        else:
            signed = limit_contribution(c)
            if signed is not None:
                unit = signed - money(req["incentive_cost_usd"])
            elif req["outcome_value_usd"] not in (None, ""):
                unit = money(req["outcome_value_usd"]) - money(req["incentive_cost_usd"])
            else:
                return None
        return round(c["outcomes"] * unit - c["spend"], 2)
    return None

def rank_key(c, req):
    """Smaller sorts first. Cost objectives: cheapest first. Net value: best return per dollar."""
    v = primary_value(c, req)
    if req["objective"] == "net_value":
        return -(v / c["spend"]) if c["spend"] else 0
    return c["cost"]

def limit_contribution(c):
    """Signed contribution per order, from the newest visible ad limit that states one."""
    best = None
    for l in c["scope"]["ad_limits"]:
        if l["ad_id"] != c["ad_id"]:
            continue
        m = re.search(r"[Cc]ontribution(?: is|:)?\s*\$(\d+(?:\.\d+)?)", l["reason"] or "")
        if m and (best is None or (l["effective_on"] or "") > best[0]):
            best = (l["effective_on"] or "", float(m.group(1)))
    return best[1] if best else None


def is_reservation(req):
    return bool(re.search(r"full[- ]budget alternatives|use at most one",
                          req["question"], re.I))


def pick_reservation(cands, req, budget):
    """Reservation cases: each ad is a full-price alternative; pick at most one."""
    incentive = money(req["incentive_cost_usd"])
    best = None
    for c in cands:
        contrib = limit_contribution(c)
        prices = [l for l in c["scope"]["ad_limits"]
                  if l["ad_id"] == c["ad_id"] and l["max_spend_usd"] is not None]
        if contrib is None or not prices or not c["spend"] or c["outcomes"] is None:
            continue
        price = max(prices, key=lambda l: l["effective_on"] or "")["max_spend_usd"]
        projected = math.floor(price * c["outcomes"] / c["spend"] + 1e-9)
        c["projected"] = projected
        c["projected_net"] = round(projected * (contrib - incentive) - price, 2)
        if (c["meets"] is True and price <= budget and c["projected_net"] > 0
                and (best is None or c["projected_net"] > best["projected_net"])):
            best = c
    return [best] if best else []

def pooled_metrics(deliveries, req):
    spend = 0.0
    outcomes, outcomes_ok = 0, True
    num, den, sec_ok = 0, 0, True
    saw_secondary = False
    refs = []
    for d in deliveries:
        spend += d["spend_usd"] or 0
        o = newest([r for r in d["outcomes"] if r["event"] == req["success_event"]])
        if o is None or o["count"] is None:
            outcomes_ok = False
        else:
            outcomes += o["count"]
            refs.append({"source_id": o["report_id"],
                         "detail": f"{d['ad_id']} produced {o['count']} {req['success_event']} "
                                   f"on {d['delivery_id']}"})
        sec_rows = [r for r in d["secondary"] if r["metric"] == req["secondary_metric"]]
        saw_secondary = saw_secondary or bool(sec_rows)
        known = newest([r for r in sec_rows
                        if r["numerator"] is not None and r["denominator"]])
        if known is None:
            sec_ok = False
            pend = newest(sec_rows)
            if pend:
                refs.append({"source_id": pend["report_id"],
                             "detail": f"{req['secondary_metric']} for {d['delivery_id']} "
                                       f"was not yet available at the cutoff"})
        else:
            num += known["numerator"]
            den += known["denominator"]
            refs.append({"source_id": known["report_id"],
                         "detail": f"{d['delivery_id']} had {known['numerator']} of "
                                   f"{known['denominator']} for {req['secondary_metric']}"})

    cost = round(spend / outcomes, 2) if outcomes_ok and outcomes else None
    sec_value = round(100 * num / den, 2) if sec_ok and den else None
    limit = float(req["secondary_limit_pct"])
    if sec_value is None:
        meets = None
    elif req["secondary_operator"] == "<=":
        meets = sec_value <= limit
    else:
        meets = sec_value >= limit

    # Extra safety check: some questions also demand zero live-mode misroutes
    if ("misroute" in req["question"].lower()
            and req["secondary_metric"] != "live_mode_misrouting_rate"):
        for d in deliveries:
            mr = newest([r for r in d["secondary"]
                         if r["metric"] == "live_mode_misrouting_rate"
                         and r["numerator"] is not None])
            if mr is None:
                continue
            
            else:
                refs.append({"source_id": mr["report_id"],
                             "detail": f"{d['delivery_id']} had {mr['numerator']} live-mode "
                                       f"misroutes out of {mr['denominator']}"})
                if mr["numerator"] > 0:
                    meets = False

    sec_status = "confirmed" if sec_value is not None else (
        "pending" if saw_secondary else "unavailable")
    return {"spend": spend, "outcomes": outcomes if outcomes_ok else None,
            "cost": cost, "sec_value": sec_value, "sec_status": sec_status,
            "meets": meets, "refs": refs}

def metrics_entry(c, req):
    limit = float(req["secondary_limit_pct"])
    obj = req["objective"]
    val = primary_value(c, req)
    status = "confirmed" if val is not None else "unavailable"
    if "projected_net" in c:
        val, status = c["projected_net"], "projected"
    entry = {
        "ad_variant_id": c["ad_id"],
        "scope": {"scope_id": c["scope"]["scope_id"]},
        "spend_usd": c["spend"],
        "qualifying_outcomes": c["outcomes"],
        "primary": {"name": obj, "value": val,
                    "unit": "count" if obj == "max_confirmed_outcomes" else "USD",
                    "status": status},
        "secondary": {"name": req["secondary_metric"], "value": c["sec_value"],
                      "unit": "percent", "status": c["sec_status"],
                      "operator": req["secondary_operator"],
                      "limit": int(limit) if limit == int(limit) else limit,
                      "meets_limit": c["meets"]},
    }
    if "projected" in c:
        entry["projected_outcomes"] = c["projected"]
    return entry

def build_comparisons(scopes, req):
    as_of = req["as_of"]
    by_delivery = {}
    for s in scopes:
        for d in s["deliveries"]:
            by_delivery[d["delivery_id"]] = (d, s)
    if not by_delivery:
        return [], []
    marks = ",".join("?" * len(by_delivery))
    rows = [r for r in query("ab_tests.sqlite",
                             f"SELECT * FROM ab_tests WHERE delivery_id IN ({marks})",
                             tuple(by_delivery))
            if visible(r["reported_on"], as_of)]
    groups = {}
    for r in rows:
        groups.setdefault(r["comparison_id"], []).append(r)
    out, refs = [], []
    for cid, arms in groups.items():
        parts = []
        for a in arms:
            d, s = by_delivery[a["delivery_id"]]
            m = pooled_metrics([d], req)
            parts.append(f"{a['arm_id']} ({d['ad_id']}, {s['region'] or s['country']}): "
                         f"cost per outcome {m['cost']}, {req['secondary_metric']} "
                         f"{m['sec_value']} ({m['sec_status']}), "
                         f"meets limit: {m['meets']}")
        out.append({"status": "analyzed", "comparison_id": cid,
                    "arms": [a["arm_id"] for a in arms],
                    "varied": [arms[0]["changed_element"]],
                    "held_fixed": [arms[0]["held_fixed"]],
                    "finding": " | ".join(parts)})
        refs.append({"source_id": cid, "detail": "Completed comparison used to explain results"})
    return out, refs


def plan(req):
    scopes = load_case(req)
    budget = float(req["budget_usd"])

    cands = []
    for s in scopes:
        if not s["eligible"]:
            continue
        by_ad = {}
        for d in s["deliveries"]:
            ad = d["ad"]
            if ad and ad["ad_source"] == "campaign" and ad["campaign_id"] == req["campaign_id"]:
                by_ad.setdefault(d["ad_id"], []).append(d)
        for ad_id, dels in by_ad.items():
            m = pooled_metrics(dels, req)
            m.update(ad_id=ad_id, scope=s)
            cands.append(m)

        usable = [c for c in cands
              if c["meets"] is True and c["cost"] is not None
              and primary_value(c, req) is not None
              and not (req["objective"] == "net_value" and primary_value(c, req) <= 0)]
        usable.sort(key=lambda c: rank_key(c, req))

        if is_reservation(req):
            usable = pick_reservation(cands, req, budget)

    left = budget
    used = {}
    allocations = []
    refs = [{"source_id": req["case_id"],
             "detail": f"${budget:g} budget and {req['secondary_operator']} "
                       f"{req['secondary_limit_pct']}% limit on {req['secondary_metric']}"}]
    for c in usable:
        s = c["scope"]
        sid = s["scope_id"]
        caps = [left]
        cap_notes = []
        if s["max_spend_usd"] is not None:
            caps.append(s["max_spend_usd"] - used.get(sid, 0))
            cap_notes.append({"source_id": sid,
                              "detail": f"Scope spend cap ${s['max_spend_usd']:g}"})
        limits = [l for l in s["ad_limits"]
                  if l["ad_id"] == c["ad_id"] and l["max_spend_usd"] is not None]
        if limits:
            latest = max(limits, key=lambda l: l["effective_on"] or "")
            caps.append(latest["max_spend_usd"])
            cap_notes.append({"source_id": latest["limit_id"],
                              "detail": f"{c['ad_id']} capped at ${latest['max_spend_usd']:g}"})
        amt = round(min(caps), 2)
        if amt <= 0:
            continue
        allocations.append({"ad_variant_id": c["ad_id"],
                            "scope": {"scope_id": sid},
                            "allocation_usd": amt})
        used[sid] = used.get(sid, 0) + amt
        left = round(left - amt, 2)
        refs.extend(c["refs"])
        refs.extend(cap_notes)

    # Also cite evidence behind candidates that were NOT funded (explains the decision)
    funded = {(a["ad_variant_id"], a["scope"]["scope_id"]) for a in allocations}
    for c in cands:
        if (c["ad_id"], c["scope"]["scope_id"]) not in funded:
            refs.extend(c["refs"])

    comparisons, cmp_refs = build_comparisons(scopes, req)
    refs.extend(cmp_refs)
    creative, prop_comparisons, prop_refs, note = build_proposals(
        req, scopes, allocations, left, cands)
    comparisons = comparisons + prop_comparisons
    refs.extend(prop_refs)

    seen, unique_refs = set(), []
    for r in refs:
        key = (r["source_id"], r["detail"])
        if key not in seen:
            seen.add(key)
            unique_refs.append(r)

    blocked = [c for c in cands if c["meets"] is False]
    pending = [c for c in cands if c["meets"] is None]
    rationale = (f"Funded {len(allocations)} placement(s) with the lowest confirmed "
                 f"{req['objective']} that meet the {req['secondary_metric']} limit "
                 f"({req['secondary_operator']} {req['secondary_limit_pct']}%). "
                 f"{len(blocked)} placement(s) missed the limit and {len(pending)} lacked "
                 f"confirmed evidence at the {req['as_of']} cutoff, so they were not funded. "
                 f"${left:g} stays unallocated because no further eligible placement had "
                 f"capacity.")

    return {"allocations": allocations, "unallocated": left,
            "metrics": [metrics_entry(c, req) for c in cands],
            "creative": creative, "comparisons": comparisons,
            "evidence": unique_refs, "rationale": (rationale + " " + note).strip(), "candidates": cands}