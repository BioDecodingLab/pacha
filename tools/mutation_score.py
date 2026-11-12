"""Check that the tests catch at least 80% of the mutants of the core rules (D-1119).

mutmut changes the code that ``[tool.mutmut]`` in pyproject.toml names in small ways, the
mutants, and runs the tests against each. A mutant that a test fails on, or that makes a
test hang, is caught. The nightly run fails when the caught share falls under THRESHOLD,
and also when mutmut wrote no ``.meta`` file, since mutmut then never read the code.

Run it on mutmut's folder after ``mutmut run`` and ``mutmut export-cicd-stats``::

    python -m tools.mutation_score mutants
"""

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict

# The score of D-1119 for the Python core rules; the Rust crate has its own, of 90%.
THRESHOLD: Final = 80
_STATS_FILE: Final = "mutmut-cicd-stats.json"


@dataclass(frozen=True, slots=True)
class MutantCounts:
    """What mutmut found for every mutant of one run.

    Attributes:
        killed: Mutants on which a test failed.
        survived: Mutants on which every test passed.
        timeout: Mutants that made a test hang.
        total: Every mutant of the run.
        skipped: Mutants that mutmut did not run.
    """

    killed: int
    survived: int
    timeout: int
    total: int
    skipped: int

    @property
    def percent_caught(self) -> float:
        """The share of the mutants that ran which the tests caught, in percent."""
        ran = self.total - self.skipped
        if ran == 0:
            return 100.0
        return 100.0 * (self.killed + self.timeout) / ran


class _Stats(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    killed: int
    survived: int
    timeout: int
    total: int
    skipped: int


class _Meta(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    hash_by_function_name: dict[str, str]


def meta_files(mutants: Path) -> list[Path]:
    """List the ``.meta`` files that mutmut writes, one per source file it read.

    Args:
        mutants: mutmut's folder.

    Returns:
        The files in path order; none when the folder is absent or mutmut stopped early.
    """
    return sorted(mutants.rglob("*.meta")) if mutants.is_dir() else []


def mutated_functions(metas: Sequence[Path]) -> int:
    """Count the functions in which mutmut made mutants.

    Args:
        metas: mutmut's ``.meta`` files.

    Returns:
        The number of mutated functions; 0 while the core rules hold no code.
    """
    return sum(
        len(_Meta.model_validate_json(meta.read_text(encoding="utf-8")).hash_by_function_name)
        for meta in metas
    )


def read_counts(mutants: Path) -> MutantCounts | None:
    """Read the counts that ``mutmut export-cicd-stats`` wrote.

    Args:
        mutants: mutmut's folder.

    Returns:
        The counts, or None when mutmut wrote none.
    """
    stats_file = mutants / _STATS_FILE
    if not stats_file.exists():
        return None
    stats = _Stats.model_validate(json.loads(stats_file.read_text(encoding="utf-8")))
    return MutantCounts(
        killed=stats.killed,
        survived=stats.survived,
        timeout=stats.timeout,
        total=stats.total,
        skipped=stats.skipped,
    )


def main(arguments: Sequence[str]) -> int:
    """Print the caught share and fail when it falls under THRESHOLD.

    Args:
        arguments: The path of mutmut's folder, alone.

    Returns:
        0 when the share reaches THRESHOLD or the code holds no mutant yet, 1 when the share
        falls under it or mutmut never read the code.
    """
    mutants = Path(arguments[0])
    metas = meta_files(mutants)
    # mutmut writes one .meta file per source file it reads, even an empty one, so a run
    # without any stopped before the code, and passing it would leave D-1119's score unchecked.
    if not metas:
        print(  # noqa: T201 -- nightly.sh shows this line.
            f"mutation: no .meta file in {mutants}, so mutmut never read the code",
        )
        return 1
    if mutated_functions(metas) == 0:
        print("mutation: no mutants yet")  # noqa: T201 -- nightly.sh shows this line.
        return 0
    counts = read_counts(mutants)
    if counts is None:
        print(  # noqa: T201 -- nightly.sh shows this line.
            "mutation: mutmut made mutants but no test ran on them",
        )
        return 1
    passed = counts.percent_caught >= THRESHOLD
    verdict = "reaches" if passed else "is under"
    print(  # noqa: T201 -- nightly.sh shows this line.
        f"mutation: {counts.percent_caught:.1f}% of {counts.total - counts.skipped} mutants "
        f"caught, which {verdict} the threshold of {THRESHOLD}%",
    )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
