"""Template-based proposals: creative recommendations and proposed A/B tests. No AI involved."""
import re
from data import query, visible

ASK = re.compile(
    r"(propos\w*|sketch|draft|design|recommend|specify|outline)\b[^.?]{0,90}?\b(test|comparison|experiment|A/B)"
    r"|follow-?up|next test|future test|how would you test|clean comparison|testable|test next",
    re.I)


def human(s):
    return (s or "").replace("_", " ")


def seconds_label(ms):
    s = ms / 1000
    m = int(s // 60)
    rest = s - 60 * m
    if abs(rest - round(rest)) < 1e-9:
        return f"{m:02d}:{int(round(rest)):02d}"
    return f"{m:02d}:{rest:04.1f}"


def metric_label(req):
    if req["objective"] == "net_value":
        return "net value"
    if req["objective"] == "max_confirmed_outcomes":
        return "confirmed " + human(req["success_event"]) + "s"
    return "cost per " + human(req["success_event"])


def side(op):
    return "at or below" if op == "<=" else "at or above"


def per_arm_price(q):
    m = re.search(r"\$(\d+(?:\.\d+)?)[^.$]{0,40}?(?:for each|per|each)[\s-]arm", q)
    if not m:
        m = re.search(r"(?:for each|per|each)[\s-]arm[^.$]{0,40}?\$(\d+(?:\.\d+)?)", q)
    return float(m.group(1)) if m else None


def best_segment(deliveries, as_of):
    """Video segment with the highest CTA clicks per 100 playbacks (not the opening)."""
    best, opening = None, None
    for d in deliveries:
        rows = query("video_segment_metrics.sqlite",
                     "SELECT * FROM video_segment_metrics WHERE delivery_id=?",
                     (d["delivery_id"],))
        for r in rows:
            if (not visible(r["reported_on"], as_of) or not r["playbacks_at_start"]
                    or r["cta_clicks"] is None):
                continue
            rate = 100 * r["cta_clicks"] / r["playbacks_at_start"]
            if r["segment_start_ms"] == 0:
                opening = rate if opening is None else opening
            elif best is None or rate > best[1]:
                best = (r, rate)
    if best is None:
        return None
    return best[0], best[1], opening


def build_proposals(req, scopes, allocations, left, cands):
    """Returns (creative, comparisons, evidence_refs, note_for_rationale)."""
    q = req["question"]
    if not ASK.search(q) or re.search(r"only if", q, re.I):
        return [], [], [], ""

    if allocations:
        top = max(allocations, key=lambda a: a["allocation_usd"])
        base_ad, sid = top["ad_variant_id"], top["scope"]["scope_id"]
    elif cands:
        base_ad, sid = cands[0]["ad_id"], cands[0]["scope"]["scope_id"]
    else:
        return [], [], [], ""
    scope = next((s for s in scopes if s["scope_id"] == sid), None)
    if scope is None:
        return [], [], [], ""
    dels = [d for d in scope["deliveries"] if d["ad_id"] == base_ad]
    ad = dels[0]["ad"] if dels and dels[0]["ad"] else None
    region = scope.get("region") or scope.get("country")

    refs, creative = [], []
    seg = None
    if re.search(r"opening|timestamp|segment|video|playback|clip", q, re.I):
        seg = best_segment(dels, req["as_of"])

    if seg:
        row, rate, open_rate = seg
        window = f"{seconds_label(row['segment_start_ms'])}–{seconds_label(row['segment_end_ms'])}"
        reason = (f"That segment drew {row['cta_clicks']} CTA clicks from "
                  f"{row['playbacks_at_start']} playbacks ({rate:.2f} per 100)")
        reason += (f", versus {open_rate:.2f} per 100 in the current opening."
                   if open_rate is not None else ".")
        creative = [{"ad_variant_id": base_ad, "element": "video opening",
                     "reference": window,
                     "proposed_change": f"Open the video with the {window} segment "
                                        f"instead of the current opening.",
                     "reason": reason, "source_id": row["segment_report_id"]}]
        refs.append({"source_id": row["segment_report_id"],
                     "detail": f"Segment {window} drew {row['cta_clicks']} CTA clicks "
                               f"from {row['playbacks_at_start']} playbacks"})
        varied = ["opening scene"]
        arms = ["Current opening", f"Opening with the {window} segment first"]
        fixed_extra = ["copy", "call to action"]
    elif ad:
        parts = re.split(r"(?<=[.!?])\s+", ad["ad_copy"].strip())
        last = parts[-1]
        creative = [{"ad_variant_id": base_ad, "element": "closing line of the copy",
                     "reference": last,
                     "proposed_change": f"Close with a line that names the qualifying action: "
                                        f"{human(req['success_event'])}.",
                     "reason": "Ties the copy to the outcome counted for this client.",
                     "source_id": base_ad}]
        refs.append({"source_id": base_ad,
                     "detail": "Ad copy and call to action this recommendation builds on"})
        varied = ["closing line of the copy"]
        arms = [f"Current {base_ad} copy", f"{base_ad} with the action-naming closing line"]
        fixed_extra = ["video or image", "call to action"]
    else:
        return [], [], [], ""

    limit = float(req["secondary_limit_pct"])
    comparison = {
        "status": "proposed", "comparison_id": None, "arms": arms, "varied": varied,
        "held_fixed": [f"{region} audience", "placement", "offer", "delivery dates",
                       "spend per arm"] + fixed_extra,
        "decision_rule": (f"Switch if the edit improves {metric_label(req)} and "
                          f"{human(req['secondary_metric'])} stays {side(req['secondary_operator'])} "
                          f"{limit:g}% after both arms settle. Otherwise keep the current version."),
    }

    note = ""
    price = per_arm_price(q)
    if price is not None:
        fee = re.search(r"\$(\d+(?:\.\d+)?)\s*(?:one-time|setup|set-up)?\s*fee", q, re.I)
        est = round(2 * price + (float(fee.group(1)) if fee else 0), 2)
        available = round(left, 2)
        fits = est <= available
        comparison["estimated_cost_usd"] = est
        comparison["available_for_test_usd"] = available
        comparison["fits_budget"] = fits
        if fits:
            note = (f"The two-arm test costs ${est:g} against ${available:g} left after the "
                    f"rollout, leaving ${round(available - est, 2):g} spare.")
        else:
            note = (f"The two-arm test costs ${est:g} but only ${available:g} remains after "
                    f"the rollout, ${round(est - available, 2):g} short, so defer it.")
    return creative, [comparison], refs, note