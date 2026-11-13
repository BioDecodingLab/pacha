"""Check that cargo test catches at least 90% of the Rust loops' mutants (D-1119).

cargo-mutants changes the Rust loops in small ways, the mutants, and runs cargo test
against each. A mutant on which a test fails, or which makes a test hang, is caught. A
mutant that does not compile tests nothing, so it stays out of the share, as D-1119 counts
only the mutants that compile. The nightly run fails when the caught share falls under
THRESHOLD, and also when cargo-mutants wrote no outcomes, since it then never finished.

cargo-mutants copies rust/ alone into a temporary folder and first runs cargo test there
without any mutant, the baseline. When the baseline fails, for instance because a test
reads a file outside rust/, cargo-mutants tests no mutant and writes every count as 0. The
nightly run therefore fails unless the baseline passed, so a run that tested nothing never
reads as a clean one.

Run it on the outcomes that ``cargo mutants`` writes::

    python -m tools.rust_mutation_score build/nightly/mutants.out/outcomes.json
"""

import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict, JsonValue

# The score of D-1119 for the Rust crate. Small pure functions with property tests leave few
# mutants that change no behaviour, so the bar sits above the Python core's 80%.
THRESHOLD: Final = 90
# cargo-mutants names the run without a mutant «Baseline» and a passing run «Success».
_BASELINE: Final = "Baseline"
_SUCCESS: Final = "Success"


@dataclass(frozen=True, slots=True)
class RustMutantCounts:
    """What cargo-mutants found for every mutant of one run.

    Attributes:
        caught: Mutants on which a test failed.
        missed: Mutants on which every test passed.
        timeout: Mutants that made a test hang.
        unviable: Mutants that did not compile.
    """

    caught: int
    missed: int
    timeout: int
    unviable: int

    @property
    def compiled(self) -> int:
        """The number of mutants that compiled, on which the share rests."""
        return self.caught + self.missed + self.timeout

    @property
    def percent_caught(self) -> float:
        """The share of the compiled mutants that the tests caught, in percent."""
        if self.compiled == 0:
            return 100.0
        return 100.0 * (self.caught + self.timeout) / self.compiled


@dataclass(frozen=True, slots=True)
class RustMutationRun:
    """What one run of cargo-mutants found.

    Attributes:
        baseline_passed: True when cargo test passed on the copy of rust/ without a mutant.
        counts: What cargo-mutants found for every mutant.
    """

    baseline_passed: bool
    counts: RustMutantCounts


class _Scenario(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    # «Baseline» for the run without a mutant, an object that describes the mutant otherwise.
    scenario: JsonValue
    summary: str


class _Outcomes(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    caught: int
    missed: int
    timeout: int
    unviable: int
    outcomes: tuple[_Scenario, ...]


def read_run(outcomes: Path) -> RustMutationRun | None:
    """Read what cargo-mutants wrote about its run.

    Args:
        outcomes: The ``outcomes.json`` file of cargo-mutants.

    Returns:
        The run, or None when cargo-mutants wrote no file.
    """
    if not outcomes.exists():
        return None
    found = _Outcomes.model_validate_json(outcomes.read_text(encoding="utf-8"))
    return RustMutationRun(
        baseline_passed=any(
            entry.scenario == _BASELINE and entry.summary == _SUCCESS for entry in found.outcomes
        ),
        counts=RustMutantCounts(
            caught=found.caught,
            missed=found.missed,
            timeout=found.timeout,
            unviable=found.unviable,
        ),
    )


def main(arguments: Sequence[str]) -> int:
    """Print the caught share and fail when it falls under THRESHOLD.

    Args:
        arguments: The path of the ``outcomes.json`` file, alone.

    Returns:
        0 when the share reaches THRESHOLD or the crate holds no mutant that compiles, 1
        when the share falls under it, the baseline failed or cargo-mutants wrote no
        outcomes.
    """
    outcomes = Path(arguments[0])
    run = read_run(outcomes)
    if run is None:
        print(  # noqa: T201 -- nightly.sh shows this line.
            f"rust mutation: no {outcomes}, so cargo-mutants never finished",
        )
        return 1
    if not run.baseline_passed:
        print(  # noqa: T201 -- nightly.sh shows this line.
            "rust mutation: cargo test failed on the copy of rust/ without a mutant, "
            "so cargo-mutants tested no mutant",
        )
        return 1
    counts = run.counts
    if counts.compiled == 0:
        print("rust mutation: no mutants yet")  # noqa: T201 -- nightly.sh shows this line.
        return 0
    passed = counts.percent_caught >= THRESHOLD
    verdict = "reaches" if passed else "is under"
    print(  # noqa: T201 -- nightly.sh shows this line.
        f"rust mutation: {counts.percent_caught:.1f}% of {counts.compiled} mutants caught, "
        f"which {verdict} the threshold of {THRESHOLD}%",
    )
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
