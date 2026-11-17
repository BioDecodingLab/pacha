"""Write the step tables and test modules: python -m tools.scenario_steps --design PATH.

The command reads every input under tools/scenario_steps/realises/, writes one table and one
test module per feature file under tests/acceptance/steps/, and removes the tables and modules
that no input makes any more. It exits 1, and writes nothing, when an input breaks a rule of
tools/scenario_steps; it then names each broken rule. PACHA_DESIGN may name the design folder
in place of --design.
"""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from tools.scenario_steps import REALISES, STEPS, Design, Table, build


def _tables(design: Design) -> list[Table]:
    """Build the table of every use case that has an input."""
    tables = []
    for path in sorted(REALISES.glob("uc_*.json")):
        use_case = "UC-" + path.stem.removeprefix("uc_")
        tables.append(build(use_case, json.loads(path.read_text(encoding="utf-8")), design))
    return tables


def _outputs(tables: Sequence[Table]) -> dict[Path, str]:
    """Return the text of each file that the tables make, by its path."""
    files: dict[Path, str] = {}
    for table in tables:
        feature = STEPS / table.feature
        files[feature.with_suffix(".json")] = table.as_json()
        files[feature.with_name(f"test_{feature.stem}.py")] = table.test_module()
    return files


def main(arguments: Sequence[str] | None = None) -> int:
    """Write the files, or name every broken rule.

    Args:
        arguments: The command's arguments; None reads them from the command line.

    Returns:
        0 when the files are written, 1 when an input breaks a rule.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.scenario_steps")
    parser.add_argument("--dry-run", action="store_true", help="report and write nothing")
    parser.add_argument("--design", type=Path, help="the folder that holds ssd/op_map.json")
    options = parser.parse_args(arguments)
    folder = options.design or os.environ.get("PACHA_DESIGN")
    if folder is None:
        parser.error("name the design folder with --design or PACHA_DESIGN")
    tables = _tables(Design.read(Path(folder)))
    problems = [f"{table.use_case}: {problem}" for table in tables for problem in table.problems]
    if problems:
        sys.stdout.writelines(f"{problem}\n" for problem in problems)
        return 1
    files = _outputs(tables)
    made = set(STEPS.glob("*/uc_*.json")) | set(STEPS.glob("*/test_uc_*.py"))
    stale = sorted(made - files.keys())
    changed = sorted(
        p for p, text in files.items() if not p.exists() or p.read_text(encoding="utf-8") != text
    )
    if not options.dry_run:
        for path in changed:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(files[path], encoding="utf-8")
        for path in stale:
            path.unlink()
    rows = sum(len(table.rows) for table in tables)
    report = [
        f"tables: {len(tables)}, rows: {rows}, written: {len(changed)}, removed: {len(stale)}"
    ]
    sys.stdout.writelines(f"{line}\n" for line in report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
