import subprocess
from datetime import date

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from cost_observatory.bills import write_bills
from cost_observatory.build import dbt_build
from cost_observatory.evaluate import match, raw_totals


def one(connection, sql):
    return connection.execute(sql).fetchone()[0]


def test_model_totals_equal_the_raw_bills(built):
    folder, connection = built
    modelled = dict(connection.execute(
        'select "ServiceProviderName", cast(sum("BilledCost") as double) from focus_cost_and_usage group by 1').fetchall())
    assert modelled == pytest.approx(raw_totals(folder), abs=0.01)


def test_the_obvious_queries_would_be_wrong(built):
    """Why the staging models exist: summing the main cost column misstates two of the three bills."""
    folder, _ = built
    raw = raw_totals(folder)
    gcp_before_credits = sum(pq.read_table(folder / "gcp.parquet", columns=["cost"])[0].to_pylist())
    assert gcp_before_credits > raw["Google Cloud"] * 1.02
    lines = pq.read_table(folder / "aws.parquet").to_pylist()
    without_negation = sum(r["line_item_unblended_cost"] for r in lines if r["line_item_line_item_type"] != "SavingsPlanNegation")
    assert without_negation > raw["AWS"] * 1.10


def test_every_team_split_adds_up_to_the_bill(built):
    _, connection = built
    rows = connection.execute("""
        select month, sum(allocated_cost), (select round(sum("EffectiveCost"), 2) from focus_cost_and_usage
                                            where "BillingPeriodStart" = month)
        from team_monthly_cost group by month""").fetchall()
    assert len(rows) == 6
    assert all(float(split) == float(bill) for _, split, bill in rows)


def test_tag_spellings_end_up_with_the_same_team(built):
    _, connection = built
    spellings = connection.execute("""
        select count(distinct map_keys("Tags")[1]) from focus_cost_and_usage where "x_Team" = 'search'""").fetchone()[0]
    assert spellings == 3


def test_untagged_cost_is_visible_before_it_is_shared_out(built):
    _, connection = built
    share = one(connection, """select sum("EffectiveCost") filter (where "x_Team" = 'untagged') / sum("EffectiveCost")
                               from focus_cost_and_usage""")
    assert 0.01 < share < 0.20


def test_unused_savings_plan_is_not_hidden(built):
    _, connection = built
    unused = one(connection, """select sum("EffectiveCost") from focus_cost_and_usage where "ChargeCategory" = 'Purchase'""")
    assert unused > 0


def test_an_unknown_team_fails_the_build(tmp_path):
    write_bills(tmp_path, seed=3)
    table = pq.read_table(tmp_path / "azure.parquet")
    rows = table.to_pylist()
    rows[0]["tags"] = '{"team": "not-a-team"}'
    pq.write_table(pa.Table.from_pylist(rows, schema=table.schema), tmp_path / "azure.parquet")
    with pytest.raises(subprocess.CalledProcessError):
        dbt_build(tmp_path)


def test_matching_counts_each_outcome():
    incidents = [{"kind": "spike", "team": "risk", "service": "BigQuery", "start": "2026-08-03", "days": 1},
                 {"kind": "creep", "team": "search", "service": "AmazonS3", "start": "2026-08-10", "days": 20}]
    alerts = [(date(2026, 8, 4), "risk", "BigQuery"), (date(2026, 8, 3), "growth", "BigQuery")]
    assert match(alerts, incidents) == {"incidents": 2, "found": 1, "delays": [1], "missed": ["creep"],
                                        "alerts": 2, "false_alerts": 1}


def test_bills_are_the_same_for_the_same_seed(tmp_path):
    for name in ("a", "b"):
        write_bills(tmp_path / name, seed=9)
    left, right = (pq.read_table(tmp_path / n / "aws.parquet") for n in ("a", "b"))
    assert left.equals(right)


def test_alerts_read_only_the_past(built):
    _, connection = built
    first_alert = one(connection, "select min(day) from cost_alerts")
    first_charge = one(connection, 'select min("ChargePeriodStart") from focus_cost_and_usage')
    assert (first_alert - first_charge).days >= 28
