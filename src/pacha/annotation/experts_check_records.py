"""The records whose arrival may start an experts' check, beside the judged ones (UC-47 V6, D-1056).

The judge of the consensus rule looks for a check that is due after each record that may make a
field Final (pacha.annotation.consensus.field_states). Two kinds of record remain:

- A record of Synchronisation and membership by which an expert joins or leaves: a grant of the
  role, its removal, a person's record that sets the person inactive or active again, or the
  record that deletes the person (D-726, UC-36). Annotation derives no other row from these types.
- A record of Annotation or Media that changes what the check counts: the organisation's settings, a
  batch, a membership, a withdrawal of a sequence, or a version of a field, which may change its
  readers. Each keeps the handler of its own rows, and ``CheckFollower`` looks for a check that
  is due once that handler has run (C11 of D-1066).

A record that waits starts nothing, since the draw hashes its arrival stamp (D-1085).
"""

import sqlite3
import uuid
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Final

from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.domain import OrganisationSettings
from pacha.annotation.experts_check import ExpertsChecks
from pacha.annotation.field_records import OBSERVATION_FIELD
from pacha.annotation.media_records import SEQUENCE
from pacha.shared_kernel.bus import RecordHandler, reaction_name
from pacha.shared_kernel.enumerations import FieldReaders
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId, SequenceId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

ROLE_GRANT: Final = "RoleGrant"
"""The type that Synchronisation and membership writes to grant a role or remove its grant."""

PERSON: Final = "Person"
"""The type that Synchronisation and membership writes when a person's data or status change."""

PERSON_REMOVAL: Final = "PersonRemoval"
"""The type that Synchronisation and membership writes when a coordinator deletes a person."""

type FollowUp = Callable[[ExpertsChecks, sqlite3.Connection, Record, ArrivalKey], None]
"""Looks for a check that is due after a record's own handler ran at the record's arrival."""


class ExpertsChangeHandler:
    """Starts the experts' check that an expert's joining or leaving brings (UC-47 V6, D-726).

    Synchronisation and membership owns the people, so the handler asks its view who was an
    active expert just before the record arrived and who was at its arrival. An expert joined or
    left when the two differ, so a specialist's grant, a refused record or a change of a name
    starts nothing.
    """

    def __init__(self, own: OwnFile, experts: ExpertsInForce | None = None) -> None:
        """Keep the module's file and the reader of the experts.

        Args:
            own: The module's own file, which the subscriber's transaction has open.
            experts: Reads the active experts at an arrival; None where none is wired, and then
                no record starts a check.
        """
        self._connection = own.connection
        self._experts = experts

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Start a check, or keep one waiting, when the record changed the active experts.

        Args:
            record: The grant's record, the record that removes it, the person's record, or the
                record of the person's deletion.
            arrival: The record's arrival key, or None while it waits.
        """
        if arrival is None or self._experts is None:
            return
        person = PersonId(uuid.UUID(str(record.body["person"])))
        organisation = self._experts.organisation_of(person)
        if organisation is None:
            return
        before = self._experts.active_experts_at(organisation, _just_before(arrival))
        now = self._experts.active_experts_at(organisation, arrival)
        if before.experts != now.experts:
            checks = ExpertsChecks(self._connection, self._experts)
            checks.start_on_change_of_experts(organisation, arrival)


def _just_before(arrival: ArrivalKey) -> ArrivalKey:
    # The greatest key below the record's own counts every earlier record and leaves this one
    # out. The stamp stays, so no grant starts or ends between the two readings.
    return ArrivalKey(arrival.stamp, RecordId(uuid.UUID(int=arrival.record.int - 1)))


class CheckFollower:
    """Hands a record to its handler, then looks for an experts' check that its arrival makes due.

    The follower names its parts in the subscriber's declaration, so a file kept by a release
    without the follow-up replays every record once.
    """

    def __init__(
        self,
        inner: RecordHandler,
        own: OwnFile,
        follow_up: FollowUp,
        experts: ExpertsInForce | None = None,
    ) -> None:
        """Keep the handler of the record's own rows and what follows it.

        Args:
            inner: The handler that derives the record's own rows.
            own: The module's own file.
            follow_up: Looks for a check that the record's arrival makes due.
            experts: Reads the active experts at an arrival, or None where none is wired.
        """
        self._inner = inner
        self._connection = own.connection
        self._follow_up = follow_up
        self._experts = experts

    @classmethod
    def over(
        cls,
        factory: Callable[[OwnFile], RecordHandler],
        follow_up: FollowUp,
        own: OwnFile,
        *,
        experts: ExpertsInForce | None = None,
    ) -> "CheckFollower":
        """Make the handler over the module's file, then compose it with its follow-up.

        Args:
            factory: The maker of the handler that derives the record's own rows.
            follow_up: Looks for a check that the record's arrival makes due.
            own: The module's own file.
            experts: Reads the active experts at an arrival, or None where none is wired.

        Returns:
            The composed handler.
        """
        return cls(factory(own), own, follow_up, experts)

    @property
    def reaction(self) -> str:
        """The name of the reaction, which names the handler and its follow-up."""
        return f"{reaction_name(self._inner)} followed by {self._follow_up.__name__}"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Derive the record's rows, then start the check that its arrival makes due.

        Args:
            record: The record.
            arrival: The record's arrival key, or None while it waits.
        """
        self._inner.handle(record, arrival)
        if arrival is not None and record.verdict is not Verdict.NOT_COUNTED:
            checks = ExpertsChecks(self._connection, self._experts)
            self._follow_up(checks, self._connection, record, arrival)


def after_a_setting(
    checks: ExpertsChecks, _connection: sqlite3.Connection, record: Record, arrival: ArrivalKey
) -> None:
    """Start the check that a new setting makes due, such as one that asks a lower number.

    Args:
        checks: The experts' checks.
        record: The settings' record.
        arrival: The record's arrival key.
    """
    organisation = OrganisationId(uuid.UUID(str(record.body["organisation"])))
    checks.start_on_setting(organisation, arrival)


def after_a_membership(
    checks: ExpertsChecks, _connection: sqlite3.Connection, record: Record, arrival: ArrivalKey
) -> None:
    """Count a Final sequence in the survey of the batch that a membership gives it.

    Args:
        checks: The experts' checks.
        record: The membership's record.
        arrival: The record's arrival key.
    """
    checks.follow([SequenceId(uuid.UUID(str(record.body["sequence"])))], arrival)


def after_a_batch(
    checks: ExpertsChecks, connection: sqlite3.Connection, record: Record, arrival: ArrivalKey
) -> None:
    """Count a batch's Final sequences in its survey, when its memberships arrived before it.

    Args:
        checks: The experts' checks.
        connection: The connection to Annotation's own file.
        record: The batch's record.
        arrival: The record's arrival key.
    """
    held = connection.execute(
        "SELECT sequence FROM batch_membership WHERE batch = ? ORDER BY sequence",
        (str(record.identifier),),
    ).fetchall()
    checks.follow([SequenceId(uuid.UUID(str(sequence))) for (sequence,) in held], arrival)


def after_a_withdrawal(
    checks: ExpertsChecks, connection: sqlite3.Connection, record: Record, arrival: ArrivalKey
) -> None:
    """Take a withdrawn sequence out of the Final ones (D-537).

    Args:
        checks: The experts' checks.
        connection: The connection to Annotation's own file.
        record: Media's record of the sequence.
        arrival: The record's arrival key.
    """
    # The row tells whether the record withdrew its sequence, so a body that Media wrote wrong
    # holds back no record behind it (D-370).
    withdrawn = connection.execute(
        "SELECT sequence FROM sequence_withdrawal WHERE record = ?", (str(record.identifier),)
    ).fetchall()
    checks.follow([SequenceId(uuid.UUID(str(sequence))) for (sequence,) in withdrawn], arrival)


def after_a_field_version(
    checks: ExpertsChecks, connection: sqlite3.Connection, record: Record, arrival: ArrivalKey
) -> None:
    """Read a field's sequences again once its readers changed, since the check then differs.

    A restricted field leaves the check, and one whose restriction a coordinator lifted returns to
    it (D-360, D-955). A field whose versions all name every member leaves each sequence as it was.
    The record of a field's deletion is left out as well: only a field that nobody answered may be
    deleted (UC-43 E3), and today only an answer gives a sequence the row of such a field. A
    change that writes the row earlier must also follow the deletion, which may leave a sequence
    whose other fields are all Final.

    Args:
        checks: The experts' checks.
        connection: The connection to Annotation's own file.
        record: The version's record.
        arrival: The record's arrival key.
    """
    field = str(record.body["field"])
    restricted = connection.execute(
        "SELECT 1 FROM field_version WHERE entity = ? AND json_extract(body, '$.readers') <> ?",
        (field, FieldReaders.EVERY_MEMBER.value),
    ).fetchone()
    if restricted is None:
        return
    held = connection.execute(
        "SELECT DISTINCT sequence FROM field_of_a_sequence WHERE field = ? ORDER BY sequence",
        (field,),
    ).fetchall()
    checks.follow([SequenceId(uuid.UUID(str(sequence))) for (sequence,) in held], arrival)


# The follow-up of each record type whose own handler changes what a check counts or asks. The
# subscriber composes each with the type's handler, so a new type takes one line here (C13 of
# D-1066).
FOLLOW_UPS: Final[Mapping[str, FollowUp]] = MappingProxyType(
    {
        OrganisationSettings.record_type: after_a_setting,
        "BatchMembership": after_a_membership,
        "AnnotationBatch": after_a_batch,
        SEQUENCE: after_a_withdrawal,
        OBSERVATION_FIELD: after_a_field_version,
    }
)
