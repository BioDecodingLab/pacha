"""A contract world for the queries of Models and datasets: one arrangement, one result reading.

A binding of a query fills three parts over the shared ModelsWorld: the arrangement of a plain
call, the reading of each precondition and the result that the contract's definition gives for
that arrangement. The test compares the service's answer with that result field by field.
"""

# pylint: disable=duplicate-code  # Each module's binding tables keep the Field register's shape.

import contextlib
import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from pacha.shared_kernel.identifiers import ObservationFieldId
from tests.contracts.operations.contract import Call, Clause
from tests.support.models import ModelsWorld

type Arguments = Mapping[str, object]
type Reading = Callable[[ModelsWorld, Arguments], bool]


@dataclass(frozen=True)
class Arrangement:
    """A state that a binding built, with the call to make in it.

    Attributes:
        arguments: The operation's arguments by name.
        expected: The result that the contract's definition gives in this state, written out from
            the rows and fakes that the binding arranged.
    """

    arguments: Arguments
    expected: object


type Arranger = Callable[[ModelsWorld], Arrangement]


def is_practitioner(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read the P1 that every query of UC-28 shares: the person holds the ML practitioner role."""
    return world.holds_role(arguments["ml_practitioner"], "MLPractitioner")


def person_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read the P1 of the queries that any known person may ask: the person exists."""
    return arguments["member"] in world.people


def job_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read the P2 of the queries on a job: the organisation holds a field with this identifier."""
    job = arguments["job"]
    assert isinstance(job, uuid.UUID)  # The bindings pass an ObservationFieldId.
    return world.fields.has_job(ObservationFieldId(job))


@dataclass(frozen=True)
class QueryBinding:
    """The parts of one query's binding.

    Attributes:
        plain: The arrangement of a plain successful call, with the result it must give.
        meets: The reading of each precondition, by clause code; P1 is read by default.
        refuses: The arrangement that makes each exception's condition hold, by clause code.
    """

    plain: Arranger
    meets: Mapping[str, Reading] = field(default_factory=dict)
    refuses: Mapping[str, Arranger] = field(default_factory=dict)

    def reading_of(self, code: str) -> Reading:
        """Give the reading of a precondition, or the shared reading of P1."""
        if code in self.meets:
            return self.meets[code]
        assert code == "P1", f"the binding reads no precondition {code}"
        return is_practitioner


@dataclass(frozen=True)
class QueryWorld:
    """A contract world that arranges one scene and compares the result with its definition."""

    world: ModelsWorld
    binding: QueryBinding
    arranged: list[Arrangement] = field(default_factory=list)

    def arrange(self, clause: Clause) -> Call:
        """Build the state that a clause asks for: the plain one, or an exception's."""
        build = self.binding.refuses.get(clause.identifier, self.binding.plain)
        arrangement = build(self.world)
        self.arranged.append(arrangement)
        return Call(self.world.service, arrangement.arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition before the call."""
        return self.binding.reading_of(precondition.identifier)(self.world, call.arguments)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Compare the result with the one that the contract's definition gives."""
        del call  # The arrangement fixed the expected result before the call.
        assert clause.identifier == "R", f"a query has no postcondition {clause.identifier}"
        (arrangement,) = self.arranged
        return result == arrangement.expected

    def snapshot(self) -> bytes:
        """Give the digest of the module's file, of the records made and of the cloud store."""
        return self.world.snapshot()


def opener(
    binding: QueryBinding, *, accepting: bool = False
) -> Callable[[Path], contextlib.AbstractContextManager[QueryWorld]]:
    """Give the open_world of a query's binding.

    Args:
        binding: The query's binding.
        accepting: Whether the cloud store accepts each act at once, so a removal counts before
            the arrangement returns (D-853).

    Returns:
        A function that opens a fresh world in a folder and closes it.
    """

    @contextlib.contextmanager
    def open_world(folder: Path) -> Iterator[QueryWorld]:
        with ModelsWorld.open(folder, accepting=accepting) as world:
            yield QueryWorld(world, binding)

    return open_world
