"""
Lead Tracker - Step 1: Fake Data Generator
------------------------------------------
Creates realistic but 100% made-up marketing and sales-development data:
  - 7 marketing events (trade shows, webinars, a roadshow, a conference).
    The November trade show is the biggest yet, and the SDR team is still
    working through its call list as of the data date.
    Trade-show lists are prize-drawing badge scans: about 3x more people,
    but far fewer qualify when the SDR team calls them.
  - the lead list from each event, the way marketing uploads it: many
    people attend more than one event, and the same person can appear with
    small differences (email capitals, extra spaces)
  - every step each lead takes through the funnel:
        Potential lead -> SDR call(s) -> BDR call(s) -> Sent to Sales
        -> Sales review -> Opportunity created, or Sent back to BDR
    A lead sent back to BDR can be worked again and resubmitted.
  - a few problems planted on purpose, so the tracker has something to catch

Run it from a terminal in this folder:
    python3 generate_data.py

It writes into a "data" folder:
    events.csv          one row per event: type, date, region, cost, capture method
    team.csv            SDRs, BDRs and AEs (sales reps), by region
    event_leads.csv     one row per person per event list (raw, with overlap)
    lead_activity.csv   every funnel step: date, rep, outcome, reason, and the
                        BDR's estimated deal value when a lead is sent to sales
    planted_issues.csv  the answer key: what was planted, and where

Uses only the Python standard library - nothing to install.
Change SEED for a different (but repeatable) data set.
"""

import csv
import os
import random
from datetime import date, timedelta

SEED = 2026
AS_OF = date(2026, 11, 30)      # "today" for the data: open leads are judged as of this date
PLANT_PROBLEMS = True           # False = a clean data set with none of the planted problems
OUT_DIR = "data"
rng = random.Random(SEED)

# ---------------------------------------------------------------------------
# 1. Events
# ---------------------------------------------------------------------------
EVENTS = [
    {"event_id": "EV01", "event_name": "West Coast Tech Expo", "event_type": "Trade show",
     "event_date": "2026-02-18", "region": "AMER", "cost": 145000, "attendees": 2700,
     "capture_method": "Prize drawing scan"},
    {"event_id": "EV02", "event_name": "Spring Product Webinar", "event_type": "Webinar",
     "event_date": "2026-03-25", "region": "Global", "cost": 18000, "attendees": 650,
     "capture_method": "Webinar registration"},
    {"event_id": "EV03", "event_name": "Dallas Partner Roadshow", "event_type": "Roadshow",
     "event_date": "2026-04-22", "region": "AMER", "cost": 42000, "attendees": 260,
     "capture_method": "Event registration"},
    {"event_id": "EV04", "event_name": "EMEA Industry Summit", "event_type": "Trade show",
     "event_date": "2026-05-20", "region": "EMEA", "cost": 120000, "attendees": 2100,
     "capture_method": "Prize drawing scan"},
    {"event_id": "EV05", "event_name": "Customer Forum Salt Lake City", "event_type": "Conference",
     "event_date": "2026-06-24", "region": "AMER", "cost": 95000, "attendees": 480,
     "capture_method": "Event registration"},
    {"event_id": "EV06", "event_name": "Q3 Virtual Summit", "event_type": "Webinar",
     "event_date": "2026-09-16", "region": "Global", "cost": 25000, "attendees": 820,
     "capture_method": "Webinar registration"},
    # 1.5x West Coast Tech Expo's cost, 2x its scans, leads about 0.75x as good
    {"event_id": "EV07", "event_name": "Fall Enterprise Tech Expo", "event_type": "Trade show",
     "event_date": "2026-11-04", "region": "AMER", "cost": 217500, "attendees": 5400,
     "capture_method": "Prize drawing scan", "lead_quality": 0.75},
]

# How likely a lead is to move forward at each step (by event type: in-person
# events usually convert better than webinars)
QUALITY = {"Trade show": 1.00, "Conference": 1.15, "Roadshow": 1.10, "Webinar": 0.75}
P_SDR_ATTEMPT = 0.88            # share of leads the SDR team calls at all
P_SDR_TO_BDR = 0.32             # SDR qualifies and passes to BDR
P_BDR_TO_SALES = 0.50           # BDR qualifies and sends to sales
P_SALES_ACCEPT = 0.60           # sales review creates an opportunity (else sends back)
P_RESUBMIT = 0.45               # BDR resubmits a sent-back lead
MIN_DEAL_SIZE = 20000           # sales sends back leads estimated below this as "Too small"
P_SMALL_SENT_BACK = 0.90        # share of under-minimum leads sales sends back
P_OVERLAP = 0.22                # share of a list who also attended an earlier event

# Trade-show booths scan badges to enter visitors in a prize drawing, so the
# lists are about 3x bigger but most people only wanted the prize. Leads whose
# first event was a drawing scan pass the SDR stage at this fraction of the
# normal rate. Once a lead qualifies, it converts normally after that.
SDR_PASS_FACTOR = {"Prize drawing scan": 0.20}

# The SDR team works each event's new leads in list order at this many first
# calls per day, so a big list takes weeks to get through. Leads not reached
# by AS_OF are still waiting for a first call.
SDR_NEW_LEADS_PER_DAY = 120

# ---------------------------------------------------------------------------
# 2. Team
# ---------------------------------------------------------------------------
FIRST = ["Alex", "Jordan", "Taylor", "Morgan", "Casey", "Riley", "Jamie", "Avery", "Quinn",
         "Parker", "Reese", "Drew", "Skyler", "Cameron", "Hayden", "Logan", "Rowan", "Emerson",
         "Finley", "Sawyer", "Blake", "Kendall", "Peyton", "Dakota", "Harper", "Ellis", "Sam",
         "Charlie", "Robin", "Jesse", "Kai", "Noel", "Shawn", "Toni", "Lee", "Marley"]
LAST = ["Anders", "Brooks", "Calder", "Dunn", "Ellery", "Foster", "Grant", "Hollis", "Irving",
        "Jensen", "Keller", "Lowry", "Mercer", "Nash", "Oakes", "Pruitt", "Quill", "Rhodes",
        "Sutter", "Tolan", "Vance", "Whitley", "Yates", "Zeller", "Barlow", "Crane", "Delgado",
        "Ewing", "Fairley", "Gibbs", "Holt", "Ivers", "Joyce", "Kemp", "Lang", "Moss", "Novak",
        "Ortiz", "Pace", "Reyes", "Shah", "Tran", "Underwood", "Voss", "Wolfe", "Young"]
CO_A = ["Summit", "Granite", "Bluewater", "Northpeak", "Ironwood", "Silverline", "Redrock",
        "Clearview", "Harbor", "Pinecrest", "Brightpath", "Keystone", "Oakridge", "Riverbend",
        "Stonegate", "Westfield", "Cedar", "Lakeshore", "Highland", "Copperleaf"]
CO_B = ["Logistics", "Health", "Systems", "Foods", "Energy", "Retail", "Manufacturing",
        "Financial", "Labs", "Freight", "Media", "Builders"]
TITLES = ["VP Sales", "Director of Operations", "IT Manager", "CFO", "Sales Operations Manager",
          "Head of Revenue", "Procurement Manager", "COO", "Marketing Director", "Analyst",
          "Controller", "Customer Success Lead", "CTO", "Office Manager"]
DOMAINS = ["com", "io", "co", "net"]

team = []
for region, counts in (("AMER", (4, 3, 5)), ("EMEA", (2, 2, 3))):
    for role, n in zip(("SDR", "BDR", "AE"), counts):
        for _ in range(n):
            team.append({"rep_id": f"{role[0]}{len([t for t in team if t['role'] == role]) + 1:02d}",
                         "rep_name": f"{rng.choice(FIRST)} {rng.choice(LAST)}",
                         "role": role, "region": region})


def pick_rep(role, region):
    pool = [t for t in team if t["role"] == role and t["region"] == region]
    return rng.choice(pool)["rep_id"]


# ---------------------------------------------------------------------------
# 3. People and event lead lists (with overlap)
# ---------------------------------------------------------------------------
people = []                    # the "true" people behind the lists
used_emails = set()
used_names = set()             # (name, company): one person per name at a company


def new_person(region):
    while True:
        first, last = rng.choice(FIRST), rng.choice(LAST)
        company = f"{rng.choice(CO_A)} {rng.choice(CO_B)}"
        email = (f"{first[0]}{last}@{company.split()[0]}{company.split()[1][:3]}."
                 f"{rng.choice(DOMAINS)}").lower()
        if email not in used_emails and (first, last, company) not in used_names:
            used_emails.add(email)
            used_names.add((first, last, company))
            break
    p = {"person": len(people) + 1, "first_name": first, "last_name": last, "email": email,
         "company": company, "title": rng.choice(TITLES), "region": region,
         "quality": rng.uniform(0.6, 1.4)}
    people.append(p)
    return p


event_leads = []
scan_num = 1
attended = {}                  # person -> list of event_ids
for ev in EVENTS:
    ev_date = date.fromisoformat(ev["event_date"])
    earlier = [p for p in people if ev["region"] in ("Global", p["region"])]
    n_repeat = min(int(ev["attendees"] * P_OVERLAP), len(earlier))
    attendees = rng.sample(earlier, n_repeat) if n_repeat else []
    while len(attendees) < ev["attendees"]:
        region = ev["region"] if ev["region"] != "Global" else rng.choice(["AMER", "AMER", "EMEA"])
        attendees.append(new_person(region))
    for p in attendees:
        attended.setdefault(p["person"], []).append(ev["event_id"])
        email = p["email"]
        if rng.random() < 0.08:                 # messy upload: capitals or spaces
            email = rng.choice([email.title(), " " + email, email + " ", email.upper()])
        event_leads.append({
            "scan_id": f"S{scan_num:05d}", "event_id": ev["event_id"],
            "first_name": p["first_name"], "last_name": p["last_name"], "email": email,
            "company": p["company"], "title": p["title"], "region": p["region"],
            "scan_date": (ev_date + timedelta(days=rng.choice([0, 0, 1]))).isoformat(),
            "_person": p["person"],
        })
        scan_num += 1

# ---------------------------------------------------------------------------
# 4. Funnel activity - simulate each person's path from their first event
# ---------------------------------------------------------------------------
REJECT_REASONS = ["No budget this year", "Not decision maker", "Timing - revisit next quarter",
                  "Already a customer", "Too small for sales", "Need more discovery"]
DISQUALIFY = ["No interest", "Wrong contact", "Student/consultant", "Competitor", "Bad data"]
activity = []
act_num = 1
opp_num = 1
first_event = {}               # person -> first event row (for the date)
for row in event_leads:
    first_event.setdefault(row["_person"], row)
ev_by_id = {e["event_id"]: e for e in EVENTS}

# Call queue: each event's new leads in a random order, worked at the SDR
# team's daily capacity -> how many days after the event the first call happens
queue_day = {}
for ev in EVENTS:
    new = [pid for pid, row in first_event.items() if row["event_id"] == ev["event_id"]]
    rng.shuffle(new)
    for i, pid in enumerate(new):
        queue_day[pid] = i // SDR_NEW_LEADS_PER_DAY


def log(person_email, day, step, rep, outcome="", reason="", opp_id="", amount="", est=""):
    global act_num
    if day > AS_OF:
        return False                            # hasn't happened yet
    activity.append({"activity_id": f"A{act_num:06d}", "email": person_email,
                     "activity_date": day.isoformat(), "step": step, "rep_id": rep,
                     "outcome": outcome, "reason": reason, "opportunity_id": opp_id,
                     "opportunity_amount": amount, "estimated_value": est})
    act_num += 1
    return True


for p in people:
    start = first_event[p["person"]]
    ev = ev_by_id[start["event_id"]]
    q = p["quality"] * QUALITY[ev["event_type"]] * ev.get("lead_quality", 1.0)
    # more events attended = warmer lead
    q *= 1 + 0.25 * (len(attended[p["person"]]) - 1)
    day = date.fromisoformat(start["scan_date"])
    email = p["email"]

    # SDR team: 1-3 call attempts
    if rng.random() > P_SDR_ATTEMPT:
        continue                                # never called
    sdr = pick_rep("SDR", p["region"])
    drawing = ev["capture_method"] == "Prize drawing scan"
    passed = rng.random() < min(0.95, P_SDR_TO_BDR * q * SDR_PASS_FACTOR.get(ev["capture_method"], 1.0))
    attempts = rng.randint(1, 3)
    day += timedelta(days=queue_day[p["person"]])  # wait for the SDRs to reach this lead
    for i in range(attempts):
        day += timedelta(days=rng.randint(1, 6))
        last = i == attempts - 1
        if last and passed:
            log(email, day, "SDR call", sdr, "Qualified - passed to BDR")
        elif last:
            reason = ("Only entered the prize drawing" if drawing and rng.random() < 0.7
                      else rng.choice(DISQUALIFY))
            log(email, day, "SDR call", sdr, "Disqualified", reason)
        else:
            log(email, day, "SDR call", sdr, rng.choice(["No answer", "Left voicemail"]))
    if not passed:
        continue

    # BDR: works the lead, may send to sales; sales may send back; BDR may resubmit
    bdr = pick_rep("BDR", p["region"])
    # BDR's estimate of the deal size, recorded when the lead is sent to sales
    est = int(round(rng.lognormvariate(10.45, 0.75), -2))
    rounds = 0
    while True:
        rounds += 1
        day += timedelta(days=rng.randint(2, 12))
        to_sales = rng.random() < min(0.95, P_BDR_TO_SALES * q * (0.8 if rounds > 1 else 1))
        if not to_sales:
            log(email, day, "BDR call", bdr, "Disqualified", rng.choice(DISQUALIFY))
            break
        if not log(email, day, "BDR call", bdr, "Qualified - sent to sales"):
            break
        log(email, day, "Sent to sales", bdr, est=est)
        ae = pick_rep("AE", p["region"])
        day += timedelta(days=rng.randint(1, 7))
        too_small = est < MIN_DEAL_SIZE and rng.random() < P_SMALL_SENT_BACK
        if not too_small and rng.random() < min(0.95, P_SALES_ACCEPT * q):
            amount = int(round(est * rng.uniform(0.85, 1.25), -2))
            opp = f"OP{opp_num:04d}"
            if log(email, day, "Sales review", ae, "Accepted"):
                log(email, day, "Opportunity created", ae, "Open", "", opp, amount)
                opp_num += 1
            break
        reason = ("Too small for sales" if too_small else
                  rng.choice([r for r in REJECT_REASONS if r != "Too small for sales"]))
        if not log(email, day, "Sales review", ae, "Sent back to BDR", reason):
            break
        if rng.random() > P_RESUBMIT or rounds >= 2:
            break                               # BDR doesn't resubmit
        if too_small:                           # BDR rescopes (more seats, more products)
            est = int(round(est * rng.uniform(1.3, 2.5), -2))

# ---------------------------------------------------------------------------
# 5. Plant the problems (the answer key goes to planted_issues.csv)
# ---------------------------------------------------------------------------
issues = []
acts_by_email = {}
for a in activity:
    acts_by_email.setdefault(a["email"], []).append(a)


def steps(email):
    return [a["step"] for a in acts_by_email.get(email, [])]


if PLANT_PROBLEMS:
    # Issue 1: stuck in sales review - sent to sales, never reviewed (SLA breach)
    stuck = next(e for e, acts in acts_by_email.items()
                 if steps(e)[-1:] == ["Opportunity created"] and len(acts) >= 5)
    acts = acts_by_email[stuck]
    for a in acts[-2:]:                         # remove the review and the opportunity
        activity.remove(a)
    sent_day = date.fromisoformat(acts[-3]["activity_date"])
    issues.append({"issue": "Stuck in sales review", "email": stuck,
                   "detail": f"Sent to sales {sent_day} and never reviewed "
                             f"({(AS_OF - sent_day).days} days as of {AS_OF}).",
                   "should_trip": "Sales review overdue (over 7 days)"})

    # Issue 2: skipped the BDR - SDR sent straight to sales
    skip = next(e for e, acts in acts_by_email.items()
                if steps(e).count("BDR call") == 1 and "Opportunity created" in steps(e)
                and e != stuck)
    for a in acts_by_email[skip]:
        if a["step"] == "BDR call":
            activity.remove(a)
    issues.append({"issue": "Skipped BDR stage", "email": skip,
                   "detail": "Lead went from SDR to sales with no BDR qualification call.",
                   "should_trip": "Sent to sales without BDR qualification"})

    # Issue 3: opportunity created without a sales review / acceptance
    noacc = next(e for e, acts in acts_by_email.items()
                 if "Opportunity created" in steps(e) and e not in (stuck, skip))
    for a in acts_by_email[noacc]:
        if a["step"] == "Sales review":
            activity.remove(a)
    issues.append({"issue": "Opportunity without acceptance", "email": noacc,
                   "detail": "Opportunity created with no sales review accepting the lead.",
                   "should_trip": "Opportunity created without sales acceptance"})

    # Issue 4: ping-pong - sent back to BDR three times
    pong = next(e for e, acts in acts_by_email.items()
                if steps(e).count("Sent to sales") == 1 and "Opportunity created" not in steps(e)
                and steps(e)[-1] == "Sales review")
    last = acts_by_email[pong][-1]
    day = date.fromisoformat(last["activity_date"])
    bdr, ae = acts_by_email[pong][-3]["rep_id"], last["rep_id"]
    pong_est = acts_by_email[pong][-2]["estimated_value"]
    for _ in range(2):
        day += timedelta(days=4)
        log(pong, day, "BDR call", bdr, "Qualified - sent to sales")
        log(pong, day, "Sent to sales", bdr, est=pong_est)
        day += timedelta(days=3)
        log(pong, day, "Sales review", ae, "Sent back to BDR", "Need more discovery")
    issues.append({"issue": "Sent back three times", "email": pong,
                   "detail": "Sales sent the lead back to BDR three times.",
                   "should_trip": "Sent back to BDR 3+ times"})

    # Issue 5: activity dated before the lead's first event
    early = next(e for e, acts in acts_by_email.items()
                 if steps(e)[:1] == ["SDR call"] and e not in (stuck, skip, noacc, pong))
    person = next(p for p in people if p["email"] == early)
    ev_day = date.fromisoformat(first_event[person["person"]]["scan_date"])
    acts_by_email[early][0]["activity_date"] = (ev_day - timedelta(days=9)).isoformat()
    issues.append({"issue": "Activity before lead existed", "email": early,
                   "detail": f"SDR call dated 9 days before the lead's first event ({ev_day}).",
                   "should_trip": "Activity dated before first event"})

    # Issue 6: missing email on an event list row
    # (someone the SDRs never called, so no activity is left without a lead)
    email_of = {p["person"]: p["email"] for p in people}
    miss = rng.choice([r for r in event_leads if r["event_id"] == "EV04"
                       and email_of[r["_person"]] not in acts_by_email
                       and len(attended[r["_person"]]) == 1])
    miss["email"] = ""
    issues.append({"issue": "Missing email", "email": "",
                   "detail": f"Scan {miss['scan_id']} ({miss['first_name']} {miss['last_name']}, "
                             f"{miss['company']}) has no email, so it can't be matched.",
                   "should_trip": "Missing or invalid email", "scan_id": miss["scan_id"]})

    # Issue 7: same person at two events with a different email (personal address)
    planted = {stuck, skip, noacc, pong, early}
    twice = next(p for p in people if len(attended[p["person"]]) >= 2
                 and p["email"] not in planted)
    rows = [r for r in event_leads if r["_person"] == twice["person"]]
    personal = f"{twice['first_name'].lower()}.{twice['last_name'].lower()}{rng.randint(10, 99)}@gmail.com"
    rows[-1]["email"] = personal
    issues.append({"issue": "Same person, different email", "email": personal,
                   "detail": f"{twice['first_name']} {twice['last_name']} ({twice['company']}) is on "
                             f"two lists with different emails ({twice['email']} and {personal}).",
                   "should_trip": "Possible duplicate person (same name and company)",
                   "scan_id": rows[-1]["scan_id"]})

activity.sort(key=lambda a: (a["activity_date"], a["activity_id"]))

# ---------------------------------------------------------------------------
# 6. Write the files
# ---------------------------------------------------------------------------
os.makedirs(OUT_DIR, exist_ok=True)


def write_csv(name, rows, fields):
    path = os.path.join(OUT_DIR, name)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    print(f"  {path:<26} {len(rows):>6} rows")


print("Writing fake lead data...")
write_csv("events.csv", EVENTS, ["event_id", "event_name", "event_type", "event_date",
                                 "region", "cost", "capture_method"])
write_csv("team.csv", team, ["rep_id", "rep_name", "role", "region"])
write_csv("event_leads.csv", event_leads, ["scan_id", "event_id", "first_name", "last_name",
                                           "email", "company", "title", "region", "scan_date"])
write_csv("lead_activity.csv", activity, ["activity_id", "email", "activity_date", "step",
                                          "rep_id", "outcome", "reason", "estimated_value",
                                          "opportunity_id", "opportunity_amount"])
write_csv("planted_issues.csv", issues, ["issue", "email", "scan_id", "detail", "should_trip"])

multi = sum(1 for v in attended.values() if len(v) > 1)
opps = sum(1 for a in activity if a["step"] == "Opportunity created")
print(f"\nDone. {len(event_leads)} event list rows, {len(people)} unique people "
      f"({multi} attended 2+ events), {opps} opportunities. As of {AS_OF}.")
print(f"{len(issues)} problems planted - see data/planted_issues.csv for the answer key.")
