# 08. Spark tuning lab: which advice is worth following

There is a lot of advice about slow Spark jobs. Some of it is old, and some makes things worse. This lab takes six common problems, writes the slow way and the fix, checks that both return the same answer, and times them on the same 12 million orders.

*Personal project on synthetic data. It isn't work done for an employer.*

## What helped

| Problem | Slow way | Fix | Change |
| --- | --- | --- | --- |
| Python function to clean text | Python UDF, row by row: 5.52 s | Built-in functions: **1.36 s** | 4.1 times faster |
| Same, with Spark's Arrow batches | Python UDF: 4.30 s | Built-in functions: **1.36 s** | 3.2 times faster |
| Many small files | 2,000 files: 2.19 s | 8 files: **0.79 s** | 2.8 times faster |
| Filter misses the partition column | 180 files, 12M rows: 1.29 s | 7 files, 0.5M rows: **0.74 s** | 1.7 times faster |
| Join to a table of 2M customers | Spark's own choice: 3.73 s | Broadcast hint: **3.04 s** | 1.2 times faster |

The partition filter reads 26 times fewer rows but saves only half a second here, because listing 180 folders takes most of what is left. On a larger table, reading fewer rows would matter much more.

## What did not help

| Advice | Before | After | What happened |
| --- | --- | --- | --- |
| Salt a skewed join by hand | 6.74 s | 18.65 s | **2.8 times slower.** The customer table is copied 16 times, so the shuffle grew from 1.0 GB to 3.3 GB |
| Turn on skew handling | 6.79 s | 6.74 s | No real change in total. The longest task fell from 2.56 s to 1.58 s, but four cores had other work to do meanwhile |
| Cache a table that is read once | 0.97 s | 2.35 s | **2.4 times slower.** Spark pays to store it and never reads it again |

One customer, the guest account, holds 35% of the orders. Hand salting was good advice before Spark 3. Spark now splits the large partition itself, as the plan shows (`SortMergeJoin(skew=true)`), so the first step is to check the plan, not to rewrite the join.

Times are the median of four runs after a warm-up, with the variants taking turns. The fastest and slowest runs, shuffle sizes and task times are in [`results/benchmark.json`](results/benchmark.json).

## Run it

Python 3.10 or later and Java 17 or 21. The data needs about 2.5 GB of disk.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src
python -m pytest tests                           # 12 tests, under a minute
python -m spark_lab.run                          # writes the data and rebuilds the tables above, about 8 minutes
python -m spark_lab.run --orders 1000000 --repeats 1     # a quick look
```

## Design choices

- **Same answer or no result.** The run stops if two variants disagree, because a faster wrong query isn't a fix.
- **Tests read the query plan.** They check that the partition filter skips folders, that the hint removes the sort-merge join and that built-in functions keep the work out of Python.
- **Numbers come from Spark.** Files, rows, shuffle size and task times are read from its monitoring API.

## Files

| Path | What it holds |
| --- | --- |
| [`src/spark_lab/experiments.py`](src/spark_lab/experiments.py) | Every slow way and every fix |
| [`src/spark_lab/data.py`](src/spark_lab/data.py) | The orders, the guest account and the small files |
| [`src/spark_lab/measure.py`](src/spark_lab/measure.py) | Timing and Spark's own numbers |
| [`src/spark_lab/run.py`](src/spark_lab/run.py) | Runs the variants in turn and compares answers |

## Limits

- One machine with four cores and a local disk. On a cluster, network shuffles and cloud storage make small files and skew cost far more, so the order of the table could change.
- A 35% skew on 12 million rows still fits in memory. Nothing spilled to disk, which is where skew usually hurts.
- Differences under about 10% are within the noise of these runs.
