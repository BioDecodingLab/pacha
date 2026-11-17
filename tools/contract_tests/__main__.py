"""Write the operation contract tests of the modules that the command names.

The command exits 1, and writes nothing, when a contract names an operation that the code lacks
or places in another service, or when a formal clause names someone (D-1082).
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from tools.contract_tests.render import (
    TESTS,
    package_of,
    path_of_test,
    problems_of,
    read_contracts,
    read_model_names,
    read_placements,
    render_test,
    suffixes,
)
from tools.skeletons.output import OPERATIONS, formatted


def _say(line: str) -> None:
    sys.stdout.write(f"{line}\n")


def _files(design: Path, suffix: str) -> tuple[list[str], dict[Path, str]]:
    """Make every test file of one contracts file, or list what stops it."""
    contracts = read_contracts(design, suffix)
    placements = read_placements(OPERATIONS)
    package = package_of(suffix)
    problems = problems_of(contracts, placements, package)
    if problems:
        return problems, {}
    names = read_model_names(design)
    files = {
        path_of_test(suffix, contract.op): render_test(contract, placements[contract.op], names)
        for contract in contracts.contracts
    }
    return [], {path: formatted(str(path), text) for path, text in files.items()}


def _write(root: Path, files: dict[Path, str], folder: Path, *, dry_run: bool) -> None:
    """Write the files that changed, remove the stale ones and report what the run did."""
    written = [path for path, text in files.items() if _current(root / path) != text]
    stale = sorted(path.relative_to(root) for path in (root / folder).glob("test_*.py"))
    removed = [path for path in stale if path not in files]
    if not dry_run:
        for path in written:
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(files[path], encoding="utf-8")
        for path in removed:
            (root / path).unlink()
    _say(f"{folder}: written {len(written)}, removed {len(removed)}, tests {len(files)}")


def _current(path: Path) -> str | None:
    return path.read_text(encoding="utf-8") if path.exists() else None


def main(arguments: Sequence[str] | None = None) -> int:
    """Read the design contracts and write the tests of each named contracts file.

    Args:
        arguments: The command's arguments; None reads them from the command line.

    Returns:
        The exit status: 1 in each case that the module's docstring lists, 0 otherwise.
    """
    parser = argparse.ArgumentParser(prog="python -m tools.contract_tests", description=__doc__)
    parser.add_argument(
        "--module",
        action="append",
        required=True,
        choices=suffixes(),
        help="a contracts file to write the tests of, such as BC1a; repeat it for more",
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="the repository's root")
    parser.add_argument("--dry-run", action="store_true", help="report without writing")
    parser.add_argument("--design", type=Path, help="the folder that holds p4/design")
    options = parser.parse_args(arguments)
    # The design folder comes from the option or from PACHA_DESIGN, as tools/skeletons reads it.
    folder = options.design or os.environ.get("PACHA_DESIGN")
    if not folder:
        parser.error("name the design folder with --design or PACHA_DESIGN")
    design = Path(folder).expanduser()
    # Every file is made before any is written, so a problem leaves the tests as they were.
    made: list[tuple[str, dict[Path, str]]] = []
    for suffix in options.module:
        problems, files = _files(design, suffix)
        for problem in problems:
            _say(f"{suffix}: {problem}")
        if problems:
            return 1
        made.append((suffix, files))
    for suffix, files in made:
        _write(options.root, files, TESTS / suffix.lower(), dry_run=options.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
