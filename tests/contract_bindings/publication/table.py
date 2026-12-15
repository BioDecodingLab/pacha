"""A contract world built from tables: one arrangement, precondition and reading per clause.

Each binding of a command of Publication and analysis fills these tables over the shared
PublicationWorld, so the binding reads as a list of clauses, each beside the code that arranges
or reads it.
"""

# pylint: disable=duplicate-code  # Each module's binding tables keep the Field register's shape.

import contextlib
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from tests.contracts.operations.contract import Call, Clause
from tests.support.publication import PublicationWorld

type Arguments = Mapping[str, object]
type Arranger = Callable[[PublicationWorld], Arguments]
type Reading = Callable[[PublicationWorld, Arguments], bool]


@dataclass(frozen=True)
class Binding:
    """The tables of one operation's binding.

    Attributes:
        plain: The arrangement of a plain successful call.
        meets: The reading of each precondition, by clause code.
        holds: The reading of each postcondition, by clause code.
        arranged: The arrangement of each clause that needs its own state, by clause code.
        accepting: Whether the cloud store accepts each act at once, so its record arrives and
            counts before the call returns (D-370).
    """

    plain: Arranger
    meets: Mapping[str, Reading]
    holds: Mapping[str, Reading]
    arranged: Mapping[str, Arranger] = field(default_factory=dict)
    accepting: bool = False


@dataclass(frozen=True)
class TableWorld:
    """A contract world that looks each clause up in its binding's tables."""

    world: PublicationWorld
    binding: Binding

    def arrange(self, clause: Clause) -> Call:
        """Build the clause's state and give the call to make."""
        arranger = self.binding.arranged.get(clause.identifier, self.binding.plain)
        return Call(self.world.service, arranger(self.world))

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition before the call."""
        return self.binding.meets[precondition.identifier](self.world, call.arguments)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition after the call; the commands return None."""
        return result is None and self.binding.holds[clause.identifier](self.world, call.arguments)

    def snapshot(self) -> bytes:
        """Give the digest of Synchronisation's file and of the records that Publication made."""
        return self.world.snapshot()


def opener(binding: Binding) -> Callable[[Path], contextlib.AbstractContextManager[TableWorld]]:
    """Give the open_world of a binding.

    Args:
        binding: The binding's tables.

    Returns:
        A function that opens a fresh world in a folder and closes it.
    """

    @contextlib.contextmanager
    def open_world(folder: Path) -> Iterator[TableWorld]:
        with PublicationWorld.open(folder, accepting=binding.accepting) as world:
            yield TableWorld(world, binding)

    return open_world
