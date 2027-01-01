"""Run mutmut with its timing split among the workers that then test the mutants (D-1119).

mutmut 3.8.1 runs every selected test twice, one after another, before its first mutant: once to
time each test and to learn which functions it reaches, and once more to prove that the tests
pass without a mutant. On 24 December 2026 the selection held 27,902 tests, so one core worked
for more than an hour while the step's other cores stood idle, and the nightly run hit its limit
of 360 minutes. This tool changes who runs those tests and leaves the rest to mutmut:

1. One pytest collection lists the tests and loads their modules. Every later process starts as
   a copy of this one, so none imports the modules again.
2. The workers time the tests in shares, and the tool merges what they learn into mutmut's state.
3. New workers run the tests that reach a scored function once more, without a mutant. A test
   that reaches none judges no mutant, so its second run would prove nothing.
4. mutmut's forced-fail run, its proof that a test can fail, gets a process of its own.

The process that mutmut copies for each mutant therefore runs no test. mutmut alone runs every
test there. rayon, the library behind the media digests, starts its threads at the first digest,
and a copy of the process has none of them. A test that computes a digest in the copy waits for
ever, so its mutant would end at the time limit and count as caught, even when no test catches it.

pytest by itself keeps the files of all runs of one user in one folder, and each run cleans up the
folders of older runs there as it ends. When two runs clean up the same old folder, one can put its
lock file into the folder while the other deletes it. The folder is then not empty, so pytest
warns, and the project's settings turn the warning into an error. On 27 December 2026 such an error
ended a share of the clean run, and the night tested no mutant. In the run of a mutant, the error
would count the mutant as caught. Every pytest run of this tool, that of each mutant included,
therefore keeps its tests' files in a folder of its own and removes the folder as it ends.

The modules, the selection of tests, the time limits and the rule for each verdict stay mutmut's
own, as [tool.mutmut] of pyproject.toml sets them. Run the tool from the repository's root::

    python -m tools.mutation_run 28
"""

import contextlib
import io
import multiprocessing
import os
import shutil
import sys
import tempfile
from collections.abc import Callable, Collection, Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import override

# Only the nightly run installs mutmut, so Pylint cannot import it in the pull-request checks.
# typings/mutmut holds the types that mypy reads there.
from mutmut import __main__ as command  # pylint: disable=import-error  # Nightly has it.
from mutmut.mutation.trampoline import (  # pylint: disable=import-error  # Nightly has it.
    set_mutant_under_test,
)
from mutmut.runners.harness import (  # pylint: disable=import-error  # Nightly has it.
    CollectTestsFailedException,
    PytestRunner,
)
from mutmut.state import state  # pylint: disable=import-error  # Nightly has it.
from mutmut.workers.isolation import (  # pylint: disable=import-error  # Nightly has it.
    ForkRunner,
    run_in_fork,
)

from tools.mutation_shares import split_into_shares


@dataclass(frozen=True, slots=True)
class ShareOutcome:
    """What one worker learned from one share of the tests.

    Attributes:
        exit_code: pytest's exit code, 0 when every test passed.
        output: What pytest printed, which names a failing test.
        durations: The seconds that each test took, in this share and in the worker's earlier
            ones; empty when the share was not timed.
        tests_by_function: The tests that reached each scored function; empty likewise.
        callers_by_function: The scored functions that called each one; empty likewise.
    """

    exit_code: int
    output: str
    durations: dict[str, float]
    tests_by_function: dict[str, set[str]]
    callers_by_function: dict[str, set[str]]


class OwnFolderRunner(PytestRunner):
    """mutmut's own runner of pytest, whose every run has a temporary folder of its own."""

    def __init__(self, folder: Path) -> None:
        """Set the place of the runs' folders.

        Args:
            folder: The folder that holds one folder for each run under way. The caller removes
                it, since a mutant that mutmut stops at its time limit leaves its own there.
        """
        super().__init__()
        self._folder = folder

    @override
    def execute_pytest(self, params: list[str], **kwargs: object) -> int:
        """Run pytest with a temporary folder that no other run reads or deletes.

        Args:
            params: pytest's arguments, without the temporary folder.
            **kwargs: What mutmut passes to ``pytest.main`` beside them, such as its plugins.

        Returns:
            pytest's exit code.
        """
        # A test may leave a file that cannot be deleted. The folder's name never comes back, so
        # the file disturbs no later run and must not change this run's verdict.
        with tempfile.TemporaryDirectory(dir=self._folder, ignore_cleanup_errors=True) as own:
            return super().execute_pytest([*params, f"--basetemp={own}/tests"], **kwargs)


def _time_share(runner: PytestRunner, share: list[str]) -> ShareOutcome:
    """Time a share's tests and note the scored functions that each one reaches."""
    # A worker runs several shares and mutmut's state keeps what each one taught, so an outcome
    # also repeats the worker's earlier shares. The merge adds the same facts again unchanged.
    learned = state()
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
        exit_code = runner.run_stats(tests=share)
    return ShareOutcome(
        exit_code,
        printed.getvalue(),
        dict(learned.duration_by_test),
        dict(learned.tests_by_mangled_function_name),
        dict(learned.function_dependencies),
    )


def _prove_share_clean(runner: PytestRunner, share: list[str]) -> ShareOutcome:
    """Run a share's tests without a mutant."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(printed):
        exit_code = runner.run_tests(mutant_name=None, tests=share)
    return ShareOutcome(exit_code, printed.getvalue(), {}, {}, {})


class SharingRunner(ForkRunner):
    """mutmut's own runner of mutants, whose process runs no test before it is copied for each one.

    Every run before the first mutant starts processes of its own, which end with the run.

    mutmut's setting ``process_isolation = "forkserver"`` also copies a process that has run no
    test. Its runner takes a mutant's tests in no order, though, while ForkRunner runs the quick
    ones first and so ends sooner on a mutant that they catch.
    """

    @override
    def collect_stats(self, tests: Iterable[str] | None) -> int:
        """Time the tests in shares and merge the outcomes into mutmut's state.

        Args:
            tests: The tests to time; none of them means the whole selection.

        Returns:
            0 when every test passed, 1 when pytest cannot list the tests, or else the exit code
            of a share that failed.
        """
        named = set(tests or ())
        if named:
            return self._run_shares(_time_share, named)
        # mutmut gives its own listings the name "list_all_tests", under which a scored function
        # that runs notes nothing. Under "stats", a function that runs as a module loads would
        # count as reached by the first test of each worker, which would judge its mutants for
        # nothing.
        set_mutant_under_test("list_all_tests")
        try:
            # Listing the tests also loads their modules here, before any worker starts as a copy
            # of this process, and mutmut later copies the same process for each mutant.
            selection = self.test_runner.list_all_tests().ids
        except CollectTestsFailedException:
            # mutmut shows what pytest printed, such as the module that failed to load, only
            # when this method returns.
            return 1
        finally:
            set_mutant_under_test("stats")
        return self._run_shares(_time_share, selection)

    @override
    def run_clean_tests(self, tests: Iterable[str]) -> int:
        """Run the tests that judge a mutant once more, without a mutant.

        Args:
            tests: The tests to run; none of them means every test that reaches a scored function.

        Returns:
            0 when every test passed, or else the exit code of a share that failed.
        """
        judges = set(tests) or set().union(*state().tests_by_mangled_function_name.values())
        return self._run_shares(_prove_share_clean, judges)

    @override
    def run_forced_fail(self) -> int:
        """Run the tests while mutmut makes every scored function fail.

        Returns:
            0 when no test failed, which stops mutmut, or else another exit code.
        """
        # The tests that run before the first failure may start threads, which the copies of this
        # process would lack.
        return run_in_fork(self.test_runner.run_forced_fail)

    def _run_shares(
        self, run: Callable[[PytestRunner, list[str]], ShareOutcome], tests: Collection[str]
    ) -> int:
        """Run the tests in shares, as many at once as the step has workers."""
        failed = 0
        learned = state()
        # Each worker starts as a copy of this process, as mutmut starts the run of each mutant.
        with ProcessPoolExecutor(self.max_workers, multiprocessing.get_context("fork")) as pool:
            shares = split_into_shares(tests, self.max_workers)
            for outcome in pool.map(partial(run, self.test_runner), shares):
                learned.duration_by_test.update(outcome.durations)
                for function, reached_by in outcome.tests_by_function.items():
                    learned.tests_by_mangled_function_name[function] |= reached_by
                for function, callers in outcome.callers_by_function.items():
                    learned.function_dependencies[function] |= callers
                if outcome.exit_code != 0:
                    print(outcome.output)  # noqa: T201 -- mutmut shows it when the run fails.
                    failed = outcome.exit_code
        return failed


def main(arguments: Sequence[str]) -> None:
    """Run mutmut over the code that [tool.mutmut] names; mutmut ends the process itself.

    Args:
        arguments: The number of workers, alone.
    """
    (workers,) = arguments
    folder = Path(tempfile.mkdtemp(prefix="mutation-"))
    starter = os.getpid()
    command.get_mutant_runner = lambda max_workers: SharingRunner(
        max_workers, OwnFolderRunner(folder)
    )
    try:
        command.cli.main(["run", "--max-children", workers], prog_name="mutmut")
    finally:
        # mutmut copies this process for each mutant, and an error in a copy climbs up to here
        # too. A copy that removed the folder would take the files of the mutants under way.
        if os.getpid() == starter:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main(sys.argv[1:])
