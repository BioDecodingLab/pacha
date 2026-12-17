"""The starts that the modules owe after a clock exchange completed (UC-10 E20.1).

Each module's wiring may add one start, such as Media's check of the cloud store. The core makes
one registry for each composition of its services and reads it once the composition is done, so
the starts reach the core in its signature and no wiring changes a list that every module shares
(C10 of D-1066).
"""

from collections.abc import Callable


class ExchangeStarts:
    """Collects the starts that the wirings add while the core composes its services.

    A start runs its work apart and answers whether it began; the core ignores the answer.
    """

    def __init__(self) -> None:
        """Begin with no start."""
        self._starts: list[Callable[[], object]] = []

    def add(self, start: Callable[[], object]) -> None:
        """Add the start of one module, which runs after each exchange that completed.

        Args:
            start: Starts the module's work, which runs on a thread apart (D-1059).
        """
        self._starts.append(start)

    def made(self) -> tuple[Callable[[], object], ...]:
        """Give the starts added so far, in the order of the wirings.

        Returns:
            The starts, which the core's composition keeps.
        """
        return tuple(self._starts)
