"""The adapter that keeps the unsaved work of the people of this computer.

``LocalWorkTables`` serves ``LocalWorkStore`` of ports.py. It keeps each person's unsaved work, each
coordinator's last batch sizes and the people who closed the guide in tables of Annotation's own
file that no replay clears, since none of them is a record (D-1050, UC-02 E2). ``read_open_work``
reads the unsaved work of one assignment for the answering screen, her home and her record.
Another computer, such as a coordinator's, holds none of that work.
"""

import datetime as dt
import sqlite3
from types import MappingProxyType
from typing import Final
from uuid import UUID

from pacha.annotation.domain import CLOSED_STATES, LocalWork
from pacha.shared_kernel.dtos import SequenceAnswer, UnsavedWork
from pacha.shared_kernel.enumerations import BatchKind, MembershipEnd
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    PartitionLockId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.views import field_of_the_animal

# Each kept answer or field work takes the place after the highest place of its table, so the
# places give the order in which a person kept her work, and a sequence or field that she sets
# aside again moves to the end (UC-02 V11.2, UC-16 V5.2). The assignment and the time of her last
# change go only into the row of a sequence or field that she left open. Setting it aside replaces
# the row without the two, so the row holds one of the two states and never both (UC-02 E2, V11,
# UC-16 E3, V5).
_KEEP_ANSWER: Final = (
    "INSERT OR REPLACE INTO unsaved_answer"
    " (annotator, sequence, answer, left_open_in, left_open_at, place)"
    " VALUES (?, ?, ?, ?, ?, (SELECT COALESCE(MAX(place), 0) + 1 FROM unsaved_answer))"
)
_KEEP_FIELD_WORK: Final = (
    "INSERT OR REPLACE INTO unsaved_field_work"
    " (member, field_of_a_sequence, work, left_open_in, left_open_at, place)"
    " VALUES (?, ?, ?, ?, ?, (SELECT COALESCE(MAX(place), 0) + 1 FROM unsaved_field_work))"
)
# Her answer covers the animal, so the work that she kept on another track of it goes too (UC-37).
_DROP_FIELD_WORK: Final = (
    "DELETE FROM unsaved_field_work WHERE member = ?"  # noqa: S608  # nosec B608  # Fixed text, no value.
    f" AND {field_of_the_animal('field_of_a_sequence')} = ?"
)
_KEPT_ANSWER: Final = "SELECT answer FROM unsaved_answer WHERE annotator = ? AND sequence = ?"
_DROP_ANSWER: Final = "DELETE FROM unsaved_answer WHERE annotator = ? AND sequence = ?"
_CHANGE_ANSWER: Final = "UPDATE unsaved_answer SET answer = ? WHERE annotator = ? AND sequence = ?"
_KEEP_SIZE: Final = (
    "INSERT OR REPLACE INTO last_batch_size (coordinator, kind, size) VALUES (?, ?, ?)"
)
_LAST_SIZE: Final = "SELECT size FROM last_batch_size WHERE coordinator = ? AND kind = ?"
_CLOSE_GUIDE: Final = "INSERT OR IGNORE INTO closed_guide (person) VALUES (?)"
_GUIDE_CLOSED: Final = "SELECT 1 FROM closed_guide WHERE person = ?"
# An annotator sets aside whole sequences of an annotation batch only (UC-02 V11.1), so her kept
# answers belong to the assignment through the sequences of its batch. One that the batch freed as
# complete stays within her reach, so her unsaved correction of it comes back too (UC-02 V10, E2.1).
# When her assignment closes, her work on the sequence she had open is lost, and she may take the
# same batch again (UC-02 E4, D-541). A sequence left open in another assignment therefore stays
# out. The row names the assignment, because two times cannot tell: a computer whose clock runs
# behind dates her work before the issue of the assignment in which she did it (D-371).
_ANSWERS_OF: Final = (
    "SELECT u.sequence, u.answer, u.left_open_at"  # noqa: S608  # nosec B608  # Joins a constant only.
    " FROM unsaved_answer AS u"
    " JOIN assignment AS a ON a.holder = u.annotator"
    " JOIN batch_assignment AS b ON b.id = a.id"
    " WHERE a.id = ? AND (u.left_open_in IS NULL OR u.left_open_in = a.id)"
    " AND EXISTS (SELECT 1 FROM batch_membership AS m"
    " WHERE m.batch = b.batch AND m.sequence = u.sequence"
    f" AND (m.held = 1 OR m.freed_because = '{MembershipEnd.COMPLETE.value}'))"
    " ORDER BY u.place"
)
# A person works a field only while a review batch or an escalation holds it for her
# (set_aside_field P4; UC-16 V5.1, UC-48 V5.1), so her field work belongs to the review batch that
# holds the field now or to the escalation that names it. An annotation batch claims no field
# work: an annotator sets aside whole sequences (UC-02 V11.1). Two review batches of one expert may
# hold different fields of one sequence, so a review batch never claims a field by its sequence. It
# claims the row of every animal of a field that it holds (UC-16 V4).
# When the assignment through which she worked a field closes, her unsaved work on it is lost
# (UC-16 E8). While that assignment is open, another one of hers that holds the same field claims
# the work too, because a field of her review batch may also be escalated to her by name, and she
# must find her work whichever of the two the screen asks for (UC-16 E3.1, UC-19).
# A match may let the field that she worked on count on another track's field. The assignment then
# holds that field, so the statement gives her work there. The row keeps its own field, and her
# work goes back by itself when the tracks part (UC-37).
_FIELD_WORK_OF: Final = (
    "SELECT w.on_the_animal, w.work, w.left_open_at FROM"  # noqa: S608  # nosec B608  # Fixed text, no value.
    f" (SELECT *, {field_of_the_animal('field_of_a_sequence')} AS on_the_animal"
    "  FROM unsaved_field_work) AS w"
    " JOIN assignment AS a ON a.holder = w.member"
    " LEFT JOIN batch_assignment AS b ON b.id = a.id"
    " WHERE a.id = :assignment"
    " AND (w.left_open_in IS NULL OR EXISTS (SELECT 1 FROM assignment AS o"
    " WHERE o.id = w.left_open_in AND o.state NOT IN (SELECT value FROM json_each(:closed))))"
    " AND (EXISTS (SELECT 1 FROM held_field AS h"
    " JOIN field_of_a_sequence AS named ON named.id = h.field_of_a_sequence"
    " JOIN field_of_a_sequence AS f ON f.sequence = named.sequence AND f.field = named.field"
    " WHERE h.review_batch = b.batch AND h.held = 1 AND f.id = w.on_the_animal)"
    " OR EXISTS (SELECT 1 FROM escalation_escalated_fields AS e"
    " WHERE e.escalation = a.id AND e.field_of_a_sequence = w.on_the_animal))"
    " ORDER BY w.place"
)


def read_open_work(connection: sqlite3.Connection, assignment: AssignmentId) -> LocalWork:
    """Read the unsaved work of an assignment's holder on its sequences and fields.

    A sequence or field that the assignment no longer reaches drops out of the work: a coordinator
    frees a sequence (UC-06 V8), and a field leaves its review batch once it stops being doubtful
    (UC-06 V5). A sequence that the batch freed as complete stays in the work (UC-02 V10).

    Args:
        connection: A connection to Annotation's own file; a read-only one serves too.
        assignment: The assignment.

    Returns:
        Her kept work, in the order this computer kept it; empty when she kept none. Of the work
        on two tracks that a match made one animal, she gets the work that she changed last.
    """
    answers: dict[SequenceId, SequenceAnswer] = {}
    changes: list[tuple[SequenceId, dt.datetime]] = []
    for held, text, left_open_at in connection.execute(_ANSWERS_OF, (str(assignment),)):
        sequence = SequenceId(UUID(str(held)))
        answers[sequence] = SequenceAnswer.model_validate_json(str(text))
        if left_open_at is not None:
            changes.append((sequence, dt.datetime.fromisoformat(str(left_open_at))))
    fields: dict[FieldOfASequenceId, UnsavedWork] = {}
    field_changes: dict[FieldOfASequenceId, dt.datetime] = {}
    for held, text, left_open_at in connection.execute(
        _FIELD_WORK_OF, {"assignment": str(assignment), "closed": to_column(CLOSED_STATES)}
    ):
        field = FieldOfASequenceId(UUID(str(held)))
        # A later row on the same animal takes the place of the earlier one, as it would on one
        # track, so a field that she set aside last is no longer left open (UC-16 E3, V5).
        fields.pop(field, None)
        field_changes.pop(field, None)
        fields[field] = UnsavedWork.model_validate_json(str(text))
        if left_open_at is not None:
            field_changes[field] = dt.datetime.fromisoformat(str(left_open_at))
    return LocalWork(
        answers=MappingProxyType(answers),
        fields=MappingProxyType(fields),
        # The rows come in the order she changed them, and the sequence or field she changed last
        # is the one that was on her screen when the session ended (UC-02 E2, UC-16 E3).
        left_open=MappingProxyType(dict(reversed(changes))),
        fields_left_open=MappingProxyType(dict(reversed(field_changes.items()))),
    )


class LocalWorkTables:
    """Serves ``LocalWorkStore`` over tables of Annotation's own file.

    The tables ``unsaved_answer``, ``unsaved_field_work``, ``last_batch_size`` and ``closed_guide``
    stay out of the subscriber's ``REBUILT``, so a replay of the records keeps their rows: the work
    is no record, and no record file could give it back (D-1050; the planner's ruling of 18
    November 2026 under D-1114). Each change commits in a transaction of its own, and SQLite's
    synchronous setting FULL makes the commit wait for the disk, so an interruption loses at most
    the change under way (UC-02 E2, D-577).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep Annotation's own file, which holds the work beside the module's rows.

        Args:
            own: Annotation's own file, open for writing.
        """
        self._own = own

    def drop_tracks(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Drop every answer on a track from the answer that an annotator keeps on a sequence.

        Her kept answer loses its answers on tracks, and the rest of it stays, such as a blank or
        a comment (UC-02 V6.1). Clearing the proposals is an act of her annotation batch, so her
        kept work on a field that a review batch or an escalation holds keeps its tracks.

        Args:
            annotator: The annotator.
            sequence: The sequence whose tracks she clears.
        """
        with self._own.transaction() as connection:
            kept = connection.execute(_KEPT_ANSWER, (str(annotator), str(sequence))).fetchone()
            if kept is not None:
                answer = SequenceAnswer.model_validate_json(str(kept[0]))
                cleared = answer.model_copy(update={"track_answers": ()})
                connection.execute(
                    _CHANGE_ANSWER, (cleared.model_dump_json(), str(annotator), str(sequence))
                )

    def keep_answers(
        self, annotator: PersonId, sequence: SequenceId, partial_answer: SequenceAnswer
    ) -> None:
        """Keep an annotator's answers on a sequence that she sets aside, in place of earlier ones.

        Args:
            annotator: The annotator.
            sequence: The sequence that she sets aside.
            partial_answer: Her answers so far (UC-02 V11.2).
        """
        with self._own.transaction() as connection:
            connection.execute(
                _KEEP_ANSWER,
                (str(annotator), str(sequence), partial_answer.model_dump_json(), None, None),
            )

    def keep_open_answers(
        self,
        annotator: PersonId,
        assignment: AssignmentId,
        partial_answer: SequenceAnswer,
        changed_at: dt.datetime,
    ) -> None:
        """Keep an annotator's answers on the sequence open on her screen, in place of earlier ones.

        Args:
            annotator: The annotator.
            assignment: The assignment in which she works on the sequence.
            partial_answer: Her answers so far, which name the sequence (UC-02 E2.1).
            changed_at: When she made the change, by the trusted time.
        """
        with self._own.transaction() as connection:
            connection.execute(
                _KEEP_ANSWER,
                (
                    str(annotator),
                    str(partial_answer.sequence),
                    partial_answer.model_dump_json(),
                    str(assignment),
                    to_column(changed_at),
                ),
            )

    def drop_answers(self, annotator: PersonId, sequence: SequenceId) -> None:
        """Drop the answers that an annotator kept on a sequence, set aside or left open.

        Two acts need it. ``record_sequence_answers`` saved the answer, so no unsaved work is left
        on the sequence (UC-02 E2). Media's act remove_sequence_from_batch calls it through the
        composition, since the work is Annotation's own and no sequence outside the batch needs it
        (UC-02 E14.2). A sequence with no kept answer changes nothing.

        Args:
            annotator: The annotator.
            sequence: The sequence that she saved or that leaves her batch.
        """
        with self._own.transaction() as connection:
            connection.execute(_DROP_ANSWER, (str(annotator), str(sequence)))

    def drop_proposal(self, coordinator: PersonId, lock: PartitionLockId) -> None:
        """Drop nothing, since this computer keeps no proposal of a partition.

        The window shows the proposal that ``get_partition_proposal`` computes, and no step of
        the contracts keeps one on this computer (UC-06 V4.2). The last batch size stays too: only
        ``accept_partition`` keeps a size, so an abandoned partition leaves none (D-498).

        Args:
            coordinator: The coordinator.
            lock: The lock of the partition that she abandons.
        """
        del coordinator, lock  # No table holds a proposal, so nothing names the lock (UC-06 V4.2).

    def keep_work(
        self, member: PersonId, field_of_a_sequence: FieldOfASequenceId, work: UnsavedWork
    ) -> None:
        """Keep a member's work on a field that she sets aside, in place of earlier work.

        Args:
            member: The member.
            field_of_a_sequence: The field that she sets aside.
            work: Her tracks, answers and chosen value so far (UC-16 V5.1, UC-48 V5.1).
        """
        with self._own.transaction() as connection:
            connection.execute(
                _KEEP_FIELD_WORK,
                (str(member), str(field_of_a_sequence), work.model_dump_json(), None, None),
            )

    def keep_open_work(
        self,
        member: PersonId,
        field_of_a_sequence: FieldOfASequenceId,
        work: UnsavedWork,
        *,
        assignment: AssignmentId,
        changed_at: dt.datetime,
    ) -> None:
        """Keep a member's work on the field open on her screen, in place of earlier work.

        Args:
            member: The member.
            field_of_a_sequence: The field that she works on.
            work: Her tracks, answers and chosen value so far (UC-16 E3.1).
            assignment: The review assignment or the escalation through which she works the field.
            changed_at: When she made the change, by the trusted time.
        """
        with self._own.transaction() as connection:
            connection.execute(
                _KEEP_FIELD_WORK,
                (
                    str(member),
                    str(field_of_a_sequence),
                    work.model_dump_json(),
                    str(assignment),
                    to_column(changed_at),
                ),
            )

    def drop_work(self, member: PersonId, field_of_a_sequence: FieldOfASequenceId) -> None:
        """Drop the work that a member kept on a field, set aside or left open.

        ``record_answer`` and ``record_individual_answer`` saved her answer, so no unsaved work is
        left on the animal, whichever of its tracks she worked on (UC-16 E3, UC-37). A field with
        no kept work changes nothing.

        Args:
            member: The member.
            field_of_a_sequence: The field that she answered.
        """
        with self._own.transaction() as connection:
            connection.execute(_DROP_FIELD_WORK, (str(member), str(field_of_a_sequence)))

    def open_work(self, assignment: AssignmentId) -> LocalWork:
        """Give the unsaved work of an assignment's holder on its sequences and fields.

        Args:
            assignment: The assignment.

        Returns:
            Her kept work, as ``read_open_work`` reads it.
        """
        return read_open_work(self._own.connection, assignment)

    def keep_batch_size(self, coordinator: PersonId, kind: BatchKind, size: int) -> None:
        """Keep the size of the request whose proposal a coordinator accepted (D-498).

        Args:
            coordinator: The coordinator.
            kind: Whether the partition was of annotation or of review.
            size: The size of her request, in sequences or in doubtful fields.
        """
        with self._own.transaction() as connection:
            connection.execute(_KEEP_SIZE, (str(coordinator), kind.value, size))

    def mark_guide_closed(self, person: PersonId) -> None:
        """Keep on this computer that a person skipped or finished the guide (UC-02 V18.1).

        A second mark of the same person changes nothing, since the guide stays closed for her.

        Args:
            person: The person who closed the guide.
        """
        with self._own.transaction() as connection:
            connection.execute(_CLOSE_GUIDE, (str(person),))

    def guide_closed(self, person: PersonId) -> bool:
        """Tell whether a person skipped or finished the guide on this computer (UC-02 V18.1).

        Args:
            person: The person.

        Returns:
            True once ``mark_guide_closed`` kept her mark.
        """
        return self._own.connection.execute(_GUIDE_CLOSED, (str(person),)).fetchone() is not None

    def last_batch_size(self, coordinator: PersonId, kind: BatchKind) -> int | None:
        """Give the batch size that a coordinator used last on this computer.

        Args:
            coordinator: The coordinator.
            kind: Whether the batches are of annotation or of review.

        Returns:
            The size, or None when she has accepted no partition of that kind here yet.
        """
        row = self._own.connection.execute(_LAST_SIZE, (str(coordinator), kind.value)).fetchone()
        return None if row is None else int(row[0])
