"""The votes that other people cast on a doubtful field, seeded as their computers would send them.

An annotator's answer on a review field belongs to an annotation batch of hers, and the review
scene cuts none. The seeding writes the rows that her record gives once it arrives: the
observation with its arrival stamp, the answer with the role that her assignment would give, and
the values she chose. The scenarios of UC-16 need such votes to put points on the options, a
species on the organisation's sensitive list and a field that is already Final.
"""

import uuid
from collections.abc import Iterable

from pacha.annotation.consensus.field_states import FieldStates
from pacha.shared_kernel.enumerations import AnswerKind, FieldKind, FieldReaders, Role, TaxonRank
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    ObservationFieldId,
    PersonId,
)
from pacha.shared_kernel.records import Record
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.answers import START
from tests.support.bus import stamp_at
from tests.support.discards import discard_record
from tests.support.review_queries import ReviewQueue


class ReviewVotes:
    """Seeds what other people answered on the fields of one expert's review batch.

    Every seeded vote arrives before the first record that the service writes, so an answer that
    the expert gives later comes last in the arrival order that every computer shares (D-694).
    """

    def __init__(self, queue: ReviewQueue) -> None:
        """Keep the review batch whose fields receive the votes.

        Args:
            queue: The expert's review batch.
        """
        self._queue = queue

    def make_species(
        self, *, sensitive: Iterable[FieldValueId], plain: Iterable[FieldValueId]
    ) -> None:
        """Make the batch's list the species field, with the values that the organisation marks.

        Args:
            sensitive: The values whose species is on the organisation's sensitive list (D-696).
            plain: The values whose species is not on it.
        """
        scene = self._queue.scene
        with self._queue.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?",
                (FieldKind.SPECIES.value, str(scene.observation_field)),
            )
            for marked, values in ((1, sensitive), (0, plain)):
                for value in values:
                    connection.execute(
                        "INSERT INTO species (id, scientific_name, rank, sensitive,"
                        " identified_individually) VALUES (?, ?, 'species', ?, 0)",
                        (str(value), f"invented species {value}", marked),
                    )

    def flag(self, person: PersonId, doubt: str, *, row: FieldOfASequenceId | None = None) -> str:
        """Seed an annotator's flag: an unknown answer that carries a doubt (D-246).

        Args:
            person: Who flags.
            doubt: The words of her doubt.
            row: The row of the field; the first doubtful field when None.

        Returns:
            The flagged answer's identifier.
        """
        return self.cast(
            person,
            None,
            role=Role.ANNOTATOR,
            kind=AnswerKind.UNKNOWN,
            flagged=True,
            doubt=doubt,
            row=row,
        )

    def add_genus(self) -> FieldValueId:
        """Add the genus of the batch's species to the list, as a coarser answer names it (D-293).

        Returns:
            The value.
        """
        scene = self._queue.scene
        genus = FieldValueId(uuid.uuid4())
        with self._queue.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position)"
                " VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, 3)",
                (
                    str(genus),
                    to_column(wording_of("an invented genus")),
                    START.isoformat(),
                    str(scene.observation_field),
                ),
            )
            connection.execute(
                "INSERT INTO species (id, scientific_name, rank, sensitive,"
                " identified_individually) VALUES (?, 'invented genus', 'genus', 1, 0)",
                (str(genus),),
            )
            # The genus and its species belong to one family, one order and one class.
            connection.executemany(
                "INSERT INTO species_taxonomic_group (species, rank, taxonomic_group)"
                " SELECT id, ?, ? FROM species",
                [
                    (rank.value, str(uuid.uuid4()))
                    for rank in (TaxonRank.FAMILY, TaxonRank.ORDER, TaxonRank.CLASS)
                ],
            )
        return genus

    def cast(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One answer has these parts.
        self,
        person: PersonId,
        value: FieldValueId | None,
        *,
        role: Role,
        row: FieldOfASequenceId | None = None,
        kind: AnswerKind = AnswerKind.VALUE,
        flagged: bool = False,
        doubt: str | None = None,
        comment: str | None = None,
        identifier: uuid.UUID | None = None,
    ) -> str:
        """Seed one answer that arrived before every answer that the service writes.

        Args:
            person: Who answered.
            value: The value she chose, or None for an answer of kind unknown or not visible.
            role: The role that her assignment gave her answer.
            row: The row of the field; the first doubtful field when None.
            kind: What kind of answer it is.
            flagged: Whether the answer flags the field for the experts.
            doubt: The words of her doubt, which a flagged answer carries.
            comment: The comment she added to her answer, or None.
            identifier: The answer's identifier, when a test needs its place in an ordering;
                a new one when None.

        Returns:
            The answer's identifier.
        """
        return seed_vote(
            self._queue.world,
            person,
            value,
            role=role,
            row=row or self._queue.scene.field,
            kind=kind,
            flagged=flagged,
            doubt=doubt,
            comment=comment,
            identifier=identifier,
        )

    def discard(self, coordinator: PersonId, answer: str) -> Record:
        """Write the record with which a coordinator discards a seeded answer, without landing it.

        A discard of the only flag of a field ends the doubt that the flag raised (UC-19 E7).

        Args:
            coordinator: Who discards.
            answer: The answer's identifier.

        Returns:
            The discard's record, made at the fake clock's time.
        """
        return discard_record(self._queue.world, coordinator, answer)

    def settle(self, row: FieldOfASequenceId | None = None) -> None:
        """Judge a field with the answers that were seeded and write the state that results.

        The subscriber does the same when a record arrives; a field whose answers were seeded has
        no arrival to wait for.

        Args:
            row: The row of the field; the first doubtful field when None.
        """
        with self._queue.world.own.transaction() as connection:
            FieldStates(connection).derive(row or self._queue.scene.field)

    def hold_as_expert(self, person: PersonId) -> AssignmentId:
        """Let another expert take the same review batch, as a second computer sends her take.

        Args:
            person: The expert, made by ``Scene.person`` with the expert role.

        Returns:
            Her review assignment.
        """
        scene = self._queue.scene
        scene.world.service.take_batch(person, scene.offer.batch)
        self._queue.land()
        return AssignmentId(scene.scene.written()[-1].identifier)

    def mark_needs_another_expert(self, row: FieldOfASequenceId) -> None:
        """Mark a field as the judge marks it when no other expert may answer it (D-941).

        The world wires no reader of the experts in force, so the judge never marks a field.

        Args:
            row: The row of the field.
        """
        with self._queue.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET needs_another_expert = 1 WHERE id = ?", (str(row),)
            )

    def add_count(self) -> FieldOfASequenceId:
        """Add the count of the first sequence's animal: a number field that the batch holds too.

        Returns:
            The row of the count, which carries the track of the first doubtful field.
        """
        field = ObservationFieldId(uuid.uuid4())
        self._queue.world.give_field(field, FieldReaders.EVERY_MEMBER)
        return self._hold_row(field, FieldKind.NUMBER, track=True, held=True)

    def add_list_field(
        self, *, held: bool = True
    ) -> tuple[FieldOfASequenceId, tuple[FieldValueId, FieldValueId]]:
        """Add a second list field of the first sequence, with two values.

        Args:
            held: Whether the review batch holds the new row, as it holds a doubtful field; a
                field that is Final belongs to no review batch.

        Returns:
            The row of the field, and its two values.
        """
        field = ObservationFieldId(uuid.uuid4())
        self._queue.world.give_field(field, FieldReaders.EVERY_MEMBER)
        values = (FieldValueId(uuid.uuid4()), FieldValueId(uuid.uuid4()))
        with self._queue.world.own.transaction() as connection:
            connection.executemany(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position)"
                " VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, ?)",
                [
                    (
                        str(value),
                        to_column(wording_of("an invented value")),
                        START.isoformat(),
                        str(field),
                        position,
                    )
                    for position, value in enumerate(values)
                ],
            )
        return self._hold_row(field, FieldKind.LIST_OF_VALUES, track=False, held=held), values

    def _hold_row(
        self, field: ObservationFieldId, kind: FieldKind, *, track: bool, held: bool
    ) -> FieldOfASequenceId:
        scene = self._queue.scene
        with self._queue.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = ? WHERE id = ?", (kind.value, str(field))
            )
        row = scene.add_row(field, scene.track if track else None)
        if held:
            # The batch holds the new row for the period of the first doubtful field's holding.
            with self._queue.world.own.transaction() as connection:
                connection.execute(
                    "INSERT INTO held_field (id, period, held, review_batch, field_of_a_sequence)"
                    " SELECT ?, period, 1, review_batch, ? FROM held_field"
                    " WHERE review_batch = ? AND field_of_a_sequence = ?",
                    (str(uuid.uuid4()), str(row), str(scene.offer.batch), str(scene.field)),
                )
        return row


def seed_vote(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One answer has these parts.
    world: PartitionWorld,
    person: PersonId,
    value: FieldValueId | None,
    *,
    role: Role,
    row: FieldOfASequenceId,
    kind: AnswerKind = AnswerKind.VALUE,
    flagged: bool = False,
    doubt: str | None = None,
    comment: str | None = None,
    identifier: uuid.UUID | None = None,
) -> str:
    """Seed one answer that arrived before every answer that the service writes.

    Args:
        world: The wired module.
        person: Who answered.
        value: The value she chose, or None for an answer of kind unknown or not visible.
        role: The role that her assignment gave her answer.
        row: The row of the field.
        kind: What kind of answer it is.
        flagged: Whether the answer flags the field for the experts.
        doubt: The words of her doubt, which a flagged answer carries.
        comment: The comment she added to her answer, or None.
        identifier: The answer's identifier; a new one when None.

    Returns:
        The answer's identifier.
    """
    field = str(row)
    answer = str(uuid.uuid4() if identifier is None else identifier)
    ((sequence,),) = world.rows("SELECT sequence FROM field_of_a_sequence WHERE id = ?", field)
    # A record that arrives not counted makes the module replay its file, which writes these rows
    # again.
    with world.by_hand() as rows:
        rows.execute(
            "INSERT INTO observation (id, classification_method, classification_timestamp,"
            " arrived_at, number_value, sequence, field_of_a_sequence, named_individual)"
            " VALUES (?, 'human', ?, ?, NULL, ?, ?, NULL)",
            (answer, START.isoformat(), to_column(stamp_at(0)), str(sequence), field),
        )
        rows.execute(
            "INSERT INTO answer (id, answer_kind, flagged, comment, time_taken, time_estimated,"
            " author_role, not_counted_reason, counted_later_at, counted, accepted_proposal,"
            " reply_opened_at, locked, not_blind, blanked, state, classified_by, picked_views,"
            " assignment, accepted_from) VALUES (?, ?, ?, ?, NULL, 0, ?, NULL, NULL, 1, 0,"
            " NULL, 0, 0, 0, 'Current', ?, '[]', NULL, '[]')",
            (answer, kind.value, int(flagged), comment, role.value, str(person)),
        )
        if value is not None:
            rows.execute(
                "INSERT INTO observation_values (observation, field_value) VALUES (?, ?)",
                (answer, str(value)),
            )
        if doubt is not None:
            rows.execute(
                "INSERT INTO message (id, text, written_at, author_role, instant, erased,"
                " sequence, author, addressed_to, points_to, replies_to, flagged_answer,"
                " escalation, field_of_a_sequence, counted) VALUES (?, ?, ?, ?, NULL, 0, ?, ?,"
                " NULL, NULL, NULL, ?, NULL, ?, 1)",
                (
                    str(uuid.uuid4()),
                    doubt,
                    START.isoformat(),
                    role.value,
                    str(sequence),
                    str(person),
                    answer,
                    field,
                ),
            )
    return answer


def keep_from_annotators(world: PartitionWorld, row: FieldOfASequenceId) -> None:
    """Restrict a field to the coordinators, the experts and the specialists, by hand.

    Args:
        world: The world whose file holds the field.
        row: A row of the field to restrict.
    """
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE observation_field SET readers = ? WHERE id ="
            " (SELECT field FROM field_of_a_sequence WHERE id = ?)",
            (FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS.value, str(row)),
        )
