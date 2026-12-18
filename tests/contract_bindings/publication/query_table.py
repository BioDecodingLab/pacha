"""A contract world for the queries of Publication and analysis: one arrangement and one reading.

A query has preconditions and a result, and no postcondition, so its binding fills a table of
precondition readings and one reading of the result over the shared PublicationWorld. The
commands of the module use ``table.py``.
"""

# pylint: disable=duplicate-code  # Each module's binding tables keep the Field register's shape.

import contextlib
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from pacha.publication.destination import FolderDestination
from pacha.publication.ports import ExportDestinationPort
from pacha.publication.staging import Staging
from pacha.shared_kernel.enumerations import Role
from tests.contracts.operations.contract import Call, Clause
from tests.support.publication import PublicationWorld

type Arguments = Mapping[str, object]
type Arranger = Callable[[PublicationWorld], Arguments]
type Reading = Callable[[PublicationWorld, Arguments], bool]
type ResultReading = Callable[[PublicationWorld, Arguments, object], bool]


def coordinator_exists(world: PublicationWorld, args: Arguments) -> bool:
    """Read precondition P1 of a query: the person who asks exists."""
    return world.exists(args["coordinator"])


def coordinator_holds_role(world: PublicationWorld, args: Arguments) -> bool:
    """Read precondition P2 of a query: the person who asks holds the role of coordinator."""
    return world.holds_role(args["coordinator"], Role.COORDINATOR)


@dataclass(frozen=True)
class QueryBinding:
    """The tables of one query's binding.

    Attributes:
        plain: The arrangement of a plain successful call.
        meets: The reading of each precondition, by clause code.
        result: The reading of the result against the state that the arrangement made.
        accepting: Whether the cloud store accepts each act at once (D-370).
        destination: Makes the destination from the staging folder; the real folder by default.
    """

    plain: Arranger
    meets: Mapping[str, Reading]
    result: ResultReading
    accepting: bool = False
    destination: Callable[[Staging], ExportDestinationPort] = field(default=FolderDestination)


@dataclass(frozen=True)
class QueryWorld:
    """A contract world that looks each clause up in its binding's tables."""

    world: PublicationWorld
    binding: QueryBinding

    def arrange(self, clause: Clause) -> Call:
        """Build the state that every clause of a query shares, and give the call to make."""
        del clause
        return Call(self.world.service, self.binding.plain(self.world))

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition before the call."""
        return self.binding.meets[precondition.identifier](self.world, call.arguments)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result after the call."""
        del clause
        return self.binding.result(self.world, call.arguments, result)

    def snapshot(self) -> bytes:
        """Give the digest of Synchronisation's file and of the records that Publication made."""
        return self.world.snapshot()


def query_opener(
    binding: QueryBinding,
) -> Callable[[Path], contextlib.AbstractContextManager[QueryWorld]]:
    """Give the open_world of a query's binding.

    Args:
        binding: The binding's tables.

    Returns:
        A function that opens a fresh world in a folder and closes it.
    """

    @contextlib.contextmanager
    def open_world(folder: Path) -> Iterator[QueryWorld]:
        with PublicationWorld.open(
            folder, accepting=binding.accepting, destination=binding.destination
        ) as world:
            yield QueryWorld(world, binding)

    return open_world
