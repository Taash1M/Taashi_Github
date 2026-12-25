import sys
from pathlib import Path

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cost_observatory.bills import write_bills  # noqa: E402
from cost_observatory.build import dbt_build  # noqa: E402


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("bills")
    write_bills(folder, seed=42)
    with duckdb.connect(str(dbt_build(folder)), read_only=True) as connection:
        yield folder, connection
