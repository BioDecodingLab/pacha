"""Which answers on an animal's individual its species field lets count (UC-48 E2 and E9, D-286).

The individual depends on the species. While the species field of an animal is Open, no answer on
its individual counts. Once that field is Final, each answer counts again, except one that names an
individual of another species, which PACHA asks again.

The judge writes the effect of the species on each answer as a mark, and every reader asks for the
mark. The species changes only the effect of an answer. The answer's own verdict, such as a discard,
stays as its handler gave it, so the row keeps the two apart: ``stopped_by_species`` holds what the
species does, and ``counted`` holds what every reader needs, whether the answer counts now.
"""

import json
import sqlite3
import uuid
from collections.abc import Collection
from typing import Final

from pacha.annotation.consensus.experts import ExpertsInForce, those_who_may_see
from pacha.annotation.consensus.named_species import NAMES_ANOTHER_SPECIES
from pacha.annotation.consensus.restricted import readers_in_force
from pacha.shared_kernel.enumerations import AnswerState, FieldState, NotCountedReason
from pacha.shared_kernel.given_answers import COUNTS_ONCE_FINAL
from pacha.shared_kernel.identifiers import (
    FieldOfASequenceId,
    ObservationFieldId,
    ObservationId,
    OrganisationId,
    PersonId,
)
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.views import identifier_list

OTHER_SPECIES: Final = NotCountedReason.NAMED_AN_INDIVIDUAL_OF_A_CORRECTED_SPECIES
"""Why an answer does not count when it names an individual of another species (UC-48 E2)."""

# The individual fields among some fields, each with whether the species of its animal is Final.
_INDIVIDUAL_FIELDS: Final = (
    "SELECT f.id, EXISTS (SELECT 1 FROM field_of_a_sequence s"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " JOIN observation_field so ON so.id = s.field AND so.kind = 'species'"
    f" WHERE s.track = f.track AND s.state = '{FieldState.FINAL.value}')"
    " FROM field_of_a_sequence f JOIN observation_field o ON o.id = f.field"
    " WHERE o.kind = 'individual' AND f.id IN (SELECT value FROM json_each(?))"
)
# The answers whose own verdict lets them count, and whether each names an individual of a species
# that the animal left. An answer «not identifiable» names none.
_ANSWERS: Final = (
    "SELECT o.id, a.classified_by, a.state, a.counted,"  # noqa: S608  # nosec B608  # Fixed text, no value.
    " a.stopped_by_species, a.not_counted_reason,"
    f" {NAMES_ANOTHER_SPECIES} FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.field_of_a_sequence = ?"
    f" AND {COUNTS_ONCE_FINAL.format(answer='a')}"
)
# An individual field whose animal is Final on a species identified individually, and that holds an
# answer naming an individual of another species. The mark of the species stops that answer, and the
# wait asks for it all the same.
_ASKS_ANOTHER: Final = (
    "SELECT 1 FROM field_of_a_sequence f"  # noqa: S608  # nosec B608  # Fixed text, no value.
    # The «+» keeps SQLite on the sequence's index: the trackless rows of a library are many.
    " JOIN field_of_a_sequence s ON s.sequence = f.sequence AND +s.track IS f.track"
    " JOIN observation_field so ON so.id = s.field AND so.kind = 'species'"
    " JOIN field_of_a_sequence_final_values v ON v.field_of_a_sequence = s.id"
    " JOIN species sp ON sp.id = v.field_value AND sp.identified_individually = 1"
    " JOIN observation o ON o.field_of_a_sequence = f.id"
    f" JOIN answer a ON a.id = o.id AND {COUNTS_ONCE_FINAL.format(answer='a')}"
    " JOIN individual i ON i.id = o.named_individual AND i.species <> v.field_value"
    " WHERE f.id = ? AND o.id NOT IN (SELECT value FROM json_each(?))"
)
_OBSERVATION_FIELD: Final = (
    "SELECT o.id, o.organisation FROM field_of_a_sequence f"
    " JOIN observation_field o ON o.id = f.field WHERE f.id = ?"
)


class NamedIndividuals:
    """Reads and marks which answers on an individual field the species of its animal stops."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def of_another_species(self, field: FieldOfASequenceId) -> frozenset[ObservationId]:
        """Name the answers on an individual field that name an individual of another species.

        Args:
            field: The individual field, whose animal's species field is Final.

        Returns:
            Each such answer.
        """
        rows = self._connection.execute(_ANSWERS, (str(field),))
        return frozenset(ObservationId(uuid.UUID(str(row[0]))) for row in rows if row[-1])

    def waiting_for_species(
        self, fields: Collection[FieldOfASequenceId]
    ) -> frozenset[FieldOfASequenceId]:
        """Name the individual fields whose animal's species field is not Final.

        Args:
            fields: Some fields of a sequence, of any kind.

        Returns:
            Those of them that wait for their species.
        """
        # Most records take no field out of Final, and then the judge asks about none.
        if not fields:
            return frozenset()
        rows = self._connection.execute(_INDIVIDUAL_FIELDS, (identifier_list(fields),))
        return frozenset(
            FieldOfASequenceId(uuid.UUID(str(field))) for field, final in rows if not final
        )

    def asks_another(
        self,
        field: FieldOfASequenceId,
        state: FieldState,
        without: frozenset[ObservationId] = frozenset(),
    ) -> bool:
        """Tell whether a corrected species makes PACHA ask the individual of an animal again.

        The animal became Final on another species that is identified individually, so its
        individual waits for an expert as an individual to confirm (UC-18 V4, D-865).

        Args:
            field: A field of a sequence.
            state: The state that the judgement gives the field. The preview of a discard judges a
                field whose row still holds the state before it (UC-07 V1.2).
            without: The answers to leave out, as if they did not count.

        Returns:
            True while the field is not Final and holds an answer on the old species.
        """
        if state is FieldState.FINAL:
            return False
        found = self._connection.execute(_ASKS_ANOTHER, (str(field), identifier_list(without)))
        return found.fetchone() is not None

    def mark(
        self, field: FieldOfASequenceId, arrival: ArrivalKey, experts: ExpertsInForce | None
    ) -> None:
        """Mark each answer on an individual field just judged, and note whose answers stopped.

        The note names the authors of the current answers that this arrival stopped, because the
        Desktop shell asks for them when later records may have changed the marks again. It leaves
        out an author who may no longer see a restricted field, whom PACHA tells nothing of it
        (UC-18 V5.2, D-955). A second handing of the record finds the marks and the note already
        there (C52 of D-1079).

        Args:
            field: The field, whose state and answers the judge wrote. A field of another kind
                keeps its answers as they are.
            arrival: The arrival that made PACHA judge it.
            experts: Reads who held a role at the arrival, or None where no reader is wired.
        """
        found = self._connection.execute(_INDIVIDUAL_FIELDS, (identifier_list([field]),)).fetchone()
        if found is None:
            return
        stopped = self._mark_answers(field, species_final=bool(found[1]))
        authors = self._who_may_see(field, stopped, arrival, experts)
        if authors:
            self._connection.execute(
                "INSERT OR IGNORE INTO stopped_individual_answer"
                " (record, field_of_a_sequence, species_open, authors) VALUES (?, ?, ?, ?)",
                (
                    str(arrival.record),
                    str(field),
                    int(not found[1]),
                    json.dumps(sorted(map(str, authors))),
                ),
            )

    def _who_may_see(
        self,
        field: FieldOfASequenceId,
        authors: set[PersonId],
        arrival: ArrivalKey,
        experts: ExpertsInForce | None,
    ) -> frozenset[PersonId]:
        # Most judgements stop no answer, and then no reader is asked for anybody's role.
        if not authors:
            return frozenset()
        asked, organisation = self._connection.execute(_OBSERVATION_FIELD, (str(field),)).fetchone()
        readers = readers_in_force(self._connection, ObservationFieldId(uuid.UUID(str(asked))))
        its_organisation = OrganisationId(uuid.UUID(str(organisation)))
        return those_who_may_see(experts, its_organisation, readers, authors, arrival)

    # pylint: disable-next=too-many-locals  # One name for each column of the answer and its marks.
    def _mark_answers(self, field: FieldOfASequenceId, *, species_final: bool) -> set[PersonId]:
        # The authors of the current answers that this judgement stops.
        stopped_authors: set[PersonId] = set()
        # The list is read whole, since the loop writes the rows that the statement reads.
        answers = self._connection.execute(_ANSWERS, (str(field),)).fetchall()
        for answer, author, state, *before, another in answers:
            stranger = species_final and bool(another)
            stops = stranger or not species_final
            new_reason = OTHER_SPECIES.value if stranger else None
            # An answer that came while the species was Open never counted, so its author learns
            # nothing from the notice that it waits (UC-02 V15).
            _, stopped, reason = before
            newly = reason != new_reason if stranger else stops and stopped == 0
            if newly and state == AnswerState.CURRENT.value:
                stopped_authors.add(PersonId(uuid.UUID(str(author))))
            marks = [int(not stops), int(stops), new_reason]
            if marks != before:
                self._connection.execute(
                    "UPDATE answer SET counted = ?, stopped_by_species = ?, not_counted_reason = ?"
                    " WHERE id = ?",
                    (*marks, str(answer)),
                )
        return stopped_authors
