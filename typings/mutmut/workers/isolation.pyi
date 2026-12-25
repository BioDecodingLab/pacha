# mutmut 3.8.1's runner of mutants, which tools/mutation_run.py extends, and its start of a child
# process.

from collections.abc import Callable, Iterable

from mutmut.runners.harness import PytestRunner

def run_in_fork(fn: Callable[[], int]) -> int: ...

class ForkRunner:
    max_workers: int
    test_runner: PytestRunner
    def __init__(
        self, max_workers: int, test_runner: PytestRunner, debug: bool = False
    ) -> None: ...
    def collect_stats(self, tests: Iterable[str] | None) -> int: ...
    def run_clean_tests(self, tests: Iterable[str]) -> int: ...
    def run_forced_fail(self) -> int: ...
