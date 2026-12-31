"""Notes the fields that a record took out of Final, with the authors to tell (D-943).

A late answer, a discard, a doubt, a version of the rule or the undoing of a merge may take a
field out of Final. The authors of the answers on it then check them again, so the Desktop shell
tells them. The shell asks when it handles the record, and on a computer that catches up Annotation
has by then handled every later record too, whose answers may have made the field Final again. The
judge of the fields therefore notes what the record itself did, and the note never changes: every
computer reads the same authors for the record (C52 of D-1079, D-1091). An author who may no
longer see a restricted field is no one to tell (UC-18 V5.3, D-955).
"""

import json
import sqlite3
import uuid
from collections.abc import Collection
from typing import Final

from pacha.annotation.consensus.experts import ExpertsInForce, people_admitted
from pacha.annotation.consensus.restricted import readers_in_force
from pacha.annotation.sequence_fields import fields_counted_on
from pacha.shared_kernel.enumerations import FieldReaders, FieldState
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    OrganisationId,
    PersonId,
)
from pacha.shared_kernel.values import ArrivalKey

_FINAL_NOW: Final = (
    "SELECT id FROM field_of_a_sequence WHERE state = ? AND id IN (SELECT value FROM json_each(?))"
)
_REOPENED: Final = (
    "SELECT f.id, o.id, o.organisation FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field"
    " WHERE f.state <> ? AND f.id IN (SELECT value FROM json_each(?))"
)
# An answer that a discard took out no longer counts, so its author has nothing to check again. An
# answer counts from its arrival, so one that waits on its author's computer adds nobody there.
_AUTHORS: Final = (
    "SELECT DISTINCT r.classified_by FROM observation o JOIN answer r ON r.id = o.id"
    " WHERE o.field_of_a_sequence = ? AND r.counted = 1"
)


class Reopenings:
    """Compares the state of the fields that a record touches before and after their judgement."""

    def __init__(self, connection: sqlite3.Connection, experts: ExpertsInForce | None) -> None:
        """Keep the connection inside the subscriber's transaction, and the reader of the roles.

        Args:
            connection: The connection to Annotation's own file.
            experts: Reads who held a role at an arrival, or None where no reader is wired.
        """
        self._connection = connection
        self._experts = experts

    def final_among(self, fields: Collection[FieldOfASequenceId]) -> frozenset[FieldOfASequenceId]:
        """Name the fields that are Final now, which the judge reads before it judges them.

        The answers of a track that joined another count on the field of the track that stays, so
        the state of that field is the one that their authors knew (UC-37).

        Args:
            fields: The fields about to be judged. With the field of a joined track comes the one
                on which its answers count (``MatchedTracks.fields_of``).

        Returns:
            Each field whose answers count on a Final field.
        """
        counted_on = fields_counted_on(self._connection, fields)
        named = json.dumps([str(field) for field in fields])
        found = self._connection.execute(_FINAL_NOW, (FieldState.FINAL.value, named))
        final = {FieldOfASequenceId(uuid.UUID(str(field))) for (field,) in found}
        return frozenset(each for each in fields if counted_on.get(each, each) in final)

    def note(self, were_final: frozenset[FieldOfASequenceId], arrival: ArrivalKey) -> None:
        """Note each field that was Final before a record and is not after it.

        When the record joined two tracks or parted them, the answers may count on another field
        than before. The note then names the field on which they count now, and the authors on it.

        A second handing of the record finds the notes already there (C52 of D-1079).

        Args:
            were_final: The fields that ``final_among`` named before the judgement.
            arrival: The arrival of the record judged.
        """
        if not were_final:
            return
        counted_on = fields_counted_on(self._connection, were_final)
        named = json.dumps(sorted({str(counted_on.get(each, each)) for each in were_final}))
        for field, asked, organisation in self._connection.execute(
            _REOPENED, (FieldState.FINAL.value, named)
        ).fetchall():
            authors = {
                PersonId(uuid.UUID(str(author)))
                for (author,) in self._connection.execute(_AUTHORS, (field,))
            }
            told = authors & self._who_may_see(
                ObservationFieldId(uuid.UUID(str(asked))),
                OrganisationId(uuid.UUID(str(organisation))),
                authors,
                arrival,
            )
            self._connection.execute(
                "INSERT OR IGNORE INTO reopened_field (record, field_of_a_sequence, authors)"
                " VALUES (?, ?, ?)",
                (str(arrival.record), field, json.dumps(sorted(str(each) for each in told))),
            )

    def _who_may_see(
        self,
        field: ObservationFieldId,
        organisation: OrganisationId,
        authors: set[PersonId],
        arrival: ArrivalKey,
    ) -> frozenset[PersonId]:
        readers = readers_in_force(self._connection, field)
        if readers is FieldReaders.EVERY_MEMBER:
            return frozenset(authors)
        # Where nothing tells who holds a role, PACHA tells nobody of a restricted field.
        if self._experts is None:
            return frozenset()
        return people_admitted(self._experts, organisation, readers, arrival) or frozenset()
