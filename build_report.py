"""
Lead Tracker - Step 3: Report
-----------------------------
Builds a one-page HTML report from the files lead_tracker.py wrote.

Run it last:
    python3 build_report.py

Writes:
    output/report.html   open it in any browser
    docs/index.html      the same page, ready for GitHub Pages hosting

Uses only the Python standard library - nothing to install.
"""

import csv
import html
import os
import shutil
from datetime import date

DATA_DIR, OUT_DIR, DOCS_DIR = "data", "output", "docs"
AS_OF = date(2026, 11, 30)          # must match generate_data.py


def read(folder, name):
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        raise SystemExit(f"Missing {path}. Run generate_data.py and lead_tracker.py first.")
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def esc(s):
    return html.escape(str(s if s is not None else ""))


def money(x):
    x = float(x or 0)
    return f"${x / 1e6:,.1f}M" if x >= 1e6 else f"${x:,.0f}"


def mm(x):
    return f"${float(x or 0) / 1e6:,.1f}M"


def num(x):
    return f"{float(x):,.0f}"


leads = read(OUT_DIR, "leads.csv")
funnel = read(OUT_DIR, "funnel_summary.csv")
events = read(OUT_DIR, "event_performance.csv")
overlap = read(OUT_DIR, "event_overlap.csv")
send_backs = read(OUT_DIR, "send_backs.csv")
sb_details = read(OUT_DIR, "send_back_details.csv")
reps = read(OUT_DIR, "rep_performance.csv")
exceptions = read(OUT_DIR, "exceptions.csv")
scans = read(DATA_DIR, "event_leads.csv")
planted = read(DATA_DIR, "planted_issues.csv")

multi = sum(1 for L in leads if int(L["event_count"]) > 1)
opps = [L for L in leads if L["opportunity_id"]]
pipeline = sum(float(L["opportunity_amount"]) for L in opps)
flag_emails = {e["email"].strip().lower() for e in exceptions}
flag_scans = {s for e in exceptions for s in e["scan_id"].split(";") if s}
caught = sum((p["scan_id"] in flag_scans) if p["scan_id"] else
             (p["email"].strip().lower() in flag_emails) for p in planted)
score = f"{caught} of {len(planted)}" if planted else "n/a"

# ---------------------------------------------------------------------------
# Funnel chart (horizontal bars, one hue, widths to scale)
# ---------------------------------------------------------------------------
W, LABEL_W, BAR_H, GAP = 720, 170, 30, 14
top = float(funnel[0]["leads"])
bars = []
for i, f in enumerate(funnel):
    n = float(f["leads"])
    y = i * (BAR_H + GAP)
    w = max(2, (W - LABEL_W - 170) * n / top)
    conv = "" if i == 0 else f"{f['pct_of_previous']}% of previous"
    bars.append(f"""
  <g class="bar"><title>{esc(f['stage'])}: {num(n)} leads ({f['pct_of_potential']}% of potential leads)</title>
    <text x="{LABEL_W - 12}" y="{y + BAR_H / 2 + 5}" text-anchor="end" class="lbl">{esc(f['stage'])}</text>
    <rect x="{LABEL_W}" y="{y}" width="{w:.1f}" height="{BAR_H}" rx="4" class="fill"/>
    <text x="{LABEL_W + w + 10:.1f}" y="{y + BAR_H / 2 + 5}" class="val">{num(n)}</text>
    <text x="{LABEL_W + w + 10 + 8 * len(num(n)) + 8:.1f}" y="{y + BAR_H / 2 + 5}" class="sub">{conv}</text>
  </g>""")
funnel_svg = (f'<svg viewBox="0 0 {W} {len(funnel) * (BAR_H + GAP)}" role="img" '
              f'aria-label="Lead funnel from potential lead to opportunity">{"".join(bars)}</svg>')

# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
event_rows = "".join(f"""
<tr><td class="ev"><b>{esc(e['event_name'])}</b>{
  ' <span class="tag nowrap">in progress</span>' if int(e['ft_waiting_for_first_call'] or 0) else ''}<br><span class="muted nowrap">{esc(e['event_type'])} &middot; {esc(e['event_date'])}</span>
  <br><span class="muted nowrap">{esc(e.get('capture_method', ''))}</span></td>
  <td class="num">{money(e['cost'])}</td>
  <td class="num">{num(e['new_leads'])}</td>
  <td class="num">{e['repeat_pct']}%</td>
  <td class="num">{e['ft_called_pct']}%<br><span class="muted small">{
      (num(e['ft_waiting_for_first_call']) + ' waiting') if int(e['ft_waiting_for_first_call'] or 0)
      else (num(e['ft_never_called']) + ' dropped')}</span></td>
  <td class="num">{e['ft_sdr_pass_pct']}%</td>
  <td class="num">{esc(e['sdr_calls_per_ft_opp'])}</td>
  <td class="num">{num(e['ft_opportunities'])}</td>
  <td class="num">{mm(e['ft_pipeline'])}</td>
  <td class="num">{mm(e['mt_pipeline'])}</td>
  <td class="num">{money(e['cost_per_ft_opp'])}</td>
  <td class="num"><b>{e['ft_pipeline_per_dollar']}x</b></td></tr>""" for e in events)

ev_ids = [e["event_id"] for e in events]
short = {e["event_id"]: e["event_name"] for e in events}
max_off = max(int(r[c]) for r in overlap for c in ev_ids if c != r["event_id"]) or 1
head = "".join(f'<th class="num" title="{esc(short[c])}">{esc(c)}</th>' for c in ev_ids)
body = ""
for r in overlap:
    cells = ""
    for c in ev_ids:
        v = int(r[c])
        if c == r["event_id"]:
            cells += f'<td class="num diag" title="{v:,} unique leads at this event">{v:,}</td>'
        else:
            a = 0.08 + 0.55 * v / max_off if v else 0
            cells += (f'<td class="num" style="background:rgba(37,125,224,{a:.2f})" '
                      f'title="{v:,} leads attended both">{v:,}</td>')
    body += f'<tr><td><b>{esc(r["event_id"])}</b> <span class="muted">{esc(r["event_name"])}</span></td>{cells}</tr>'
overlap_table = f"<table><thead><tr><th>Event</th>{head}</tr></thead><tbody>{body}</tbody></table>"

def sb_detail(reason):
    rows = [d for d in sb_details if d["reason"] == reason]
    trs = "".join(f"""<tr><td><b>{esc(d['lead_id'])}</b> <span class="muted">{esc(d['name'])}</span></td>
      <td>{esc(d['company'])} <span class="muted">&middot; {esc(d['region'])}</span></td>
      <td class="num"><b>{money(d['estimated_value']) if d['estimated_value'] else '&mdash;'}</b></td>
      <td class="num">{esc(d['sent_to_sales'])}</td>
      <td class="num">{esc(d['sent_back'])}</td>
      <td>{esc(d['sent_by_bdr'])} / {esc(d['reviewed_by'])}</td>
      <td>{esc('Opportunity ' + d['became_opportunity'] + ' (' + money(d['opportunity_amount']) + ')')
           if d['became_opportunity'] else
           ('Resubmitted at ' + money(d['resubmitted_value'])) if d['resubmitted_value'] else
           ('Not re-worked by BDR yet' if d['current_stage'] == 'Sent back to BDR' else esc(d['current_stage']))}</td></tr>"""
                  for d in rows)
    return (f"""<details class="block"><summary>{esc(reason)} <span class="muted">({len(rows)} leads)</span></summary>
      <div class="scroll"><table class="inner"><thead><tr><th>Lead</th><th>Company</th>
      <th class="num">Est. value</th><th class="num">Sent to sales</th><th class="num">Sent back</th>
      <th>BDR / sales rep</th><th>What happened next</th></tr></thead>
      <tbody>{trs}</tbody></table></div></details>""")


sb_blocks = "".join(sb_detail(s["reason"]) for s in send_backs)
sb_rows = "".join(f"""<tr><td>{esc(s['reason'])}</td><td class="num">{s['send_backs']}</td>
  <td class="num">{money(s['avg_estimated_value']) if s.get('avg_estimated_value') else '&mdash;'}</td>
  <td class="num">{money(s['min_estimated_value']) if s.get('min_estimated_value') else ''} &ndash; {money(s['max_estimated_value']) if s.get('max_estimated_value') else ''}</td>
  <td class="num">{s['resubmitted']} ({s['resubmit_pct']}%)</td><td class="num">{s['became_opportunity']}</td></tr>"""
                  for s in send_backs)


def rep_table(role, cols):
    rows = [r for r in reps if r["role"] == role]
    th = "".join(f'<th class="{"num" if k != "rep" else ""}">{esc(lbl)}</th>' for k, lbl in cols)
    tr = ""
    for r in rows:
        tds = ""
        for k, _ in cols:
            if k == "rep":
                tds += f"<td><b>{esc(r['rep_id'])}</b> <span class='muted'>{esc(r['rep_name'])} &middot; {esc(r['region'])}</span></td>"
            else:
                v = r[k]
                if k.startswith("median") and v not in ("", None):
                    v = f"{float(v):g}"
                elif "value" in k and v not in ("", None):
                    x = float(v)
                    v = f"${x / 1e6:,.1f}M" if x >= 1e6 else f"${x / 1e3:,.0f}K"
                elif not k.endswith("pct") and v not in ("", None):
                    v = f"{float(v):,.0f}"
                tds += f'<td class="num">{esc(v)}{"%" if k.endswith("pct") and v != "" else ""}</td>'
        tr += f"<tr>{tds}</tr>"
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


VALUE_COLS = [("opportunities_from_passed", "Opps"), ("opportunity_value_from_passed", "Opp value")]
sdr_tbl = rep_table("SDR", [("rep", "SDR"), ("leads_worked", "Leads called"),
                            ("leads_passed_on", "Passed to BDR"), ("pass_on_pct", "Pass rate"),
                            ("est_value_passed_on", "Est. value passed to BDR*")] + VALUE_COLS)
bdr_tbl = rep_table("BDR", [("rep", "BDR"), ("leads_worked", "Leads worked"),
                            ("leads_passed_on", "Sent to sales"), ("pass_on_pct", "Send rate"),
                            ("est_value_passed_on", "Est. value sent to sales")] + VALUE_COLS)
ae_tbl = rep_table("AE", [("rep", "Sales rep"), ("sales_reviews", "Reviews"),
                          ("accept_pct", "Accepted"), ("median_days_to_review", "Median days to review"),
                          ("est_value_passed_on", "Est. value accepted")] + VALUE_COLS)

exc_rows = "".join(f"""<tr><td><span class="badge {'critical' if e['check_type'] == 'Process' else 'serious'}">
  <span aria-hidden="true">&#9888;</span> {esc(e['check_type'])}</span></td>
  <td><b>{esc(e['check'])}</b><br><span class="muted">{esc(e['lead_id'] or e['scan_id'])} &middot; {esc(e['email'] or 'no email')}</span></td>
  <td>{esc(e['detail'])}</td><td>{esc(e['action_needed'])}</td></tr>""" for e in exceptions) or \
    '<tr><td colspan="4" class="muted">No exceptions.</td></tr>'

# SDR backlog callout: events whose new leads are still waiting for a first call
backlog = [e for e in events if int(e.get("ft_waiting_for_first_call") or 0)]
dropped = sum(int(e.get("ft_never_called") or 0) for e in events)
backlog_html = ""
for e in backlog:
    days = e["days_to_clear_waiting"]
    eta = ""
    if days:
        from datetime import timedelta
        eta = (f", so the list should be cleared in about {days} days after the data date "
               f"(around {AS_OF + timedelta(days=int(days)):%B %-d})")
    backlog_html += f"""<div class="callout"><b>SDR backlog: {esc(e['event_name'])}</b>
  ({esc(e['event_date'])}). As of {AS_OF:%B %-d}, {num(e['ft_waiting_for_first_call'])} of {num(e['new_leads'])} new leads
  ({100 - float(e['ft_called_pct']):.0f}%) are still waiting for a first call. The SDR team has made
  first calls to about {float(e['sdr_first_calls_per_day_last_14']):.0f} of its leads a day over the last two weeks{eta}.
  Its funnel numbers will keep growing until then.</div>"""
if dropped:
    backlog_html += (f'<p class="muted small">Older events: {dropped:,} leads were never called '
                     f'within {30} days and count as dropped.</p>')

# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Event Lead Tracker - Demo</title>
<style>
  :root {{ color-scheme: light; --surface:#fff; --surface-2:#f6f6f4; --line:#e3e3df; --text:#191919;
          --text-2:#666; --accent:#257de0; --critical:#dc3c3d; --serious:#f18a59; }}
  @media (prefers-color-scheme: dark) {{ :root {{ color-scheme: dark; --surface:#191919; --surface-2:#232323;
          --line:#353535; --text:#efefef; --text-2:#9c9c9c; --accent:#338ced; }} }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:var(--surface); color:var(--text);
         font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }}
  main {{ max-width:1120px; margin:0 auto; padding:40px 24px 64px; }}
  h1 {{ font-size:28px; margin:0 0 4px; }} h2 {{ font-size:19px; margin:44px 0 6px; }}
  h3 {{ font-size:15px; margin:18px 0 4px; }}
  .muted {{ color:var(--text-2); }} .lead {{ color:var(--text-2); max-width:780px; }}
  .tag {{ font-size:12px; padding:2px 8px; border-radius:999px; border:1px solid var(--line);
         color:var(--text-2); margin-left:8px; vertical-align:middle; }}
  .tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin-top:28px; }}
  .tile {{ background:var(--surface-2); border-radius:12px; padding:16px 18px; }}
  .tile .label {{ font-size:13px; color:var(--text-2); }}
  .tile .value {{ font-size:28px; font-weight:600; font-variant-numeric:tabular-nums; }}
  .tile .sub {{ font-size:12px; color:var(--text-2); }}
  svg {{ width:100%; height:auto; margin-top:12px; }}
  svg .lbl {{ font-size:13px; fill:var(--text); }} svg .val {{ font-size:13px; font-weight:600; fill:var(--text); }}
  svg .sub {{ font-size:12px; fill:var(--text-2); }} svg .fill {{ fill:var(--accent); }}
  svg .bar:hover .fill {{ opacity:.8; }}
  .scroll {{ overflow-x:auto; margin-top:12px; }}
  table {{ width:100%; border-collapse:collapse; font-size:14px; }}
  th {{ text-align:left; font-size:12px; font-weight:600; color:var(--text-2);
       border-bottom:1px solid var(--line); padding:8px 10px; white-space:nowrap; }}
  td {{ border-bottom:1px solid var(--line); padding:9px 10px; vertical-align:top; }}
  td.num, th.num {{ text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap; }}
  td.diag {{ color:var(--text-2); font-style:italic; }}
  td.ev {{ min-width:180px; }}
  table.compact td, table.compact th {{ padding:8px 6px; font-size:13px; }}
  table.compact th.num {{ white-space:normal; min-width:64px; }} .nowrap {{ white-space:nowrap; }}
  th {{ white-space:normal; vertical-align:bottom; }}
  .cols {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); gap:24px; }}
  .badge {{ display:inline-flex; gap:5px; align-items:center; white-space:nowrap; font-size:12px;
           font-weight:600; padding:3px 9px; border-radius:999px; border:1.5px solid var(--line); }}
  .badge.critical {{ border-color:var(--critical); }} .badge.critical span {{ color:var(--critical); }}
  .badge.serious {{ border-color:var(--serious); }} .badge.serious span {{ color:var(--serious); }}
  .small {{ font-size:12px; margin-top:4px; }}
  .callout {{ border-left:4px solid var(--serious); background:var(--surface-2); border-radius:8px;
             padding:12px 16px; margin:12px 0; font-size:14px; }}
  details summary {{ cursor:pointer; }} details[open] summary {{ margin-bottom:8px; font-weight:600; }}
  table.inner {{ font-size:13px; margin:4px 0 8px; }} table.inner td, table.inner th {{ padding:5px 8px; }}
  details.block {{ border:1px solid var(--line); border-radius:10px; padding:10px 14px; margin-top:8px; }}
  footer {{ margin-top:56px; font-size:13px; color:var(--text-2); border-top:1px solid var(--line); padding-top:16px; }}
</style></head>
<body><main>
  <h1>Event Lead Tracker <span class="tag">Demo &middot; fake data</span></h1>
  <p class="lead">Dedupes lead lists from {len(events)} marketing events into one record per person, credits
  each event on first touch and multi-touch, and follows every lead through SDR, BDR and sales review to an
  opportunity, including leads sent back to BDR. Built by Barton Taylor. <b>Data as of {AS_OF:%B %-d, %Y}</b>;
  report run {date.today():%B %-d, %Y}.</p>

  <div class="tiles">
    <div class="tile"><div class="label">Event list rows</div><div class="value">{len(scans):,}</div>
      <div class="sub">{len(events)} events</div></div>
    <div class="tile"><div class="label">Unique leads</div><div class="value">{len(leads):,}</div>
      <div class="sub">{len(scans) - len(leads):,} repeat or unmatched rows</div></div>
    <div class="tile"><div class="label">Leads at 2+ events</div><div class="value">{multi:,}</div>
      <div class="sub">{multi / len(leads):.0%} of leads</div></div>
    <div class="tile"><div class="label">Opportunities</div><div class="value">{len(opps):,}</div>
      <div class="sub">{len(opps) / len(leads):.1%} of leads</div></div>
    <div class="tile"><div class="label">Pipeline created</div><div class="value">{money(pipeline)}</div>
      <div class="sub">open opportunities</div></div>
    <div class="tile"><div class="label">Planted problems caught</div><div class="value">{score}</div>
      <div class="sub">test answer key</div></div>
  </div>

  <h2>Lead funnel</h2>
  <p class="muted">Unique leads that reached each stage. Hover a bar for the share of all potential leads.</p>
  {funnel_svg}

  <h2>Event performance</h2>
  <p class="muted"><b>First touch</b> credits each lead to the first event it attended. <b>Multi-touch</b>
  splits each opportunity equally across every event the lead attended before the opportunity was created.
  <b>SDR pass rate</b> is the share of called leads the SDR team passed to BDR; prize-drawing scans bring
  many more names but far fewer real prospects. Uncalled leads count as <b>waiting</b> within
  30 days of the event and <b>dropped</b> after that.</p>
  {backlog_html}
  <div class="scroll"><table class="compact"><thead><tr><th>Event</th><th class="num">Cost</th>
    <th class="num">New leads</th><th class="num">Repeat</th><th class="num">Called by SDR</th>
    <th class="num">SDR pass rate</th>
    <th class="num">SDR calls per opp</th><th class="num">Opps (first touch)</th>
    <th class="num">Pipeline (first touch)</th><th class="num">Pipeline (multi-touch)</th>
    <th class="num">Cost per opp</th><th class="num">Pipeline per $1</th></tr></thead>
    <tbody>{event_rows}</tbody></table></div>

  <h2>Overlap between events</h2>
  <p class="muted">How many leads each pair of events shares. Darker cells share more leads. The diagonal
  shows every unique lead at each event, including repeat attendees, so it's larger than the
  "New leads" column above.</p>
  <div class="scroll">{overlap_table}</div>

  <h2>Sent back to BDR</h2>
  <p class="muted">Why sales sent leads back, the BDR's estimated deal value, and how many the BDR team
  resubmitted. Open a reason below the table to see its leads, largest estimated value first. There is one
  row per send-back, so a lead sent back more than once appears more than once.</p>
  <div class="scroll"><table><thead><tr><th>Reason</th><th class="num">Sent back</th>
    <th class="num">Avg est. value</th><th class="num">Est. value range</th>
    <th class="num">Resubmitted</th><th class="num">Became opportunity</th></tr></thead>
    <tbody>{sb_rows}</tbody></table></div>
  <h3>Leads sent back, by reason</h3>
  {sb_blocks}

  <h2>Team performance</h2>
  <p class="muted">Estimated value is the BDR's deal estimate when a lead is sent to sales. Opps and opp
  value are the opportunities that came from the leads each person passed on, at today's amounts.</p>
  <h3>SDR team</h3><div class="scroll">{sdr_tbl}</div>
  <p class="muted small">* Only leads that later reached sales have an estimate.</p>
  <h3>BDR team</h3><div class="scroll">{bdr_tbl}</div>
  <h3>Sales review</h3><div class="scroll">{ae_tbl}</div>

  <h2>Exceptions to fix</h2>
  <p class="muted">Process and data problems the tracker found, with the action needed.</p>
  <div class="scroll"><table><thead><tr><th>Type</th><th>Check</th><th>Detail</th><th>Action needed</th>
    </tr></thead><tbody>{exc_rows}</tbody></table></div>

  <footer>All names, companies, events and amounts are fabricated for demonstration.
  Python standard library only.</footer>
</main></body></html>
"""

os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(DOCS_DIR, exist_ok=True)
out = os.path.join(OUT_DIR, "report.html")
with open(out, "w", encoding="utf-8") as f:
    f.write(page)
shutil.copyfile(out, os.path.join(DOCS_DIR, "index.html"))
print(f"Wrote {out} and docs/index.html. Open the report:\n    open {out}")
