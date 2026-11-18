"""The world of one query of Synchronisation and membership, as a contract test reads it.

A query changes nothing, so its contract binding needs only the arguments of a plain call, a
reading of each precondition and a reading of the result. This class holds those three over a
``FoundingWorld``, which composes a computer over real SQLite files and the fakes, so each
binding states only what is particular to its operation (D-1047, D-1119).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from tests.contracts.operations.contract import Call, Clause
from tests.support.founding import DETAILS, PLACE, FoundingWorld, access

type Arguments = Callable[[FoundingWorld], Mapping[str, object]]
type Precondition = Callable[[FoundingWorld, Mapping[str, object]], bool]
type Result = Callable[[FoundingWorld, Mapping[str, object], object], bool]
type Preparation = Callable[[FoundingWorld], None]


@dataclass
class QueryWorld:
    """One computer in one contract test of a query.

    Attributes:
        world: The computer, with its files and fakes.
        arguments: Gives the arguments of a plain call.
        preconditions: Reads each precondition by its code in the state before the call.
        result: Reads the result clause in the state after the call.
        founded: True to found an organisation before the call, as the queries that read it need.
        preparations: What to arrange for a clause, by its code, beyond the plain call.
    """

    world: FoundingWorld
    arguments: Arguments
    preconditions: Mapping[str, Precondition] = field(default_factory=dict)
    result: Result | None = None
    founded: bool = False
    preparations: Mapping[str, Preparation] = field(default_factory=dict)

    def arrange(self, clause: Clause) -> Call:
        """Found the organisation when the query reads one, prepare the clause, and give the call.

        Args:
            clause: The clause to arrange.

        Returns:
            The call on the world's service.
        """
        if self.founded:
            self.world.service.found_organisation(access(), PLACE, DETAILS)
        preparation = self.preparations.get(clause.identifier)
        if preparation is not None:
            preparation(self.world)
        return Call(self.world.service, self.arguments(self.world))

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            Whether the precondition holds.
        """
        return self.preconditions[precondition.identifier](self.world, call.arguments)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result clause after the call.

        Args:
            clause: The clause to read; a query has only its result.
            call: The call that was made.
            result: What the call returned.

        Returns:
            Whether the result holds.
        """
        assert clause.identifier == "R", f"a query has no postcondition {clause.identifier}"
        assert self.result is not None, "the binding gives no reading of its result"
        return self.result(self.world, call.arguments, result)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self.world.snapshot()
