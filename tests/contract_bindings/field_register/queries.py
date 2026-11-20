"""A contract world for the Field register's queries: arguments, preconditions and a result.

A query changes nothing, so its binding needs only the arguments of a plain call, a reading of
each precondition and a reading of the result over the shared RegisterWorld (D-1047, D-1119).
The scene of the survey queries is the one of surveys.py: «Monitoring 2026» groups the open
deployment of CAM 207 at ST22, placed on 15 May 2026, and «Wet season 2026» that of CAM 208.
"""

import contextlib
import datetime as dt
import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from pacha.field_register.rules import nights_between
from pacha.field_register.tables import SurveyRow
from pacha.shared_kernel.identifiers import PersonId
from tests.contract_bindings.field_register.table import Arguments, Arranger, Reading
from tests.contracts.operations.contract import Call, Clause
from tests.support.field_register import RegisterWorld

type ResultReading = Callable[[RegisterWorld, Arguments, object], bool]

OPEN_NIGHTS: Final = len(nights_between(dt.date(2026, 5, 15), dt.date(2026, 10, 19)))
"""The nights of a deployment placed on 15 May 2026 and open on 19 October, the clock's day."""


@dataclass(frozen=True)
class QueryBinding:
    """The tables of one query's binding.

    Attributes:
        plain: The arrangement of a plain call, which every clause of a query shares.
        meets: The reading of each precondition, by clause code.
        result: The reading of the result after the call.
    """

    plain: Arranger
    meets: Mapping[str, Reading]
    result: ResultReading


@dataclass(frozen=True)
class QueryTableWorld:
    """A contract world that reads a query's clauses from its binding."""

    world: RegisterWorld
    binding: QueryBinding

    def arrange(self, clause: Clause) -> Call:
        """Build the plain state and give the call; a query's clauses share it."""
        del clause  # Every clause of a query reads the same plain call.
        return Call(self.world.service, self.binding.plain(self.world))

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition before the call."""
        return self.binding.meets[precondition.identifier](self.world, call.arguments)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result after the call; a query has no postcondition."""
        assert clause.identifier == "R", f"a query has no postcondition {clause.identifier}"
        return self.binding.result(self.world, call.arguments, result)

    def snapshot(self) -> bytes:
        """Give the digest of the module's file and of the records made."""
        return self.world.snapshot()


def query_opener(
    binding: QueryBinding,
) -> Callable[[Path], contextlib.AbstractContextManager[QueryTableWorld]]:
    """Give the open_world of a query's binding.

    Args:
        binding: The binding's tables.

    Returns:
        A function that opens a fresh world in a folder and closes it.
    """

    @contextlib.contextmanager
    def open_world(folder: Path) -> Iterator[QueryTableWorld]:
        with RegisterWorld.open(folder) as world:
            yield QueryTableWorld(world, binding)

    return open_world


def member_exists(world: RegisterWorld, arguments: Arguments) -> bool:
    """Read P1 of the queries that every member asks: the person holds a role."""
    person = arguments["member"]
    return isinstance(person, uuid.UUID) and PersonId(person) in world.people


def survey_exists(world: RegisterWorld, survey: object, *, deleted: bool | None = None) -> bool:
    """Tell whether a survey exists, and whether it is deleted when asked."""
    rows = world.rows(SurveyRow, SurveyRow.id == str(survey))
    return len(rows) == 1 and (deleted is None or (rows[0].deleted_at is not None) == deleted)


def returns(expected: object) -> ResultReading:
    """Give the reading of a result that the scene fixes whole.

    Args:
        expected: The result that the call must return.

    Returns:
        A reading that compares the result with it.
    """

    def reading(world: RegisterWorld, arguments: Arguments, result: object) -> bool:
        del world, arguments  # The scene fixes the whole result.
        return result == expected

    return reading
