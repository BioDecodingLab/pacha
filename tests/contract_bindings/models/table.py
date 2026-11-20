"""A contract world built from tables: one arrangement, precondition and reading per clause.

Each binding of a command of Models and datasets fills four tables over the shared ModelsWorld,
so the binding reads as a list of clauses, each beside the code that arranges or reads it.
"""

# pylint: disable=duplicate-code  # Each module's binding tables keep the Field register's shape.

import contextlib
import uuid
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from pacha.shared_kernel.identifiers import ModelId
from tests.contracts.operations.contract import Call, Clause
from tests.support.models import ModelsWorld

type Arguments = Mapping[str, object]
type Arranger = Callable[[ModelsWorld], Arguments]
type Reading = Callable[[ModelsWorld, Arguments], bool]


@dataclass(frozen=True)
class Binding:
    """The tables of one operation's binding.

    Attributes:
        plain: The arrangement of a plain successful call.
        meets: The reading of each precondition, by clause code.
        holds: The reading of each postcondition, by clause code.
        arranged: The arrangement of each clause that needs its own state, by clause code.
        accepting: Whether the cloud store accepts each act at once, so its record arrives and
            counts before the call returns (D-853).
    """

    plain: Arranger
    meets: Mapping[str, Reading]
    holds: Mapping[str, Reading]
    arranged: Mapping[str, Arranger] = field(default_factory=dict)
    accepting: bool = False


@dataclass(frozen=True)
class TableWorld:
    """A contract world that looks each clause up in its binding's tables."""

    world: ModelsWorld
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
        """Give the digest of the module's file, of the records made and of the cloud store."""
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
        with ModelsWorld.open(folder, accepting=binding.accepting) as world:
            yield TableWorld(world, binding)

    return open_world


def model_exists(world: ModelsWorld, arguments: Arguments) -> bool:
    """Read the P2 of a command on one model: the model exists and is not removed.

    Args:
        world: The world of the test.
        arguments: The call's arguments, whose «model» is a ModelId.

    Returns:
        Whether the model has a row and no removal of it counts.
    """
    model = arguments["model"]
    found = world.rows(
        "SELECT 1 FROM model WHERE id = ?"
        " AND id NOT IN (SELECT model FROM model_removal WHERE counted)",
        str(model),
    )
    return bool(found)


def as_model(arguments: Arguments) -> ModelId:
    """Give the «model» argument of a call.

    Args:
        arguments: The call's arguments.

    Returns:
        The model.
    """
    model = arguments["model"]
    assert isinstance(model, uuid.UUID)  # The bindings pass a ModelId.
    return ModelId(model)
