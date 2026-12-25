"""Run every variant several times in turn, check that the answers agree and save the medians."""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from .data import write
from .experiments import EXPERIMENTS
from .measure import run, session

ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orders", type=int, default=12_000_000)
    parser.add_argument("--repeats", type=int, default=4)
    parser.add_argument("--keep-data", action="store_true", help="use the files from the last run")
    args = parser.parse_args()
    spark, data = session(), ROOT / "data"
    if not (args.keep_data and (data / "customers").exists()):
        write(spark, data, args.orders)
    report = {"orders": args.orders, "repeats": args.repeats, "spark": spark.version, "cores": 4, "experiments": []}
    for experiment in EXPERIMENTS:
        runs: dict[str, list[dict]] = {v.name: [] for v in experiment.variants}
        answers = []
        for repeat in range(args.repeats + 1):  # the first round only warms up
            for variant in experiment.variants:
                answer, numbers = run(spark, variant, data)
                answers.append(answer)
                if repeat:
                    runs[variant.name].append(numbers)
        if any(a != answers[0] for a in answers):
            raise SystemExit(f"{experiment.name}: the variants do not agree")
        rows = [{"variant": name, **{k: round(statistics.median(r[k] for r in taken), 2) for k in taken[0]},
                 "fastest": min(r["seconds"] for r in taken), "slowest": max(r["seconds"] for r in taken)}
                for name, taken in runs.items()]
        report["experiments"].append({"name": experiment.name, "question": experiment.question, "variants": rows})
        for row in rows:
            print(f"{experiment.name:<17}{row['variant']:<32}{row['seconds']:>7.2f}s ({row['fastest']:.2f} to {row['slowest']:.2f})"
                  f"  files {row['files_read']:>5.0f}  rows read {row['rows_read']:>10.0f}  shuffled {row['shuffled_mb']:>7} MB"
                  f"  spilled {row['spilled_mb']:>6} MB  longest task {row['longest_task_seconds']}s", flush=True)
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "benchmark.json").write_text(json.dumps(report, indent=2) + "\n")
    spark.stop()


if __name__ == "__main__":
    main()
