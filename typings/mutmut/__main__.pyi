# The two names of mutmut 3.8.1's command that tools/mutation_run.py uses. mutmut ships its own
# types, but only the nightly run installs it, and mypy reads the tool in every check (D-1119).

from collections.abc import Callable, Sequence
from typing import NoReturn

from mutmut.workers.isolation import ForkRunner

get_mutant_runner: Callable[[int], ForkRunner]

class _Command:
    def main(self, args: Sequence[str], prog_name: str) -> NoReturn: ...

cli: _Command
