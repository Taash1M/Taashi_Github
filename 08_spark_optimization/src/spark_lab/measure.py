"""Time a query and read what Spark did from its own monitoring API."""
from __future__ import annotations

import json
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from pyspark.sql import SparkSession

from .experiments import Variant

LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def session(cores: int = 4, memory: str = "6g") -> SparkSession:
    return (SparkSession.builder.master(f"local[{cores}]").appName("spark-lab")
            .config("spark.driver.memory", memory).config("spark.driver.bindAddress", "127.0.0.1")
            .config("spark.driver.host", "127.0.0.1").config("spark.sql.session.timeZone", "UTC")
            .config("spark.ui.showConsoleProgress", "false").config("spark.log.level", "ERROR").getOrCreate())


@contextmanager
def settings(spark: SparkSession, values: dict[str, str]):
    before = {key: spark.conf.get(key, None) for key in values}
    for key, value in values.items():
        spark.conf.set(key, value)
    try:
        yield
    finally:
        for key, value in before.items():
            if value is None:
                spark.conf.unset(key)
            else:
                spark.conf.set(key, value)


def api(spark: SparkSession, path: str) -> Any:
    port = spark.sparkContext.uiWebUrl.rsplit(":", 1)[1]
    with LOCAL.open(f"http://127.0.0.1:{port}/api/v1/applications/{spark.sparkContext.applicationId}/{path}", timeout=20) as answer:
        return json.load(answer)


def run(spark: SparkSession, variant: Variant, data: Path) -> tuple[list[tuple], dict[str, float]]:
    """The answer, sorted, and what it took to get it."""
    spark.catalog.clearCache()
    known = {s["stageId"] for s in api(spark, "stages")}
    with settings(spark, variant.settings):
        started = time.perf_counter()
        answer = variant.query(spark, data).collect()
        seconds = time.perf_counter() - started
    time.sleep(0.3)  # the monitoring store is filled in the background
    stages = [s for s in api(spark, "stages") if s["stageId"] not in known and s["status"] == "COMPLETE"]
    latest = api(spark, "sql?details=true&planDescription=false&length=9999")[-1]
    scans = [{m["name"]: m["value"] for m in node["metrics"]} for node in latest["nodes"]
             if node["nodeName"].startswith("Scan")]
    longest = 0.0
    for stage in stages:
        if stage["numCompleteTasks"] > 1:
            summary = api(spark, f"stages/{stage['stageId']}/{stage['attemptId']}/taskSummary?quantiles=0.5,1.0")
            longest = max(longest, summary["executorRunTime"][1] / 1000)
    return sorted(tuple(row) for row in answer), {
        "seconds": round(seconds, 2), "tasks": sum(s["numCompleteTasks"] for s in stages),
        "files_read": sum(int(s["number of files read"].replace(",", "")) for s in scans),
        "rows_read": sum(int(s["number of output rows"].replace(",", "")) for s in scans),
        "shuffled_mb": round(sum(s["shuffleWriteBytes"] for s in stages) / 1e6, 1),
        "spilled_mb": round(sum(s["diskBytesSpilled"] for s in stages) / 1e6, 1),
        "longest_task_seconds": round(longest, 2)}
