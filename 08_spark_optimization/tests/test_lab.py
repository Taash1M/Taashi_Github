import pytest
from pyspark.sql import functions as F
from spark_lab.data import GUEST
from spark_lab.experiments import (
    EXPERIMENTS,
    clean_with_python,
    clean_with_spark,
    join_broadcast,
    july_by_partition,
    july_by_timestamp,
)
from spark_lab.measure import run, settings


def plan(frame) -> str:
    return frame._jdf.queryExecution().executedPlan().toString()


@pytest.mark.parametrize("experiment", EXPERIMENTS, ids=lambda e: e.name)
def test_every_variant_gives_the_same_answer(spark, data, experiment):
    answers = [run(spark, variant, data)[0] for variant in experiment.variants]
    assert answers[0] and all(a == answers[0] for a in answers)


def test_only_the_partition_filter_skips_folders(spark, data):
    assert "PartitionFilters: [isnotnull(order_date" in plan(july_by_partition(spark, data))
    assert "PartitionFilters: []" in plan(july_by_timestamp(spark, data))


def test_the_hint_removes_the_shuffle_before_the_join(spark, data):
    assert "BroadcastHashJoin" in plan(join_broadcast(spark, data))
    assert "SortMergeJoin" not in plan(join_broadcast(spark, data))


def test_built_in_functions_keep_the_work_inside_spark(spark, data):
    assert "EvalPython" in plan(clean_with_python(spark, data))
    assert "EvalPython" not in plan(clean_with_spark(spark, data))


def test_the_data_really_is_skewed(spark, data):
    orders = spark.read.parquet(str(data / "orders_compacted"))
    share = orders.agg(F.avg((F.col("customer_id") == GUEST).cast("double"))).first()[0]
    assert 0.33 < share < 0.37


def test_settings_go_back_to_what_they_were(spark):
    before = spark.conf.get("spark.sql.shuffle.partitions")
    with settings(spark, {"spark.sql.shuffle.partitions": "7"}):
        assert spark.conf.get("spark.sql.shuffle.partitions") == "7"
    assert spark.conf.get("spark.sql.shuffle.partitions") == before


def test_measurements_come_from_the_run(spark, data):
    _, numbers = run(spark, EXPERIMENTS[2].variants[0], data)
    assert numbers["seconds"] > 0 and numbers["tasks"] > 0 and numbers["files_read"] == 12 and numbers["rows_read"] == 21_000
