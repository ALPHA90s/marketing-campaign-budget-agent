"""Loads everything we are allowed to know about one case (nothing after as_of)."""
import csv
import os
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATASET = os.path.join(ROOT, "dataset")


def query(db, sql, args=()):
    con = sqlite3.connect(os.path.join(DATASET, db))
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def load_requests(filename="marketing_requests.csv"):
    with open(os.path.join(DATASET, filename), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def visible(date, as_of):
    """A record is usable only if it was published on or before as_of."""
    return date is None or date <= as_of


def load_case(req):
    as_of = req["as_of"]
    scopes = query("case_scopes.sqlite",
                   "SELECT * FROM case_scopes WHERE case_id=?", (req["case_id"],))
    for s in scopes:
        sid = s["scope_id"]
        s["ad_limits"] = [
            l for l in query("ad_limits.sqlite",
                             "SELECT * FROM ad_limits WHERE scope_id=?", (sid,))
            if visible(l["reported_on"], as_of) and visible(l["effective_on"], as_of)
        ]
        s["deliveries"] = []
        for d in query("delivery_report.sqlite",
                       "SELECT * FROM delivery_report WHERE scope_id=?", (sid,)):
            if not visible(d["delivery_date"], as_of):
                continue
            did = d["delivery_id"]
            ads = query("ads.sqlite", "SELECT * FROM ads WHERE ad_id=?", (d["ad_id"],))
            d["ad"] = ads[0] if ads else None
            d["outcomes"] = [
                r for r in query("outcome_reports.sqlite",
                                 "SELECT * FROM outcome_reports WHERE delivery_id=?", (did,))
                if visible(r["reported_on"], as_of)
            ]
            d["secondary"] = [
                r for r in query("secondary_reports.sqlite",
                                 "SELECT * FROM secondary_reports WHERE delivery_id=?", (did,))
                if visible(r["reported_on"], as_of)
            ]
            s["deliveries"].append(d)
    return scopes