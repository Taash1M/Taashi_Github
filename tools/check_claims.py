#!/usr/bin/env python3
"""
check_claims.py — verify test-count claims in this repo's Markdown files
against actual pytest collection results.

WHAT IT DOES
    Scans every tracked *.md file for two kinds of claims:
      1. Per-project totals, e.g. "37 tests", "pytest (30 tests)",
         "# 33 tests, all passing" appearing in prose/tables near a
         top-level "NN_project_name/" directory reference.
      2. Per-file claims in tree-listing contexts, e.g.
         "test_bias_detection.py        # 11 tests"

    For each claim, it runs `pytest --collect-only -q` (scoped to the
    project directory, or to the single test file for per-file claims)
    and compares the collected item count to the claimed number.

DEPENDENCY PREREQUISITE (per project)
    Each project directory with tests has its own requirements.txt.
    This script does NOT install dependencies. Before running it against
    a given project, that project's virtual environment must already be
    set up and have its requirements.txt installed, e.g.:

        python3 -m venv /tmp/venvs/18
        /tmp/venvs/18/bin/pip install -r 18_multi_agent_orchestration/requirements.txt pytest
        /tmp/venvs/18/bin/python tools/check_claims.py

    If the environment is not ready, pytest --collect-only will fail
    (non-zero exit distinct from a collected-items run) and this script
    exits 2, naming the project and its requirements.txt rather than
    guessing or falling back to a grep-based count.

USAGE
    python3 tools/check_claims.py [path-to-repo-root] [--only NN]

    --only NN checks a single project, such as --only 22. CI uses it so
    that each project can run in its own environment.

    Runs from the current Python interpreter (invoke with the
    appropriate per-project venv's interpreter — this script has no
    hardcoded venv paths and makes no assumption about which project's
    dependencies are importable in the running interpreter; if a
    project's tests fail to collect because of missing dependencies,
    that project is reported as exit-code-2 environment-not-ready
    rather than a false claims mismatch).

EXIT CODES
    0 = all claims matched a fresh pytest collection count
    1 = at least one claim did not match (mismatches printed)
    2 = at least one project's tests could not be collected at all
        (environment not ready — dependency install required; the
        offending project directory and its requirements.txt are named)

SCOPE / GUARANTEES
    - Self-contained: only reads the repo tree passed on the command
      line (default: current working directory). No network calls.
    - No hardcoded test counts. No employer-specific figures. No
      paths outside the repo.
    - Does not depend on change_ledger.csv or gate_log.md.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

PER_PROJECT_PATTERNS = [
    re.compile(r'(\d+)\s+tests?\b', re.IGNORECASE),
]
PER_FILE_PATTERN = re.compile(r'([A-Za-z0-9_]+\.py)\s*#\s*(\d+)\s+tests?\b')


def collect_count(target: Path, run_from: Path) -> int:
    """Run pytest --collect-only -q against `target`; return item count.

    `run_from` is the directory pytest is invoked from (the repo root);
    `target` is passed as a path relative to it. Raises RuntimeError if
    collection fails (environment not ready).
    """
    try:
        rel_target = target.relative_to(run_from)
    except ValueError:
        rel_target = target
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", str(rel_target)],
        cwd=str(run_from),
        capture_output=True,
        text=True,
    )
    out = proc.stdout + proc.stderr
    m = re.search(r'(\d+)\s+tests?\s+collected', out)
    if proc.returncode not in (0, 1) or not m:
        # returncode 1 with no "tests collected" line = collection error
        if "error" in out.lower() or m is None:
            raise RuntimeError(out.strip()[-2000:])
    return int(m.group(1)) if m else 0


def find_project_dirs(root: Path):
    return sorted(p for p in root.iterdir() if p.is_dir() and re.match(r'^\d{2}_', p.name))


def main():
    parser = argparse.ArgumentParser(description="Check test counts in Markdown files against pytest.")
    parser.add_argument("root", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--only", metavar="NN", help="check one project, by its two-digit number")
    args = parser.parse_args()
    root = args.root
    project_dirs = {p.name: p for p in find_project_dirs(root) if not args.only or p.name.startswith(f"{args.only}_")}
    if not project_dirs:
        print(f"No project folder matches {args.only}")
        return 1
    testable = {name: p for name, p in project_dirs.items() if (p / "tests").is_dir()}

    mismatches = []
    env_not_ready = []
    checked_projects = set()
    checked_files = set()

    md_files = sorted(root.rglob("*.md"))
    for md in md_files:
        if {".git", ".venv", "node_modules"} & set(md.parts):
            continue
        if args.only and md.relative_to(root).parts[0] not in project_dirs:
            continue
        try:
            text = md.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        # Which project does this md file belong to (if any)?
        rel = md.relative_to(root)
        project_name = rel.parts[0] if len(rel.parts) > 1 and rel.parts[0] in testable else None

        # Per-file claims: "test_x.py   # N tests"
        for fmatch in PER_FILE_PATTERN.finditer(text):
            fname, claimed = fmatch.group(1), int(fmatch.group(2))
            if project_name is None:
                continue
            test_file = testable[project_name] / "tests" / fname
            if not test_file.exists():
                continue
            key = (project_name, fname)
            if key in checked_files:
                continue
            checked_files.add(key)
            try:
                actual = collect_count(test_file, root)
            except RuntimeError as e:
                env_not_ready.append((project_name, str(testable[project_name] / "requirements.txt"), str(e)))
                continue
            if actual != claimed:
                mismatches.append(f"{md.relative_to(root)}: {fname} claims {claimed} tests, collected {actual}")

        # Per-project totals: only check once per project, using the
        # clearest signal -- a claim appearing in that project's own README.
        if project_name and project_name not in checked_projects:
            if rel.parts[-1] == "README.md" and len(rel.parts) == 2:
                claims_here = set()
                for line in text.split("\n"):
                    if PER_FILE_PATTERN.search(line):
                        continue  # per-file claim, already checked separately
                    for m in PER_PROJECT_PATTERNS[0].finditer(line):
                        claims_here.add(int(m.group(1)))
                if claims_here:
                    checked_projects.add(project_name)
                    try:
                        actual = collect_count(testable[project_name], root)
                    except RuntimeError as e:
                        env_not_ready.append((project_name, str(testable[project_name] / "requirements.txt"), str(e)))
                        continue
                    bad = claims_here - {actual}
                    if bad:
                        mismatches.append(
                            f"{project_name}/README.md: claims {sorted(bad)} tests, collected {actual}"
                        )

    if env_not_ready:
        print("ENVIRONMENT NOT READY -- cannot verify claims for:")
        for proj, req, _ in env_not_ready:
            print(f"  - {proj} (install: {req})")
        return 2

    if mismatches:
        print("CLAIM MISMATCHES FOUND:")
        for m in mismatches:
            print(f"  - {m}")
        return 1

    print(f"All claims verified OK. Projects checked: {sorted(checked_projects)}. "
          f"Per-file claims checked: {len(checked_files)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
