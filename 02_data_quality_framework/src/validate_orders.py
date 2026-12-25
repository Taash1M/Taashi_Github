"""Check an orders file with Great Expectations. Good rows go on, bad rows are set aside with the reason.

    python src/validate_orders.py data/orders_sample.csv --allow-bad-share 0.05

The exit code is 0 when the file may be loaded and 1 when it may not, so a scheduler or CI job can stop on it.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("GX_ANALYTICS_ENABLED", "false")

import great_expectations as gx  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "great_expectations" / "orders_expectation_suite.json"


def load_suite(path: Path = SUITE) -> gx.ExpectationSuite:
    raw = json.loads(path.read_text())
    return gx.ExpectationSuite(name=raw["name"], expectations=raw["expectations"])


def check(orders: pd.DataFrame, suite: gx.ExpectationSuite) -> dict[int, list[str]]:
    """The row numbers that break a rule, with the rules they break."""
    if orders.empty:
        raise ValueError("the file has no rows")
    context = gx.get_context(mode="ephemeral")
    context.variables.progress_bars = {"globally": False}
    asset = context.data_sources.add_pandas("files").add_dataframe_asset("orders")
    batch = asset.add_batch_definition_whole_dataframe("all").get_batch(batch_parameters={"dataframe": orders})
    broken: dict[int, list[str]] = {}
    for result in batch.validate(suite, result_format="COMPLETE").results:
        rule = result.expectation_config
        if result.exception_info.get("raised_exception") or "unexpected_index_list" not in result.result:
            raise ValueError(f"could not check {rule.type} on {rule.kwargs.get('column')}: is the column there?")
        for row in result.result["unexpected_index_list"] or []:
            broken.setdefault(row, []).append(f"{rule.kwargs['column']}: {rule.type.removeprefix('expect_column_values_to_')}")
    return broken


def split(orders: pd.DataFrame, broken: dict[int, list[str]]) -> tuple[pd.DataFrame, pd.DataFrame]:
    bad = orders.loc[sorted(broken)].copy()
    bad["reasons"] = ["; ".join(broken[row]) for row in bad.index]
    return orders.drop(index=list(broken)), bad


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path, nargs="?", default=ROOT / "data" / "orders_sample.csv")
    parser.add_argument("--allow-bad-share", type=float, default=0.0, help="load the good rows when no more than this share is bad")
    parser.add_argument("--output", type=Path, default=ROOT / "output")
    options = parser.parse_args(arguments)
    orders = pd.read_csv(options.file, dtype={"order_id": "Int64", "customer_id": "Int64"})
    good, bad = split(orders, check(orders, load_suite()))
    options.output.mkdir(parents=True, exist_ok=True)
    good.to_csv(options.output / "orders_good.csv", index=False)
    bad.to_csv(options.output / "orders_set_aside.csv", index=False)
    share = len(bad) / len(orders)
    passed = share <= options.allow_bad_share
    print(f"{len(orders)} rows: {len(good)} good, {len(bad)} set aside ({share:.0%})")
    for row, reasons in bad["reasons"].items():
        print(f"  line {row + 2}: {reasons}")
    print("The file may be loaded." if passed else "The file is blocked.")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
