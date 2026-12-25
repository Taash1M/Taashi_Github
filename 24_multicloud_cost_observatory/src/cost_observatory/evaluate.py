"""Score the alerts against incidents we planted, and check the totals straight from the raw bills."""
from __future__ import annotations

import argparse
import json
import statistics
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pyarrow.parquet as pq

from .bills import write_bills
from .build import ROOT, dbt_build

GRACE_DAYS = 2  # an alert just after an incident ends still belongs to it

# What many teams start with: alert when a cost is half as high again as yesterday.
DAY_OVER_DAY = """
with daily as (
    select "ChargePeriodStart" as day, "x_Team" as team, "ServiceName" as service,
           cast(sum("EffectiveCost") as double) as cost
    from focus_cost_and_usage where "ChargeCategory" = 'Usage' and "x_Team" not in ('shared', 'untagged') group by all
), compared as (
    select *, lag(cost) over (partition by team, service order by day) as yesterday from daily
)
select day, team, service from compared where cost >= 1.5 * yesterday and cost - yesterday >= 150
"""


def raw_totals(folder: Path) -> dict[str, float]:
    """The amount each provider would invoice, read from the exports without any of the SQL models."""
    aws = pq.read_table(folder / "aws.parquet", columns=["line_item_unblended_cost"])
    azure = pq.read_table(folder / "azure.parquet", columns=["costInBillingCurrency"])
    gcp = pq.read_table(folder / "gcp.parquet", columns=["cost", "credits"]).to_pylist()
    return {"AWS": sum(aws[0].to_pylist()), "Microsoft": sum(azure[0].to_pylist()),
            "Google Cloud": sum(r["cost"] + sum(c["amount"] for c in r["credits"]) for r in gcp)}


def match(alerts: list[tuple], incidents: list[dict]) -> dict:
    """An alert counts for an incident when team, service and dates agree."""
    delays, missed, explained = [], [], set()
    for incident in incidents:
        first = date.fromisoformat(incident["start"])
        last = first + timedelta(days=incident["days"] - 1 + GRACE_DAYS)
        hits = [i for i, (day, team, service) in enumerate(alerts)
                if (team, service) == (incident["team"], incident["service"]) and first <= day <= last]
        explained.update(hits)
        if hits:
            delays.append((min(alerts[i][0] for i in hits) - first).days)
        else:
            missed.append(incident["kind"])
    return {"incidents": len(incidents), "found": len(delays), "delays": delays, "missed": missed,
            "alerts": len(alerts), "false_alerts": len(alerts) - len(explained)}


def one_seed(seed: int, tests: bool = False) -> dict:
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        write_bills(folder, seed)
        incidents = json.loads((folder / "incidents.json").read_text())
        with duckdb.connect(str(dbt_build(folder, tests=tests)), read_only=True) as connection:
            ours = connection.execute("select day, team, service from cost_alerts").fetchall()
            simple = connection.execute(DAY_OVER_DAY).fetchall()
            modelled = dict(connection.execute(
                'select "ServiceProviderName", cast(sum("BilledCost") as double) from focus_cost_and_usage group by 1').fetchall())
            charges = connection.execute("select count(*) from focus_cost_and_usage").fetchone()[0]
        raw = raw_totals(folder)
        return {"seed": seed, "charges": charges, "ours": match(ours, incidents), "day_over_day": match(simple, incidents),
                "largest_total_gap": max(abs(raw[p] - modelled[p]) for p in raw)}


def summarise(runs: list[dict], rule: str) -> dict:
    results = [r[rule] for r in runs]
    delays = [d for r in results for d in r["delays"]]
    alerts, false_alerts = sum(r["alerts"] for r in results), sum(r["false_alerts"] for r in results)
    incidents = sum(r["incidents"] for r in results)
    return {"incidents": incidents, "found": len(delays), "found_share": round(len(delays) / incidents, 3),
            "found_same_day": sum(d == 0 for d in delays), "median_days_to_alert": statistics.median(delays) if delays else None,
            "alerts": alerts, "false_alerts": false_alerts,
            "false_alerts_per_month": round(false_alerts / len(runs) / 6, 2),
            "missed": dict(sorted(Counter(m for r in results for m in r["missed"]).items()))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first-seed", type=int, default=101)
    parser.add_argument("--seeds", type=int, default=20)
    args = parser.parse_args()
    seeds = range(args.first_seed, args.first_seed + args.seeds)
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = list(pool.map(one_seed, seeds))
    report = {"seeds": list(seeds), "charges_checked": sum(r["charges"] for r in runs),
              "largest_gap_between_raw_bill_and_model_dollars": round(max(r["largest_total_gap"] for r in runs), 4),
              "our_alerts": summarise(runs, "ours"), "day_over_day_rule": summarise(runs, "day_over_day")}
    (ROOT / "results" / "evaluation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
