# 24. One cloud bill from three: AWS, Azure and Google Cloud

A company that runs on three clouds gets three bills in three formats. Finance asks two questions that none of them answers alone: what does each team cost us, and why did last Tuesday jump? The obvious query gets it wrong too. Summing the main cost column overstates the AWS bill, because Savings Plan lines appear twice, and the Google bill, because credits sit in a nested list.

This project puts the three exports into one table that uses [FOCUS](https://focus.finops.org/) column names, the open standard for cloud bills. It splits shared cost over the teams and flags unusual days. It then checks its totals against the raw files and scores its alerts against incidents planted in the data.

*Personal project on synthetic bills. It isn't work done for an employer.*

```mermaid
graph LR
    A["AWS<br/>Cost and Usage Report 2.0"] --> SA["stg_aws<br/>Savings Plan lines"]
    B["Azure<br/>cost and usage details"] --> SB["stg_azure<br/>tags as text"]
    G["Google Cloud<br/>billing export"] --> SG["stg_gcp<br/>nested credits"]
    SA --> F["focus_cost_and_usage"]
    SB --> F
    SG --> F
    F --> T["team_monthly_cost<br/>shared cost split to the cent"]
    F --> L["cost_alerts<br/>same weekday, last five weeks"]
```

## Results

20 made-up companies, six months each, 2.2 million charges and 240 planted incidents. The alert settings were chosen on five other companies first.

| | This project | Day-over-day rule (up by half since yesterday) |
| --- | --- | --- |
| Incidents found | **189 of 240 (79%)** | 157 of 240 (65%) |
| Found on the first day | 150 | 151 |
| False alerts in a month | **1.9** | 22.1 |

The largest gap between a raw bill and the modelled total was **$0.00**.

Of the 51 incidents missed, 24 were clusters left running, 18 were costs that crept up and 9 were one-day spikes. Slow creep is the hard one for this rule: after a few weeks, the higher cost becomes the new normal.

![Daily cost of Compute Engine for one team, with alerts on the days that a cluster was left running](results/incident.svg)

Full numbers are in [`results/evaluation.json`](results/evaluation.json).

## Run it

Python 3.11 or later. No cloud account is needed.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src
python -m pytest tests               # 10 tests, about 15 seconds
python -m cost_observatory.demo      # one company: cost by team, top alerts and the chart
python -m cost_observatory.evaluate  # rebuilds the table above, a few minutes
```

## Design choices

- **Two cost columns, one total.** `BilledCost` is what the invoice says. `EffectiveCost` spreads a Savings Plan fee over the use it paid for, and leaves the unused part in view. Both add up to the same bill, and a test holds them to it.
- **Shared cost is split by each team's own spend.** Rounding leaves a few cents over each month. They go to the largest remainders, so the split equals the bill exactly.
- **Missing tags stay visible.** They have their own `untagged` line in the table before they are shared out, because hiding them removes the reason to fix them.
- **A new team name fails the build.** Otherwise a typo in a tag becomes a new cost center.
- **Same weekday, median of five weeks.** Quiet weekends don't look like savings, and one bad week doesn't move the baseline.

## Files

| Path | What it holds |
| --- | --- |
| [`src/cost_observatory/bills.py`](src/cost_observatory/bills.py) | Writes the three exports and hides the incidents |
| [`dbt/models/staging`](dbt/models/staging) | One model for each cloud's quirks |
| [`dbt/models/focus`](dbt/models/focus) | The shared table |
| [`dbt/models/marts`](dbt/models/marts) | Cost by team, and alerts |
| [`src/cost_observatory/evaluate.py`](src/cost_observatory/evaluate.py) | Scoring, and totals taken straight from the raw files |

## Limits

- The bills copy the published column layouts with invented numbers. No real bill has been through this.
- It uses FOCUS names for the columns it needs. It hasn't been run through a FOCUS conformance check.
- All amounts are in US dollars.
- Batches that run on the first of the month still cause false alerts, because the rule only compares weekdays.
