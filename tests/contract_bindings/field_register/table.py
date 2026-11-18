"""A contract world built from tables: one arrangement, precondition and reading per clause.

Each binding of a Field register command fills four tables over the shared RegisterWorld, so the
binding reads as a list of clauses, each beside the code that arranges or reads it.
"""

import contextlib
import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.field_register import RegisterWorld

type Arguments = Mapping[str, object]
type Arranger = Callable[[RegisterWorld], Arguments]
type Reading = Callable[[RegisterWorld, Arguments], bool]


@dataclass(frozen=True)
class Binding:
    """The tables of one operation's binding.

    Attributes:
        plain: The arrangement of a plain successful call.
        arranged: The arrangement of each clause that needs its own state, by clause code.
        meets: The reading of each precondition, by clause code.
        holds: The reading of each postcondition, by clause code.
    """

    plain: Arranger
    meets: Mapping[str, Reading]
    holds: Mapping[str, Reading]
    arranged: Mapping[str, Arranger] = field(default_factory=dict)


@dataclass(frozen=True)
class TableWorld:
    """A contract world that looks each clause up in its binding's tables."""

    world: RegisterWorld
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
        """Give the digest of the module's file and of the records made."""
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
        with RegisterWorld.open(folder) as world:
            yield TableWorld(world, binding)

    return open_world


def coordinator_holds_role(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P1 of every command: the caller exists and holds the coordinator role.

    Args:
        world: The world of the test.
        arguments: The call's arguments, whose «coordinator» is a PersonId.

    Returns:
        Whether the person holds the role.
    """
    person = arguments["coordinator"]
    return isinstance(person, uuid.UUID) and world.is_coordinator(PersonId(person))
