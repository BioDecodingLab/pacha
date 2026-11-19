"""Check that each module of the core reaches its coverage floor (D-1119).

One figure for the whole core can hide a module with no tests at all, so the check sums
coverage.py's report per module and compares each sum with that module's floor. The share
counts statements and branches together, as coverage.py does in branch mode: (statements
run + branches taken) / (statements + branches). A statement that never ran therefore
lowers the share even when every branch ran, and a module without branches falls back to
its statements. Coverage stays a floor and never a goal (ADR-0011, D-1047).

Run it on the JSON report of coverage.py::

    python -m tools.coverage_floors build/checks/coverage.json
"""

import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Final

from pydantic import BaseModel, ConfigDict

# The floors of D-1119: the modules whose errors spread to every computer get the highest.
# A new package of the core enters this table with its floor before its first test runs.
FLOORS: Final[Mapping[str, int]] = {
    "shared_kernel": 90,
    "annotation": 90,
    "synchronisation": 90,
    "models": 85,
    "field_register": 85,
    "media": 85,
    "publication": 85,
    "local_api": 85,
    "desktop_shell": 80,
    "worker": 85,
}

_ROOT_PACKAGE: Final = "pacha"
# The models worker is a package of its own beside pacha, and D-1119 gives it the floor of the
# modules whose errors stay in one place.
_WORKER_PACKAGE: Final = "pacha_worker"
_WORKER_MODULE: Final = "worker"
# Files at the root of pacha, such as its __init__.py, count with the module of the
# highest floor, so nothing escapes a floor.
_ROOT_MODULE: Final = "shared_kernel"
# A file inside a package has two parts below pacha: the package and the file.
_PARTS_OF_A_PACKAGE_FILE: Final = 2


@dataclass(frozen=True, slots=True)
class Counts:
    """The numbers of one file in coverage.py's report, or the sums of a module's files.

    Attributes:
        statements: Statements that can run.
        covered_lines: Statements that ran.
        branches: Branches that can be taken.
        covered_branches: Branches that were taken.
    """

    statements: int
    covered_lines: int
    branches: int
    covered_branches: int

    def plus(self, other: "Counts") -> "Counts":
        """Add the numbers of another file to these.

        Args:
            other: The numbers to add.

        Returns:
            The sums of both.
        """
        return Counts(
            statements=self.statements + other.statements,
            covered_lines=self.covered_lines + other.covered_lines,
            branches=self.branches + other.branches,
            covered_branches=self.covered_branches + other.covered_branches,
        )


@dataclass(frozen=True, slots=True)
class ModuleShare:
    """The share of one module's statements and branches that the tests reached.

    Attributes:
        module: The package's name under pacha.
        counts: The sums of the module's files.
    """

    module: str
    counts: Counts

    @property
    def total(self) -> int:
        """Statements and branches that exist in the module."""
        return self.counts.statements + self.counts.branches

    @property
    def percent(self) -> float:
        """The share in percent; a module without code counts as fully covered."""
        if self.total == 0:
            return 100.0
        covered = self.counts.covered_lines + self.counts.covered_branches
        return 100.0 * covered / self.total


@dataclass(frozen=True, slots=True)
class Verdict:
    """The result of one module's check.

    Attributes:
        passed: True when the module reaches its floor.
        line: One line for the summary of the checks.
    """

    passed: bool
    line: str


class _Summary(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    num_statements: int
    covered_lines: int
    num_branches: int = 0
    covered_branches: int = 0


class _FileEntry(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    summary: _Summary


class _Report(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    files: dict[str, _FileEntry]


def module_of(path: str) -> str:
    """Name the module that a file of the core belongs to.

    Args:
        path: The file's path as coverage.py reports it, such as
            ``src/pacha/media/import_card.py``.

    Returns:
        The package's name under pacha, such as ``media``, or ``worker`` for a file of the
        models worker's package.
    """
    parts = PurePosixPath(path.replace("\\", "/")).parts
    # The last «pacha» or «pacha_worker» is the package, since a clone may sit in a folder of
    # either name too.
    root = max(
        index for index, part in enumerate(parts) if part in {_ROOT_PACKAGE, _WORKER_PACKAGE}
    )
    if parts[root] == _WORKER_PACKAGE:
        return _WORKER_MODULE
    below_root = parts[root + 1 :]
    if len(below_root) < _PARTS_OF_A_PACKAGE_FILE:
        return _ROOT_MODULE
    return below_root[0]


def shares_by_module(files: Mapping[str, Counts]) -> dict[str, ModuleShare]:
    """Sum the files of each module into the share that its floor applies to.

    Args:
        files: The counts of each file, by path.

    Returns:
        One share per module, by the module's name.
    """
    totals: dict[str, Counts] = {}
    for path, counts in files.items():
        module = module_of(path)
        totals[module] = totals.get(module, Counts(0, 0, 0, 0)).plus(counts)
    return {module: ModuleShare(module, counts) for module, counts in totals.items()}


def judge(share: ModuleShare) -> Verdict:
    """Compare one module's share with its floor.

    Args:
        share: The module's share.

    Returns:
        Whether the module passes, with one line for the summary.
    """
    floor = FLOORS.get(share.module)
    if floor is None:
        return Verdict(passed=False, line=f"{share.module}: no floor in tools/coverage_floors.py")
    if share.total == 0:
        return Verdict(passed=True, line=f"{share.module}: no code yet")
    measured = (
        f"{share.percent:.1f}% of {share.counts.statements} statements"
        f" and {share.counts.branches} branches"
    )
    if share.percent < floor:
        return Verdict(
            passed=False,
            line=f"{share.module}: {measured}, under its floor of {floor}%",
        )
    return Verdict(passed=True, line=f"{share.module}: {measured}, floor {floor}%")


def read_report(report: Path) -> dict[str, Counts]:
    """Read the counts of each file from coverage.py's JSON report.

    Args:
        report: The path of the report that ``coverage json`` wrote.

    Returns:
        The counts of each file, by path.
    """
    parsed = _Report.model_validate_json(report.read_text(encoding="utf-8"))
    return {
        path: Counts(
            statements=entry.summary.num_statements,
            covered_lines=entry.summary.covered_lines,
            branches=entry.summary.num_branches,
            covered_branches=entry.summary.covered_branches,
        )
        for path, entry in parsed.files.items()
    }


def main(arguments: Sequence[str]) -> int:
    """Print one line per module and fail when any module misses its floor.

    Args:
        arguments: The path of coverage.py's JSON report, alone.

    Returns:
        0 when every module reaches its floor, 1 otherwise.
    """
    shares = shares_by_module(read_report(Path(arguments[0])))
    verdicts = [judge(shares[module]) for module in sorted(shares)]
    for verdict in verdicts:
        print(verdict.line)  # noqa: T201 -- the summary of check.sh reads this output.
    return 0 if all(verdict.passed for verdict in verdicts) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
