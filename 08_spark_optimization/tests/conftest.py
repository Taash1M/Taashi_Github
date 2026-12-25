import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from spark_lab.data import write  # noqa: E402
from spark_lab.measure import session  # noqa: E402


@pytest.fixture(scope="session")
def spark():
    running = session(cores=2, memory="2g")
    yield running
    running.stop()


@pytest.fixture(scope="session")
def data(spark, tmp_path_factory):
    folder = tmp_path_factory.mktemp("lake") / "data"
    write(spark, folder, orders=20_000, customers=1_000, small_files=20)
    return folder
