"""The organisation's confidentiality commitment, which each member accepts at sign-up (D-959).

A coordinator writes the text as the first step of the founding checklist and accepts it by
writing it (UC-46 main.4, D-992). The act writes a ConfidentialityCommitment record to the shared
folder, which a person who signs up reads before she has a role. Her computer holds no row yet, so
``founder_files.py`` reads the text from the shared folder. The module's file keeps one row per
such record, and the handler keeps each row in one of the following states:

- A record that waits in the outbox keeps a row without a place in the arrival order, so the
  founding checklist marks its step as soon as the coordinator saves the text (D-813).
- A record that arrives and counts takes its arrival stamp. The latest such record gives the text
  that ``get_sign_up_prefill`` returns, on every computer that holds the organisation and after
  every replay (D-694).
- A record that the arrival check refuses keeps its row, marked refused, so its text never
  reaches a member and its row marks no step (D-370).
"""

import datetime as dt
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import AnyHandlerFactory
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import OrganisationId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import COMMITMENT_TEXT
from pacha.synchronisation import records
from pacha.synchronisation.records import RecordMaker

# A record handed as waiting after its arrival keeps the row of its arrival, counted or refused,
# because a handler leaves the same rows whatever the order in which the bus hands a record as
# waiting and as arrived (C52 of D-1079).
_KEEP_WAITING: Final = (
    'INSERT INTO "confidentiality_commitment"'
    ' ("record", "organisation", "text", "arrived_at", "refused")'
    ' VALUES (?, ?, ?, NULL, 0) ON CONFLICT ("record") DO NOTHING'
)
_KEEP_ARRIVED: Final = (
    'INSERT INTO "confidentiality_commitment"'
    ' ("record", "organisation", "text", "arrived_at", "refused")'
    ' VALUES (?, ?, ?, ?, ?) ON CONFLICT ("record")'
    ' DO UPDATE SET "arrived_at" = excluded."arrived_at", "refused" = excluded."refused"'
)
_WRITTEN: Final = (
    'SELECT 1 FROM "confidentiality_commitment" WHERE "organisation" = ? AND "refused" = 0 LIMIT 1'
)


@dataclass(frozen=True, slots=True)
class ConfidentialityCommitment:
    """The text of the commitment that each member of an organisation accepts at sign-up.

    The text holds at least one character that is not white space, since a member must accept
    something (P2 of write_confidentiality_commitment, UC-46 main.4). The constructor refuses any
    other text, so every commitment that the code holds can become a record.

    Attributes:
        organisation: The organisation whose members accept the text.
        text: The text as the coordinator wrote it, kept character for character.
    """

    organisation: OrganisationId
    text: str

    def __post_init__(self) -> None:
        """Refuse a blank text.

        Raises:
            InvalidInputError: When the text holds nothing but white space; the local API
                answers 422.
        """
        if records.is_blank(self.text):
            field, problem = (
                "text",
                "the commitment's text needs a character that is not white space",
            )
            raise InvalidInputError(field, problem)

    def record_of(self, maker: RecordMaker, author: PersonId) -> Record:
        """Make the ConfidentialityCommitment record, whose envelope names its author (D-580).

        Args:
            maker: Makes the record with this computer's key and the trusted clock.
            author: The coordinator who wrote the text and accepts it by writing it (D-992).

        Returns:
            The record.
        """
        body = records.ConfidentialityCommitmentBody(organisation=self.organisation, text=self.text)
        return maker.make(records.CONFIDENTIALITY_COMMITMENT, body, author=author)


class CommitmentRows:
    """The commitments' rows in the module's file, one per ConfidentialityCommitment record."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Work on the module's file through one connection.

        Args:
            connection: The connection to the module's file, inside the caller's transaction.
        """
        self._connection = connection

    def keep_waiting(
        self, record: RecordId, commitment: records.ConfidentialityCommitmentBody
    ) -> None:
        """Keep the row of a record that waits, unless the record already has one.

        Args:
            record: The record's identifier.
            commitment: The record's body.
        """
        values = (str(record), str(commitment.organisation), commitment.text)
        self._connection.execute(_KEEP_WAITING, values)

    def keep_counted(
        self,
        record: RecordId,
        commitment: records.ConfidentialityCommitmentBody,
        stamp: dt.datetime,
    ) -> None:
        """Keep the row of a record that arrived and counts, with its arrival stamp.

        Args:
            record: The record's identifier.
            commitment: The record's body.
            stamp: The later notary stamp of the record's file (D-371).
        """
        self._keep_arrived(record, commitment, stamp, refused=False)

    def keep_refused(
        self,
        record: RecordId,
        commitment: records.ConfidentialityCommitmentBody,
        stamp: dt.datetime,
    ) -> None:
        """Keep the row of a record that the arrival check refused, marked so that it gives nothing.

        Args:
            record: The record's identifier.
            commitment: The record's body.
            stamp: The later notary stamp of the record's file (D-371).
        """
        self._keep_arrived(record, commitment, stamp, refused=True)

    def _keep_arrived(
        self,
        record: RecordId,
        commitment: records.ConfidentialityCommitmentBody,
        stamp: dt.datetime,
        *,
        refused: bool,
    ) -> None:
        values = (
            str(record),
            str(commitment.organisation),
            commitment.text,
            to_column(stamp),
            int(refused),
        )
        self._connection.execute(_KEEP_ARRIVED, values)

    def text_of(self, organisation: OrganisationId) -> str:
        """Give the text that a person accepts at sign-up, as ``OrganisationView`` reads it.

        Args:
            organisation: The organisation whose commitment it is.

        Returns:
            The text of the latest record that arrived and counts; empty while none did.
        """
        row = self._connection.execute(COMMITMENT_TEXT, (str(organisation),)).fetchone()
        return "" if row is None else str(row[0])

    def any_written(self, organisation: OrganisationId) -> bool:
        """Say whether a coordinator wrote a commitment of the organisation that is not refused.

        A record that still waits counts too, because the coordinator sees the checklist on her
        own computer as soon as she saves the text (UC-46 main.4, D-813). The statement reads the
        rows of the organisation alone, as ``COMMITMENT_TEXT`` does, so the step and the text of
        sign-up stay in step.

        Args:
            organisation: The organisation whose founding checklist it is.

        Returns:
            True when the file keeps a row of the organisation's commitment that waits or counts.
        """
        return self._connection.execute(_WRITTEN, (str(organisation),)).fetchone() is not None


class CommitmentHandler:
    """Keeps the row of each ConfidentialityCommitment record, as the module's docstring says."""

    def __init__(self, own: OwnFile) -> None:
        """Make the handler over the module's file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the row of a record as waiting, counted or refused; a repeat leaves the same row.

        A body that does not read gives no row, since a handler that raised would hold every
        later record of the subscriber back for good.

        Args:
            record: The ConfidentialityCommitment record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        try:
            body = records.read_body(records.ConfidentialityCommitmentBody, record)
        except ValueError:  # Pydantic's ValidationError is a ValueError.
            return
        rows = CommitmentRows(self._own.connection)
        if arrival is None:
            rows.keep_waiting(record.identifier, body)
        elif record.verdict is Verdict.NOT_COUNTED:
            rows.keep_refused(record.identifier, body, arrival.stamp)
        else:
            rows.keep_counted(record.identifier, body, arrival.stamp)


HANDLERS: Final[Mapping[str, AnyHandlerFactory[OwnFile]]] = MappingProxyType(
    {records.CONFIDENTIALITY_COMMITMENT: CommitmentHandler}
)
"""The handler of the ConfidentialityCommitment record."""
