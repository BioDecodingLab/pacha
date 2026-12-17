"""The contract binding of write_confidentiality_commitment: the founder writes the commitment.

The founder founds the organisation through the service, so her key and her coordinator grant are
the real ones. For Q2, an earlier commitment of hers has already arrived, so the binding reads that
the new text waits while the earlier one stays the text of sign-up. The binding never calls the
operation under test (D-1047).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final
from uuid import UUID

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import OrganisationView, OwnerFile
from pacha.synchronisation.commitments import ConfidentialityCommitment
from pacha.synchronisation.records import CONFIDENTIALITY_COMMITMENT, RecordMaker, is_blank
from pacha.synchronisation.store import MembershipRows
from tests.contracts.operations.contract import Call, Clause, ContractWorld
from tests.support.bus import arrival
from tests.support.founding import DETAILS, PLACE, FoundingWorld, access
from tests.support.people import founded_world, key_of, organisation_of, waiting_of

_TEXT: Final = "I keep private the faces and the names that the photos show."
_EARLIER: Final = "I keep private every person whom a photo shows."


@contextmanager
def open_world(folder: Path) -> Iterator[ContractWorld]:
    """Open the founder's computer, in the folder of one arranged state.

    Args:
        folder: The folder of the state.

    Yields:
        The world, which the contract test arranges, reads and snapshots.
    """
    with founded_world(folder) as (world, founder):
        yield _Commitment(world, founder)


class _Commitment:
    """The world of a founder who writes the commitment, as the contract test reads it."""

    def __init__(self, world: FoundingWorld, founder: PersonId) -> None:
        self._world = world
        self._founder = founder

    def arrange(self, clause: Clause) -> Call:
        """Give the founder's call; for Q2, land an earlier commitment of hers first."""
        if clause.identifier == "Q2":
            world = self._world
            maker = RecordMaker(world.clock, key_of(world, self._founder).computer_key)
            earlier = ConfidentialityCommitment(organisation_of(world), _EARLIER)
            world.arrivals.land(arrival(earlier.record_of(maker, self._founder), 1))
            world.bus.catch_up()
        return Call(self._world.service, {"coordinator": self._founder, "text": _TEXT})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read a precondition in the arranged state, before the call."""
        coordinator = call.arguments["coordinator"]
        text = call.arguments["text"]
        assert isinstance(coordinator, UUID)  # A NewType is no class, so the check reads its base.
        assert isinstance(text, str)
        match precondition.identifier:
            case "P1":
                with self._world.own.transaction() as connection:
                    roles = MembershipRows(connection).roles_in_force(
                        PersonId(coordinator), self._world.clock.now()
                    )
                return Role.COORDINATOR in roles
            case "P2":
                return not is_blank(text)
        message = f"write_confidentiality_commitment has no precondition {precondition.identifier}"
        raise ValueError(message)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read a postcondition from the waiting record, the view, the prefill and the summary."""
        del result  # The operation returns nothing, and the world holds what it did.
        text = call.arguments["text"]
        world = self._world
        organisation = organisation_of(world)
        (written,) = waiting_of(world, CONFIDENTIALITY_COMMITMENT)
        waits = written.author == self._founder and written.body == {
            "organisation": str(organisation),
            "text": text,
        }
        match clause.identifier:
            case "Q1":
                return waits
            case "Q2":
                view = OrganisationView(OwnerFile.of(world.folder, Module.SYNCHRONISATION))
                prefill = world.service.get_sign_up_prefill(None, organisation)
                return (
                    waits
                    and view.commitment_text(organisation) == _EARLIER
                    and prefill.commitment_text == _EARLIER
                )
            case "Q3":
                summary = world.service.get_founding_summary(
                    access(), PLACE, DETAILS.organisation_name
                )
                (first, *_) = summary.checklist
                return first.step == "WriteConfidentialityCommitment" and first.marked
        message = f"write_confidentiality_commitment has no postcondition {clause.identifier}"
        raise ValueError(message)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the cloud store and the secure store."""
        return self._world.snapshot()
