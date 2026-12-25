"""Run dbt for one folder of bills."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def dbt_build(folder: Path, variables: str = "{}", *, tests: bool = True) -> Path:
    """Build every model into folder/costs.duckdb and return that path."""
    database = folder / "costs.duckdb"
    environment = {**os.environ, "BILLS": str(folder.resolve()), "COST_DB": str(database.resolve())}
    command = [str(Path(sys.executable).parent / "dbt"), "--quiet", "build" if tests else "run",
               "--project-dir", str(ROOT / "dbt"), "--profiles-dir", str(ROOT / "dbt"),
               "--target-path", str((folder / "target").resolve()), "--log-path", str((folder / "logs").resolve()),
               "--vars", variables]
    if not tests:
        subprocess.run([*command[:2], "seed", *command[3:]], env=environment, check=True)
    subprocess.run(command, env=environment, check=True)
    return database
