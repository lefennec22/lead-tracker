# Event Lead Tracker

A working demo of a marketing-to-sales lead tracker. It takes the lead lists from
seven marketing events, dedupes them into one record per person, credits each
event on first touch and multi-touch, and follows every lead through the
sales-development funnel to an opportunity, including leads sales sends back.

Trade-show lists are prize-drawing badge scans: about 3x more names than a normal
booth list, but far fewer real prospects. The tracker shows the cost of that in SDR
pass rate, SDR calls per opportunity and cost per opportunity.

The SDR team makes first calls at a fixed daily capacity, so big lists take weeks to
work. The November trade show (2x West Coast Tech Expo's scans) is still being worked
as of the data date: the report shows how many leads are waiting, the team's recent
pace and when the list should be cleared. Uncalled leads more than 30 days old count
as dropped.

**[View the live report](https://lefennec22.github.io/lead-tracker/)** · all data is fake

## The funnel

```
Potential lead -> SDR call(s) -> BDR call(s) -> Sent to sales -> Sales review
                                     ^                                |
                                     |---- Sent back to BDR <---------+---> Opportunity created
```

## Results on the demo data

| | |
| --- | --- |
| Event list rows | 12,410 from 7 events |
| Unique leads after dedupe | 10,588 (1,672 attended 2+ events) |
| Opportunities | 258, about $13.5M of pipeline |
| SDR backlog | November trade show: 1,735 leads still waiting for a first call |
| SDR pass rate | 6–7% for trade-show prize-drawing scans vs. 24–42% for other events |
| Top send-back reason | "Too small for sales" (73 leads, all estimated under $20K) |
| Planted problems caught | 7 of 7, with no false alarms |

## How it works

1. **Dedupe** (`lead_tracker.py`): event list rows are matched on email, ignoring
   capitals and extra spaces. Each lead keeps every event it attended. Same name and
   company under a different email is flagged for review, not merged, because two
   people can share a name.
2. **Attribute:** first touch credits each lead to the first event it attended.
   Multi-touch splits each opportunity equally across every event the lead attended
   before the opportunity was created.
3. **Track the funnel:** each lead's activity is replayed in date order to find how
   far it got, its current stage and owner, how many times sales sent it back, and
   whether the BDR resubmitted it.
4. **Check:** service levels (sales review within 7 days, BDR follow-up within 14) and
   process rules (no skipped BDR stage, no opportunity without sales acceptance,
   no more than 2 send-backs), plus data checks (missing emails, activity dated
   before the lead existed, possible duplicate people).
5. **Report** (`build_report.py`): one HTML page with the funnel, event performance
   and cost, the overlap between events, send-back reasons, team performance and
   the exceptions to fix.

## Run it yourself

Requires Python 3.10+ and nothing else to install.

```
python3 generate_data.py    # fake events, lead lists and funnel activity, with 7 planted problems
python3 lead_tracker.py     # dedupe, attribution, funnel, exceptions
python3 build_report.py     # the HTML report
```

Set `PLANT_PROBLEMS = False` in `generate_data.py` for a clean data set. To see one
lead's full history, run `python3 lead_tracker.py their@email.com`.

## Files

| File | What it is |
| --- | --- |
| `data/events.csv` | Events: type, date, region, cost, how leads were captured |
| `data/event_leads.csv` | Raw lead list rows from each event (with overlap) |
| `data/lead_activity.csv` | Every SDR, BDR and sales step, with the BDR's estimated deal value |
| `data/team.csv` | SDRs, BDRs and sales reps |
| `output/leads.csv` | One row per unique lead: events, current stage, opportunity |
| `output/event_performance.csv` | Each event's leads, funnel, pipeline and cost, first and multi-touch |
| `output/event_overlap.csv` | Leads shared by each pair of events |
| `output/funnel_summary.csv` | Leads reaching each stage and conversion |
| `output/send_backs.csv` | Send-back reasons, estimated deal values and what happened next |
| `output/send_back_details.csv` | Every send-back: lead, estimated value, reps, outcome |
| `output/rep_performance.csv` | SDR, BDR and sales-rep volume, conversion, estimated value passed on and resulting opportunity value |
| `output/exceptions.csv` | Every flag, with the action needed |

---

Built by **Barton Taylor**, Revenue Operations and Incentive Compensation leader.
[LinkedIn](https://www.linkedin.com/in/barttaylor22/)
