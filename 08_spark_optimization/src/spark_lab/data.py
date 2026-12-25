"""Write a shop's orders the way they often look: one guest account with a third of the rows, and tiny files."""
from __future__ import annotations

import shutil
from pathlib import Path

from pyspark.sql import Column, SparkSession
from pyspark.sql import functions as F

GUEST = 0  # everyone who checks out without an account
GUEST_SHARE = 0.35
DAYS = 180


def pick(names: tuple[str, ...], position: Column) -> Column:
    return F.element_at(F.array(*map(F.lit, names)), (position + 1).cast("int"))


def write(spark: SparkSession, folder: Path, orders: int = 12_000_000, customers: int = 2_000_000,
          small_files: int = 2_000) -> None:
    shutil.rmtree(folder, ignore_errors=True)
    rows = spark.range(orders, numPartitions=8).select(
        F.col("id").alias("order_id"),
        F.when(F.rand(1) < GUEST_SHARE, GUEST).otherwise(F.floor(F.rand(2) * (customers - 1)) + 1)
        .cast("long").alias("customer_id"),
        F.expr(f"timestamp'2026-05-01 00:00:00' + make_dt_interval(0, 0, 0, floor(rand(3) * {DAYS * 86_400}))").alias("ordered_at"),
        F.round(F.rand(4) * 200 + 5, 2).cast("decimal(10,2)").alias("amount"),
        pick(("web", "app", "store", "phone"), F.floor(F.rand(5) * 4)).alias("channel"),
        F.concat(F.lit("  Promo-"), F.floor(F.rand(6) * 500).cast("string"), F.lit(" ")).alias("promo_code"),
        F.sha2(F.col("id").cast("string"), 256).alias("payload"),
    ).withColumn("order_date", F.to_date("ordered_at"))
    by_day = rows.repartition(8, "order_date").sortWithinPartitions("order_date")
    by_day.write.partitionBy("order_date").parquet(str(folder / "orders"))
    rows = spark.read.parquet(str(folder / "orders"))
    rows.drop("order_date").repartition(small_files).write.parquet(str(folder / "orders_small_files"))
    rows.drop("order_date").repartition(8).write.parquet(str(folder / "orders_compacted"))
    spark.range(customers, numPartitions=4).select(
        F.col("id").alias("customer_id"),
        pick(("consumer", "business", "school", "public"), F.col("id") % 4).alias("segment"),
        F.sha2(F.col("id").cast("string"), 256).alias("email_hash"),
    ).write.parquet(str(folder / "customers"))
