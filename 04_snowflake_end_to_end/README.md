# 04 — Snowflake End-to-End Demo (Ingestion, Modeling, Optimization)

This project showcases how I approach **Snowflake-centric** data engineering:

- Raw → staging → marts flow
- dbt for transformations
- Basic performance tuning and clustering

## Components

- `sql/01_create_raw_table.sql`: Raw table definition.
- `sql/02_copy_into_raw.sql`: Example COPY INTO command.
- `sql/03_clustering_example.sql`: Example of performance optimization.
- `dbt_project/`: dbt models for staging and marts.
- `.github/workflows/ci.yml`: example workflow that compiles dbt against Snowflake. GitHub only runs workflows from the top of a repo, so this one is here to read, not running.

This is an early sketch: a few short files that show the pattern. It has not been run against a Snowflake account from this repo.
