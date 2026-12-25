# 22. CDC lakehouse with provable erasure

A shop's orders change all day in PostgreSQL. Finance needs the lakehouse to agree with that database to the cent. Privacy law means that a customer can ask to be deleted, and "deleted" has to hold for old files, table history and replays too.

This project does both. It streams changes from PostgreSQL through Debezium and Kafka into Apache Iceberg, builds dbt models on top, compares every row with the source, and then erases a customer and searches the files to prove it.

*Personal project on synthetic data. It isn't work done for an employer.*

```mermaid
graph LR
    PG[("PostgreSQL")] -->|logical replication| DBZ["Debezium on<br/>Kafka Connect"]
    DBZ --> K[["Kafka, one topic per table"]]
    K --> S["Python sink<br/>checks contracts"]
    S --> L[("Iceberg: log<br/>every change, no personal data")]
    S --> C[("Iceberg: current<br/>latest version of each row")]
    S --> Q[("Quarantine")]
    L --> D["dbt marts<br/>on DuckDB"]
    C --> D
    PG -. row by row comparison .- C
```

## Results

One run on a 4-core Linux machine, saved in [`results/run.json`](results/run.json):

| Check | Result |
| --- | --- |
| Change events loaded | 177,373 in the first load, then 20,915 from ongoing changes |
| Load speed, one Python process | 22,747 events a second for the first load, 8,530 for updates |
| Crash between two commits, 14,000 events in flight | Recovered with nothing lost and nothing doubled |
| Row-by-row comparison with PostgreSQL | 4 of 4 tables identical, and money columns differ by 0.00 |
| Files still holding the customer's details after a normal Iceberg delete | 2 |
| Files holding them after erasure | 0 |
| Files holding them after replaying all 9,001 customer events from Kafka | 0 |

The updates are slower because each batch rewrites the affected data files.

## What is worth a look

**A delete in Iceberg doesn't delete.** It writes a new snapshot, and the old Parquet files keep the values. [`erase.py`](src/cdc_lakehouse/erase.py) blanks the row, expires the old snapshots, removes files that nothing refers to, and then opens every Parquet, Avro and JSON file left to look for the values.

**Metadata leaks too.** Iceberg stores the lowest and highest value of each column in its manifests. For an email column those are real addresses. The sink turns those statistics off for every column that the contract marks as personal.

**A replay can bring people back.** Kafka still holds the old messages. The sink checks a list of erased customers on every write, so rebuilding a table from Kafka keeps them erased.

**Offsets live in the table.** Each table stores the Kafka offsets it has read, in the same commit as the data. After a crash the sink asks the tables where to continue, so it doesn't depend on Kafka's own bookmark.

**The dbt test caught a real mistake.** The first version of the marts database held a copy of the customer table with emails in it, because the dbt plugin copies a whole source. `marts_hold_no_personal_columns` failed, and the source now names its columns.

## Run it

You need Docker, Python 3.11 or later and about 2 GB of free memory.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests        # 24 tests, no Docker needed
./run_demo.sh                 # full run, about two minutes after the images download
```

Try `./run_demo.sh --customers 500 --orders 4000 --changes 2000` for a smaller run.

## Files

| Path | What it holds |
| --- | --- |
| [`contracts/shop.yml`](contracts/shop.yml) | Columns, types, rules and which columns are personal |
| [`src/cdc_lakehouse/sink.py`](src/cdc_lakehouse/sink.py) | Exactly-once writes to Iceberg |
| [`src/cdc_lakehouse/erase.py`](src/cdc_lakehouse/erase.py) | Erasure and the search that checks it |
| [`src/cdc_lakehouse/reconcile.py`](src/cdc_lakehouse/reconcile.py) | Comparison with the source |
| [`dbt/`](dbt) | Order facts, customer history, open receivables, 15 data tests |
| [`infra/main.tf`](infra/main.tf) | The AWS version: S3, Glue and column-level access with Lake Formation |

## Limits

- The Terraform passes `terraform validate`. It has not been applied to an AWS account.
- The sink rewrites whole data files on update. That suits tables of this size. A table with billions of rows would need partitions or merge-on-read.
- Kafka makes purged records unreadable straight away, but its log files stay on the broker until the segment is cleaned up.
- Database backups and the PostgreSQL write-ahead log are outside this project. A real erasure process has to cover them.
