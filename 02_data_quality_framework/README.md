# 02. Data quality gate for an orders file

A bad file should stop before it reaches the revenue table, and somebody should be able to see which rows were wrong and why. This gate checks an orders file with Great Expectations. Good rows go on, bad rows are set aside with the reason, and the exit code tells the scheduler whether to load.

*Personal project on made-up data. It isn't work done for an employer.*

```mermaid
graph LR
    F["orders.csv"] --> C["Seven rules<br/>Great Expectations"]
    C -->|good rows| G["orders_good.csv"]
    C -->|bad rows and reasons| B["orders_set_aside.csv"]
    C --> E{"Too many bad?"}
    E -->|no, exit 0| L["Load"]
    E -->|yes, exit 1| S["Stop the job"]
```

The sample file has nine rows, six of them wrong on purpose:

```text
$ python src/validate_orders.py
9 rows: 3 good, 6 set aside (67%)
  line 4: order_total: be_between
  line 5: currency: match_regex
  line 6: customer_id: not_be_null
  line 7: order_id: be_unique
  line 8: order_id: be_unique
  line 9: ordered_at: match_regex
The file is blocked.
```

## Run it

Python 3.10 to 3.13.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests                                              # 11 tests
python src/validate_orders.py                                       # blocked, exit code 1
python src/validate_orders.py data/orders_clean.csv                 # passes, exit code 0
```

`--allow-bad-share 0.05` lets a file through when no more than 5% of its rows are bad. The default is zero.

## Design choices

- **Rules live in [a JSON file](great_expectations/orders_expectation_suite.json),** so an analyst can review them without reading Python.
- **Every rule has a test that breaks it.** A rule that never fails in a test might not be checking anything.
- **Both copies of a repeated order are set aside.** The gate can't know which one is right.
- **A missing column or an empty file stops the run.** Zero bad rows out of zero should never read as a pass.

## Limits

It checks one file at a time with pandas, so it suits files that fit in memory.
