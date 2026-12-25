"""Build one set of bills, print what a finance partner would ask for, and draw one incident."""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

from .bills import write_bills  # noqa: E402
from .build import ROOT, dbt_build  # noqa: E402


def main(seed: int = 1) -> None:
    folder = ROOT / "data"
    write_bills(folder, seed)
    connection = duckdb.connect(str(dbt_build(folder)), read_only=True)
    print("Cost by team for the last full month, in dollars")
    print(connection.sql("""
        select team, direct_cost, allocated_cost - direct_cost as part_of_shared, allocated_cost
        from team_monthly_cost where month = (select max(month) from team_monthly_cost) order by allocated_cost desc"""))
    print("Most expensive alerts")
    print(connection.sql("select * from cost_alerts order by extra desc limit 5"))
    draw(connection, json.loads((folder / "incidents.json").read_text()), ROOT / "results" / "incident.svg")


def draw(connection: duckdb.DuckDBPyConnection, incidents: list[dict], path: Path) -> None:
    incident = max((i for i in incidents if i["kind"] == "left_running"), key=lambda i: i["extra_dollars"])
    key = [incident["team"], incident["service"]]
    days, cost = zip(*connection.execute("""
        select "ChargePeriodStart", cast(sum("EffectiveCost") as double) from focus_cost_and_usage
        where "x_Team" = ? and "ServiceName" = ? group by 1 order by 1""", key).fetchall(), strict=True)
    alerts = connection.execute("select day, cost from cost_alerts where team = ? and service = ?", key).fetchall()
    plt.rcParams.update({"font.size": 11, "svg.hashsalt": "cost", "axes.spines.top": False, "axes.spines.right": False})
    figure, axes = plt.subplots(figsize=(9, 3.4), layout="constrained")
    axes.plot(days, cost, color="#2563a8", linewidth=1.6)
    axes.scatter(*zip(*alerts, strict=True), color="#c2410c", zorder=3, s=30, label="alert")
    axes.legend(loc="lower right", frameon=False)
    axes.set_title(f"{incident['service']} cost for the {incident['team']} team, dollars a day", loc="left", fontsize=12)
    axes.set_ylim(0)
    axes.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    axes.grid(axis="y", color="#d4d4d4", linewidth=0.6)
    figure.savefig(path, metadata={"Date": None}, facecolor="white")
    plt.close(figure)


if __name__ == "__main__":
    main()
