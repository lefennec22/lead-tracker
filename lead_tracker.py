"""
Lead Tracker - Step 2: Dedupe, Funnel and Event Attribution
-----------------------------------------------------------
Reads the files made by generate_data.py and:
  1. dedupes the event lists into one record per lead (matched on email,
     ignoring capitals and spaces), keeping every event touch
  2. credits each lead to its FIRST event (first touch), and also splits
     each opportunity across every event the lead attended before it was
     created (multi-touch), so overlap between events is visible
  3. rebuilds each lead's path through the funnel:
        Potential lead -> SDR -> BDR -> Sent to sales -> Sales review
        -> Opportunity, or Sent back to BDR (and possibly resubmitted)
  4. flags process and data problems, and scores itself against the
     answer key of planted problems

Run it from a terminal in this folder:
    python3 lead_tracker.py                 full run
    python3 lead_tracker.py some@email.com  full run + one lead's history

Writes into an "output" folder:
    leads.csv               one row per unique lead: events, current stage, opportunity
    lead_touches.csv        one row per lead per event attended
    funnel_summary.csv      how many leads reached each stage, and conversion
    event_performance.csv   each event: leads, funnel, pipeline (first and multi-touch), cost
    event_overlap.csv       how many leads each pair of events shares
    send_backs.csv          why sales sent leads back, the estimated values, and what happened next
    send_back_details.csv   every send-back: lead, estimated value, reason, what happened next
    rep_performance.csv     each SDR, BDR and AE: volume, conversion, estimated value
                            passed on, and the opportunity value that came from it
    exceptions.csv          every flag, with the check that raised it

Uses only the Python standard library - nothing to install.
"""

import csv
import os
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date

DATA_DIR, OUT_DIR = "data", "output"
AS_OF = date(2026, 11, 30)          # must match generate_data.py

# --- Service levels (change them here) --------------------------------------
SALES_REVIEW_SLA_DAYS = 7           # sales should review a lead within 7 days
BDR_FOLLOW_UP_SLA_DAYS = 14         # BDR should call a passed lead within 14 days
MAX_SEND_BACKS = 2                  # 3 or more send-backs gets flagged
FIRST_CALL_WINDOW_DAYS = 30         # uncalled leads older than this count as dropped


def read_csv(name):
    with open(os.path.join(DATA_DIR, name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(name, rows, fields=None):
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, name)
    fields = fields or (list(rows[0].keys()) if rows else ["none"])
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"  {path:<30} {len(rows):>6} rows")


def norm_email(e):
    return (e or "").strip().lower()


def pct(a, b):
    return round(a / b * 100, 1) if b else 0.0


events = read_csv("events.csv")
ev_by_id = {e["event_id"]: e for e in events}
ev_order = {e["event_id"]: i for i, e in enumerate(events)}
team = {t["rep_id"]: t for t in read_csv("team.csv")}
scans = read_csv("event_leads.csv")
activity = read_csv("lead_activity.csv")

exceptions = []


def flag(lead_id, email, check, detail, scan_id="", kind="Process", action=""):
    exceptions.append({"lead_id": lead_id, "email": email, "check_type": kind,
                       "check": check, "scan_id": scan_id, "detail": detail,
                       "action_needed": action})


# ---------------------------------------------------------------------------
# 1. Dedupe event lists into leads
# ---------------------------------------------------------------------------
by_email = defaultdict(list)
for s in sorted(scans, key=lambda r: (r["scan_date"], ev_order[r["event_id"]], r["scan_id"])):
    e = norm_email(s["email"])
    if "@" not in e:
        flag("", s["email"], "Missing or invalid email",
             f"Scan {s['scan_id']} ({s['first_name']} {s['last_name']}, {s['company']}) at "
             f"{ev_by_id[s['event_id']]['event_name']} can't be matched to a lead.",
             s["scan_id"], "Data", "Find the email (badge scan or registration) and re-upload")
        continue
    by_email[e].append(s)

leads = {}                           # email -> lead record
for i, (email, rows) in enumerate(sorted(by_email.items(), key=lambda kv: (
        kv[1][0]["scan_date"], ev_order[kv[1][0]["event_id"]], kv[1][0]["scan_id"]))):
    first = rows[0]
    touches = []
    for r in rows:                  # one touch per event (a person scanned twice counts once)
        if r["event_id"] not in [t["event_id"] for t in touches]:
            touches.append(r)
    leads[email] = {
        "lead_id": f"L{i + 1:05d}", "email": email,
        "name": f"{first['first_name']} {first['last_name']}", "company": first["company"],
        "title": first["title"], "region": first["region"],
        "first_event": first["event_id"], "first_date": date.fromisoformat(first["scan_date"]),
        "touches": touches, "scan_ids": [r["scan_id"] for r in rows],
        "merged_rows": len(rows),
    }

# Same name and company under different emails: probably one person. Flag for
# review instead of merging - two people can share a name.
by_person = defaultdict(list)
for L in leads.values():
    by_person[(L["name"].lower(), L["company"].lower())].append(L)
for group in by_person.values():
    if len(group) > 1:
        group.sort(key=lambda L: L["lead_id"])
        for L in group[1:]:
            flag(L["lead_id"], L["email"], "Possible duplicate person (same name and company)",
                 f"{L['name']} ({L['company']}) also appears as {group[0]['lead_id']} "
                 f"({group[0]['email']}). Review before merging.",
                 ";".join(L["scan_ids"]), "Data",
                 "Confirm it's the same person, then merge the two leads in the CRM")

# ---------------------------------------------------------------------------
# 2. Rebuild each lead's funnel path from its activity
# ---------------------------------------------------------------------------
acts = defaultdict(list)
for a in activity:
    e = norm_email(a["email"])
    if e not in leads:
        flag("", a["email"], "Activity for unknown lead",
             f"{a['step']} on {a['activity_date']} doesn't match any event lead.", kind="Data",
             action="Check the email on the activity in the CRM")
        continue
    a["date"] = date.fromisoformat(a["activity_date"])
    acts[e].append(a)


def status_of(history, first_date):
    if not history:
        if (AS_OF - first_date).days > FIRST_CALL_WINDOW_DAYS:
            return "Potential lead - never called (dropped)"
        return "Potential lead - waiting for first call"
    last = history[-1]
    step, outcome = last["step"], last["outcome"]
    if step == "SDR call":
        if outcome.startswith("Qualified"):
            return "BDR - to be worked"
        return "Closed - SDR disqualified" if outcome == "Disqualified" else "SDR - working"
    if step == "BDR call":
        return "Closed - BDR disqualified" if outcome == "Disqualified" else "Sales - awaiting review"
    if step == "Sent to sales":
        return "Sales - awaiting review"
    if step == "Sales review":
        return "Sent back to BDR" if outcome.startswith("Sent back") else "Sales - accepted"
    if step == "Opportunity created":
        return "Opportunity"
    return step


for email, L in leads.items():
    h = sorted(acts.get(email, []), key=lambda a: (a["date"], a["activity_id"]))
    L["history"] = h
    steps = [a["step"] for a in h]
    L["sdr_called"] = "SDR call" in steps
    L["passed_to_bdr"] = any(a["step"] == "SDR call" and a["outcome"].startswith("Qualified") for a in h)
    L["bdr_called"] = "BDR call" in steps
    L["times_sent"] = steps.count("Sent to sales")
    L["send_backs"] = sum(1 for a in h if a["step"] == "Sales review" and a["outcome"].startswith("Sent back"))
    L["accepted"] = sum(1 for a in h if a["step"] == "Sales review" and a["outcome"] == "Accepted")
    opp = next((a for a in h if a["step"] == "Opportunity created"), None)
    L["opp_id"] = opp["opportunity_id"] if opp else ""
    L["opp_amount"] = float(opp["opportunity_amount"]) if opp else 0.0
    L["opp_date"] = opp["date"] if opp else None
    L["status"] = status_of(h, L["first_date"])
    L["first_call"] = next((a["date"] for a in h if a["step"] == "SDR call"), None)
    L["owner"] = h[-1]["rep_id"] if h else ""
    L["last_date"] = h[-1]["date"] if h else L["first_date"]

    # --- process checks ---
    lid = L["lead_id"]
    if h and h[0]["date"] < L["first_date"]:
        flag(lid, email, "Activity dated before first event",
             f"{h[0]['step']} on {h[0]['date']} is before the lead's first event on "
             f"{L['first_date']}.", kind="Data", action="Correct the activity date in the CRM")
    if L["status"] == "Sales - awaiting review" and (AS_OF - L["last_date"]).days > SALES_REVIEW_SLA_DAYS:
        flag(lid, email, f"Sales review overdue (over {SALES_REVIEW_SLA_DAYS} days)",
             f"Sent to sales {L['last_date']}, no review after {(AS_OF - L['last_date']).days} days.",
             action="Sales manager to assign a reviewer and review now")
    if L["status"] == "BDR - to be worked" and (AS_OF - L["last_date"]).days > BDR_FOLLOW_UP_SLA_DAYS:
        flag(lid, email, f"BDR follow-up overdue (over {BDR_FOLLOW_UP_SLA_DAYS} days)",
             f"Passed to BDR {L['last_date']}, no BDR call after {(AS_OF - L['last_date']).days} days.",
             action="BDR manager to assign and call")
    bdr_quals = sum(1 for a in h if a["step"] == "BDR call" and a["outcome"].startswith("Qualified"))
    if L["times_sent"] > bdr_quals:
        flag(lid, email, "Sent to sales without BDR qualification",
             f"Sent to sales {L['times_sent']} time(s) with {bdr_quals} BDR qualification call(s).",
             action="BDR to complete qualification; check the hand-off process")
    if opp and L["accepted"] == 0:
        flag(lid, email, "Opportunity created without sales acceptance",
             f"{L['opp_id']} (${L['opp_amount']:,.0f}) created with no sales review accepting the lead.",
             action="Sales manager to confirm the opportunity is qualified")
    if L["send_backs"] > MAX_SEND_BACKS:
        flag(lid, email, f"Sent back to BDR {MAX_SEND_BACKS + 1}+ times",
             f"Sales sent this lead back {L['send_backs']} times.",
             action="BDR and sales managers to agree on next step: opportunity or close")

# ---------------------------------------------------------------------------
# 3. Funnel summary
# ---------------------------------------------------------------------------
all_leads = list(leads.values())
STAGES = [("Potential leads", lambda L: True),
          ("Called by SDR", lambda L: L["sdr_called"]),
          ("Passed to BDR", lambda L: L["passed_to_bdr"]),
          ("Called by BDR", lambda L: L["bdr_called"]),
          ("Sent to sales", lambda L: L["times_sent"] > 0),
          ("Opportunity created", lambda L: bool(L["opp_id"]))]
funnel_rows, prev = [], None
for name, test in STAGES:
    n = sum(1 for L in all_leads if test(L))
    funnel_rows.append({"stage": name, "leads": n,
                        "pct_of_previous": pct(n, prev) if prev else 100.0,
                        "pct_of_potential": pct(n, len(all_leads))})
    prev = n
days_to_opp = [(L["opp_date"] - L["first_date"]).days for L in all_leads if L["opp_date"]]

# ---------------------------------------------------------------------------
# 4. Event performance: first touch and multi-touch
# ---------------------------------------------------------------------------
ev_stats = {e["event_id"]: Counter() for e in events}
mt_opps, mt_pipe = defaultdict(float), defaultdict(float)
for s in scans:
    ev_stats[s["event_id"]]["list_rows"] += 1
for L in all_leads:
    for t in L["touches"]:
        st = ev_stats[t["event_id"]]
        st["unique_leads"] += 1
        st["new_leads" if t["event_id"] == L["first_event"] else "repeat_leads"] += 1
    f = ev_stats[L["first_event"]]
    f["ft_sdr"] += L["sdr_called"]
    f["ft_waiting"] += L["status"] == "Potential lead - waiting for first call"
    f["ft_dropped"] += L["status"] == "Potential lead - never called (dropped)"
    f["ft_sdr_calls"] += sum(1 for a in L["history"] if a["step"] == "SDR call")
    f["ft_bdr"] += L["passed_to_bdr"]
    f["ft_sales"] += L["times_sent"] > 0
    f["ft_sent_back"] += L["send_backs"] > 0
    f["ft_opps"] += bool(L["opp_id"])
    f["ft_pipeline"] += L["opp_amount"]
    if L["opp_id"]:
        before = [t for t in L["touches"] if date.fromisoformat(t["scan_date"]) <= L["opp_date"]] \
            or L["touches"][:1]
        for t in before:            # equal share to every event before the opportunity
            mt_opps[t["event_id"]] += 1 / len(before)
            mt_pipe[t["event_id"]] += L["opp_amount"] / len(before)

# SDR pace on each event's list: first calls per day over the last 14 days,
# and how long the leads still waiting would take at that pace
first_calls = defaultdict(list)
for L in all_leads:
    if L["first_call"]:
        first_calls[L["first_event"]].append(L["first_call"])

event_rows = []
for e in events:
    st, cost = ev_stats[e["event_id"]], float(e["cost"])
    recent = sum(1 for d in first_calls[e["event_id"]] if 0 <= (AS_OF - d).days < 14)
    pace = recent / 14
    days_left = round(st["ft_waiting"] / pace) if st["ft_waiting"] and pace else ""
    event_rows.append({
        "event_id": e["event_id"], "event_name": e["event_name"], "event_type": e["event_type"],
        "capture_method": e.get("capture_method", ""),
        "event_date": e["event_date"], "cost": round(cost),
        "list_rows": st["list_rows"], "unique_leads": st["unique_leads"],
        "new_leads": st["new_leads"], "repeat_leads": st["repeat_leads"],
        "repeat_pct": pct(st["repeat_leads"], st["unique_leads"]),
        "ft_called_by_sdr": st["ft_sdr"], "ft_sdr_calls": st["ft_sdr_calls"],
        "ft_called_pct": pct(st["ft_sdr"], st["new_leads"]),
        "ft_waiting_for_first_call": st["ft_waiting"],
        "ft_never_called": st["ft_dropped"],
        "sdr_first_calls_per_day_last_14": round(pace, 1),
        "days_to_clear_waiting": days_left,
        "ft_passed_to_bdr": st["ft_bdr"],
        "ft_sdr_pass_pct": pct(st["ft_bdr"], st["ft_sdr"]),
        "sdr_calls_per_ft_opp": round(st["ft_sdr_calls"] / st["ft_opps"], 1) if st["ft_opps"] else "",
        "ft_sent_to_sales": st["ft_sales"], "ft_sent_back": st["ft_sent_back"],
        "ft_opportunities": st["ft_opps"], "ft_pipeline": round(st["ft_pipeline"]),
        "ft_lead_to_opp_pct": pct(st["ft_opps"], st["new_leads"]),
        "mt_opportunities": round(mt_opps[e["event_id"]], 1),
        "mt_pipeline": round(mt_pipe[e["event_id"]]),
        "cost_per_new_lead": round(cost / st["new_leads"]) if st["new_leads"] else "",
        "cost_per_ft_opp": round(cost / st["ft_opps"]) if st["ft_opps"] else "",
        "ft_pipeline_per_dollar": round(st["ft_pipeline"] / cost, 1) if cost else "",
        "mt_pipeline_per_dollar": round(mt_pipe[e["event_id"]] / cost, 1) if cost else "",
    })

overlap_rows = []
sets = {e["event_id"]: {L["lead_id"] for L in all_leads
                        if e["event_id"] in [t["event_id"] for t in L["touches"]]} for e in events}
for a in events:
    row = {"event_id": a["event_id"], "event_name": a["event_name"]}
    for b in events:
        row[b["event_id"]] = len(sets[a["event_id"]] & sets[b["event_id"]])
    overlap_rows.append(row)

# ---------------------------------------------------------------------------
# 5. Send-backs and reps
# ---------------------------------------------------------------------------
def est_value(a):
    try:
        return float(a.get("estimated_value") or 0)
    except ValueError:
        return 0.0


reason_stats = defaultdict(Counter)
reason_values = defaultdict(list)
send_back_details = []
for L in all_leads:
    h = L["history"]
    for i, a in enumerate(h):
        if a["step"] == "Sales review" and a["outcome"].startswith("Sent back"):
            later = h[i + 1:]
            sent = [x for x in h[:i] if x["step"] == "Sent to sales"]
            est = est_value(sent[-1]) if sent else 0.0
            reason = a["reason"] or "(no reason given)"
            resub = next((x for x in later if x["step"] == "Sent to sales"), None)
            opp = next((x for x in later if x["step"] == "Opportunity created"), None)
            st = reason_stats[reason]
            st["send_backs"] += 1
            st["resubmitted"] += resub is not None
            st["became_opportunity"] += opp is not None
            if est:
                reason_values[reason].append(est)
            send_back_details.append({
                "reason": reason, "lead_id": L["lead_id"], "name": L["name"],
                "company": L["company"], "region": L["region"],
                "sent_to_sales": sent[-1]["activity_date"] if sent else "",
                "sent_by_bdr": sent[-1]["rep_id"] if sent else "",
                "estimated_value": round(est) or "",
                "sent_back": a["activity_date"], "reviewed_by": a["rep_id"],
                "resubmitted_value": round(est_value(resub)) if resub else "",
                "became_opportunity": opp["opportunity_id"] if opp else "",
                "opportunity_amount": round(float(opp["opportunity_amount"])) if opp else "",
                "current_stage": L["status"],
            })
send_back_details.sort(key=lambda r: (r["reason"], -(r["estimated_value"] or 0)))
send_back_rows = []
for r, s in sorted(reason_stats.items(), key=lambda kv: -kv[1]["send_backs"]):
    vals = reason_values[r]
    send_back_rows.append({
        "reason": r, "send_backs": s["send_backs"], "resubmitted": s["resubmitted"],
        "became_opportunity": s["became_opportunity"],
        "resubmit_pct": pct(s["resubmitted"], s["send_backs"]),
        "avg_estimated_value": round(statistics.mean(vals)) if vals else "",
        "median_estimated_value": round(statistics.median(vals)) if vals else "",
        "min_estimated_value": round(min(vals)) if vals else "",
        "max_estimated_value": round(max(vals)) if vals else "",
    })

rep_stats = defaultdict(lambda: {"leads": set(), "passed": set(), "sent": 0, "accepted": 0,
                                 "sent_back": 0, "review_days": [], "accepted_leads": set()})
# Each lead's latest BDR estimate and its opportunity amount, for the value columns
lead_est = {L["lead_id"]: next((est_value(a) for a in reversed(L["history"])
                                if a["step"] == "Sent to sales"), 0.0) for L in all_leads}
lead_opp = {L["lead_id"]: L["opp_amount"] for L in all_leads if L["opp_id"]}
for L in all_leads:
    h = L["history"]
    for i, a in enumerate(h):
        rs = rep_stats[a["rep_id"]]
        rs["leads"].add(L["lead_id"])
        if a["step"] in ("SDR call", "BDR call") and a["outcome"].startswith("Qualified"):
            rs["passed"].add(L["lead_id"])
        if a["step"] == "Sent to sales":
            rs["sent"] += 1
        if a["step"] == "Sales review":
            rs["accepted" if a["outcome"] == "Accepted" else "sent_back"] += 1
            if a["outcome"] == "Accepted":
                rs["accepted_leads"].add(L["lead_id"])
            sent = [x for x in h[:i] if x["step"] == "Sent to sales"]
            if sent:
                rs["review_days"].append((a["date"] - sent[-1]["date"]).days)
rep_rows = []
for rep_id, rs in sorted(rep_stats.items(), key=lambda kv: (team[kv[0]]["role"], kv[0])):
    t = team[rep_id]
    reviewed = rs["accepted"] + rs["sent_back"]
    # "Passed on" = to BDR (SDR), to sales (BDR), or accepted into an opportunity (AE)
    handed = rs["accepted_leads"] if t["role"] == "AE" else rs["passed"]
    with_est = [lid for lid in handed if lead_est[lid]]
    opps_from = [lid for lid in handed if lid in lead_opp]
    rep_rows.append({
        "rep_id": rep_id, "rep_name": t["rep_name"], "role": t["role"], "region": t["region"],
        "leads_worked": len(rs["leads"]),
        "leads_passed_on": len(rs["passed"]) if t["role"] in ("SDR", "BDR") else "",
        "pass_on_pct": pct(len(rs["passed"]), len(rs["leads"])) if t["role"] in ("SDR", "BDR") else "",
        "sales_reviews": reviewed if t["role"] == "AE" else "",
        "accept_pct": pct(rs["accepted"], reviewed) if t["role"] == "AE" else "",
        "median_days_to_review": statistics.median(rs["review_days"]) if rs["review_days"] else "",
        "leads_passed_with_estimate": len(with_est),
        "est_value_passed_on": round(sum(lead_est[lid] for lid in with_est)),
        "opportunities_from_passed": len(opps_from),
        "opportunity_value_from_passed": round(sum(lead_opp[lid] for lid in opps_from)),
    })

# ---------------------------------------------------------------------------
# 6. Write the files and score against the answer key
# ---------------------------------------------------------------------------
lead_rows = [{
    "lead_id": L["lead_id"], "email": L["email"], "name": L["name"], "company": L["company"],
    "title": L["title"], "region": L["region"],
    "first_event": L["first_event"], "first_event_date": L["first_date"].isoformat(),
    "events_attended": ";".join(t["event_id"] for t in L["touches"]),
    "event_count": len(L["touches"]), "list_rows_merged": L["merged_rows"],
    "current_stage": L["status"], "current_owner": L["owner"],
    "last_activity": L["last_date"].isoformat(),
    "days_since_last_activity": (AS_OF - L["last_date"]).days,
    "times_sent_to_sales": L["times_sent"], "times_sent_back": L["send_backs"],
    "estimated_value": round(next((est_value(a) for a in reversed(L["history"])
                                   if a["step"] == "Sent to sales"), 0)) or "",
    "opportunity_id": L["opp_id"], "opportunity_amount": round(L["opp_amount"]) or "",
} for L in all_leads]
touch_rows = [{"lead_id": L["lead_id"], "event_id": t["event_id"], "scan_id": t["scan_id"],
               "scan_date": t["scan_date"],
               "touch_type": "first touch" if t["event_id"] == L["first_event"] else "repeat"}
              for L in all_leads for t in L["touches"]]

print("Deduping leads and tracking the funnel...")
write_csv("leads.csv", lead_rows)
write_csv("lead_touches.csv", touch_rows)
write_csv("funnel_summary.csv", funnel_rows)
write_csv("event_performance.csv", event_rows)
write_csv("event_overlap.csv", overlap_rows)
write_csv("send_backs.csv", send_back_rows)
write_csv("send_back_details.csv", send_back_details)
write_csv("rep_performance.csv", rep_rows)
write_csv("exceptions.csv", exceptions,
          ["lead_id", "email", "check_type", "check", "scan_id", "detail", "action_needed"])

multi = sum(1 for L in all_leads if len(L["touches"]) > 1)
opps = [L for L in all_leads if L["opp_id"]]
matched = sum(L["merged_rows"] for L in all_leads)
print(f"\n{len(scans)} list rows -> {len(all_leads)} unique leads "
      f"({matched - len(all_leads)} repeat rows merged, {len(scans) - matched} unmatched; "
      f"{multi} leads at 2+ events).")
print(f"{len(opps)} opportunities, ${sum(L['opp_amount'] for L in opps):,.0f} pipeline. "
      f"Median {statistics.median(days_to_opp) if days_to_opp else 0:.0f} days from event to opportunity.")
print(f"{len(exceptions)} flags.")
for e in event_rows:
    if e["ft_waiting_for_first_call"]:
        print(f"SDR backlog: {e['event_name']} has {e['ft_waiting_for_first_call']:,} leads waiting for a "
              f"first call ({e['sdr_first_calls_per_day_last_14']}/day lately, about "
              f"{e['days_to_clear_waiting']} days to clear).")

print("\nScorecard vs. the planted problems:")
flag_emails = {e["email"] for e in exceptions}
flag_scans = {s for e in exceptions for s in e["scan_id"].split(";") if s}
caught = 0
planted = read_csv("planted_issues.csv")
for p in planted:
    hit = (p["scan_id"] in flag_scans) if p["scan_id"] else (norm_email(p["email"]) in flag_emails)
    caught += hit
    print(f"  {'CAUGHT' if hit else 'MISSED':<7} {p['issue']:<32} {p['email'] or p['scan_id']}")
print(f"  {caught} of {len(planted)} caught.")
planted_keys = {norm_email(p["email"]) for p in planted} | {p["scan_id"] for p in planted}
others = [e for e in exceptions if e["email"] not in planted_keys
          and not (set(e["scan_id"].split(";")) & planted_keys)]
if others:
    print("\nAlso flagged (not planted - review these):")
    for check, n in Counter(e["check"] for e in others).most_common():
        print(f"  {n:>4}  {check}")

# ---------------------------------------------------------------------------
# 7. Optional: one lead's full history
# ---------------------------------------------------------------------------
if len(sys.argv) > 1:
    L = leads.get(norm_email(sys.argv[1]))
    if not L:
        sys.exit(f"\nNo lead with email {sys.argv[1]}")
    print(f"\n{L['lead_id']} {L['name']}, {L['title']}, {L['company']} ({L['region']})")
    for t in L["touches"]:
        print(f"  {t['scan_date']}  attended {ev_by_id[t['event_id']]['event_name']}"
              f"{'  (first touch)' if t['event_id'] == L['first_event'] else ''}")
    for a in L["history"]:
        rep = team.get(a["rep_id"], {})
        extra = f" - {a['reason']}" if a["reason"] else ""
        opp = f"  {a['opportunity_id']} ${float(a['opportunity_amount']):,.0f}" if a["opportunity_id"] else ""
        print(f"  {a['activity_date']}  {a['step']:<20} {rep.get('role', ''):<4} "
              f"{a['rep_id']:<4} {a['outcome']}{extra}{opp}")
    print(f"  Current stage: {L['status']}")
