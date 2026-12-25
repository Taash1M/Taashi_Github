"""Each experiment is one question with several ways to ask it. Every way has to return the same answer."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

SALTS = 16


@dataclass(frozen=True)
class Variant:
    name: str
    query: Callable[[SparkSession, Path], DataFrame]
    settings: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Experiment:
    name: str
    question: str
    variants: tuple[Variant, ...]  # the first one is the version that people usually start with


def read(name: str) -> Callable[[SparkSession, Path], DataFrame]:
    return lambda spark, data: spark.read.parquet(str(data / name))


def by_channel(frame: DataFrame) -> DataFrame:
    return frame.groupBy("channel").agg(F.sum("amount").alias("amount"), F.count("*").alias("orders"))


# 1. Small files
def total_from(name: str) -> Callable[[SparkSession, Path], DataFrame]:
    return lambda spark, data: by_channel(read(name)(spark, data))


# 2. Partition pruning
def july_by_timestamp(spark: SparkSession, data: Path) -> DataFrame:
    return by_channel(read("orders")(spark, data).where("ordered_at >= '2026-07-01' and ordered_at < '2026-07-08'"))


def july_by_partition(spark: SparkSession, data: Path) -> DataFrame:
    return by_channel(read("orders")(spark, data).where("order_date between '2026-07-01' and '2026-07-07'"))


# 3. Join to a mid-sized table
def by_segment(joined: DataFrame) -> DataFrame:
    return joined.groupBy("segment").agg(F.sum("amount").alias("amount"), F.count("*").alias("orders"))


def join_customers(spark: SparkSession, data: Path) -> DataFrame:
    customers = read("customers")(spark, data).select("customer_id", "segment")
    return by_segment(read("orders_compacted")(spark, data).join(customers, "customer_id"))


def join_broadcast(spark: SparkSession, data: Path) -> DataFrame:
    customers = read("customers")(spark, data).select("customer_id", "segment")
    return by_segment(read("orders_compacted")(spark, data).join(F.broadcast(customers), "customer_id"))


# 4. The same join when the second table is too big to broadcast
NO_BROADCAST = {"spark.sql.autoBroadcastJoinThreshold": "-1"}


def join_wide(spark: SparkSession, data: Path) -> DataFrame:
    """Carry the payload through the shuffle, as a job that writes the joined rows would."""
    orders = read("orders_compacted")(spark, data).select("customer_id", "amount", "payload")
    joined = orders.join(read("customers")(spark, data), "customer_id")
    return joined.groupBy("segment").agg(F.sum("amount").alias("amount"), F.max(F.xxhash64("payload", "email_hash")).alias("check"))


def join_salted(spark: SparkSession, data: Path) -> DataFrame:
    """Split every customer into 16 by hand, and copy the other table 16 times to match."""
    orders = read("orders_compacted")(spark, data).select("customer_id", "amount", "payload")
    orders = orders.withColumn("salt", (F.xxhash64("payload") % SALTS + SALTS) % SALTS)
    customers = read("customers")(spark, data).withColumn("salt", F.explode(F.expr(f"sequence(0L, {SALTS - 1}L)")))
    joined = orders.join(customers, ["customer_id", "salt"])
    return joined.groupBy("segment").agg(F.sum("amount").alias("amount"), F.max(F.xxhash64("payload", "email_hash")).alias("check"))


# 5. Python UDF
def clean_with_python(spark: SparkSession, data: Path) -> DataFrame:
    clean = F.udf(lambda code: code.strip().lower().replace("promo-", ""), "string")
    return top_codes(read("orders_compacted")(spark, data).withColumn("code", clean("promo_code")))


def clean_with_spark(spark: SparkSession, data: Path) -> DataFrame:
    code = F.replace(F.lower(F.trim("promo_code")), F.lit("promo-"))
    return top_codes(read("orders_compacted")(spark, data).withColumn("code", code))


def top_codes(frame: DataFrame) -> DataFrame:
    return frame.groupBy("code").agg(F.sum("amount").alias("amount")).orderBy(F.desc("amount"), "code").limit(20)


# 6. Cache something that is read once
def cached_once(spark: SparkSession, data: Path) -> DataFrame:
    return by_channel(read("orders_compacted")(spark, data).select("channel", "amount").cache())


EXPERIMENTS = (
    Experiment("Small files", "Sales by channel over all orders", (
        Variant("2,000 small files", total_from("orders_small_files")),
        Variant("8 larger files", total_from("orders_compacted")))),
    Experiment("Partition filter", "Sales by channel for one week", (
        Variant("Filter on the timestamp", july_by_timestamp),
        Variant("Filter on the partition column", july_by_partition))),
    Experiment("Mid-sized join", "Sales by customer segment", (
        Variant("Spark's own choice", join_customers),
        Variant("Broadcast hint", join_broadcast))),
    Experiment("Skewed join", "Same join, too big to broadcast, one customer with 35% of the rows", (
        Variant("Skew handling off", join_wide, NO_BROADCAST | {"spark.sql.adaptive.skewJoin.enabled": "false"}),
        Variant("Spark's default settings", join_wide, NO_BROADCAST),
        Variant("Salted by hand", join_salted, NO_BROADCAST))),
    Experiment("Python function", "Top promo codes after cleaning the text", (
        Variant("Python UDF, row by row", clean_with_python, {"spark.sql.execution.pythonUDF.arrow.enabled": "false"}),
        Variant("Python UDF, Arrow batches", clean_with_python, {"spark.sql.execution.pythonUDF.arrow.enabled": "true"}),
        Variant("Built-in functions", clean_with_spark))),
    Experiment("Cache", "Sales by channel, read once", (
        Variant("No cache", total_from("orders_compacted")),
        Variant("Cached first", cached_once))),
)
