"""How many places a batch has, counted from what each of its fields still needs (UC-07 step 2).

PACHA never gives a batch more people than its answers need, since an extra answer changes nothing
and costs a volunteer her time (D-541, UC-07 E7). The count takes one field at a time:

- the consensus rule says how many more people the field takes if everyone agrees from now on;
- each person who holds the batch and has not answered that field yet will give one of those
  answers;
- the rest are the places that the field leaves free.

The people of the batch fill their own places, and the field that leaves the most places free adds
its number to them. The batch gains places whenever an answer needs more people than the batch
has, whether the answers agree or not (D-901, D-905). For example, an ordinary species needs three
annotators, so a fresh batch has three places. Once the three have answered, and no two of them
agree on one field, that field needs three more people who do, and the batch has six.

An answer on an individual has no vote until the species of its animal is Final, yet its author is
not asked again: in an annotation batch, her answer fills a place of the field (UC-48 E9).

An annotation batch counts annotators. A review batch counts experts, and a specialist counts as
one (D-511, D-545). A field is asked for each animal of a sequence. An annotator answers the whole
sequence once, so she answers no animal that comes later (UC-02 main.1). An expert receives a
doubtful field one animal at a time, so she still answers the others (UC-16 V4).

A holder who showed the answers of a doubtful field as a coordinator leaves it to another expert, so
she fills no place for it and the batch has room for that expert (UC-16 E9, D-744).

Every computer must keep the same takes, so the count reads only what arrived: an answer, a removal,
an escalation or a shown field that still waits on its author's computer changes nothing here
(D-370, D-694).
"""

import uuid
from collections.abc import Collection, Iterable, Iterator
from dataclasses import dataclass, replace
from itertools import groupby
from operator import itemgetter
from sqlite3 import Connection
from typing import Final, Self

from pacha.annotation.consensus.experts import ExpertsInForce
from pacha.annotation.consensus.field_states import FieldReading, FieldStates
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.domain import BatchPeople
from pacha.annotation.doubt_reads import DoubtRows, RowInReview
from pacha.annotation.ports import BatchLimits
from pacha.shared_kernel.enumerations import AnswerState, FieldState, MembershipEnd
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import (
    BatchId,
    FieldOfASequenceId,
    ObservationFieldId,
    ObservationId,
    PersonId,
)
from pacha.shared_kernel.views import FIELD_IN_FORCE, identifier_list

# One expert holds an experts' check batch, which PACHA cuts for her alone (UC-47 V6, D-726).
_PEOPLE_OF_A_CHECK: Final = 1

SEQUENCE_OPENS: Final = (
    "NOT EXISTS (SELECT 1 FROM sequence_repair p WHERE p.sequence = {sequence} AND p.in_repair = 1)"
    " AND NOT EXISTS (SELECT 1 FROM sequence_withdrawal w WHERE w.sequence = {sequence})"
)
"""The condition for a sequence to leave work, where ``sequence`` is the column that names it.

A sequence in repair has no work left until its media open again (D-301, UC-02 E1.2). One that was
withdrawn has none at all, although a membership that had ended as complete would still count it
(D-537).
"""

_KIND: Final = "SELECT is_experts_check FROM review_batch WHERE id = ?"
# Each field that an annotation batch asks of each of its sequences: once for each row that the
# field has there, or once with no row. A sequence that the batch freed as complete has no open
# field and adds nobody, until a discard opens one and the batch holds the sequence again (UC-43
# Update step 4). Its rows are read here, so the count is the same before the discard arrives.
_ROWS_OF_SEQUENCES: Final = (
    "SELECT m.sequence, q.observation_field,"  # noqa: S608  # nosec B608  # Joins constants only.
    " f.id, f.state"
    " FROM batch_membership m JOIN annotation_batch_asked_fields q ON q.annotation_batch = m.batch"
    " LEFT JOIN field_of_a_sequence f"
    f" ON f.sequence = m.sequence AND f.field = q.observation_field AND {FIELD_IN_FORCE}"
    f" WHERE m.batch = ? AND (m.held = 1 OR m.freed_because = '{MembershipEnd.COMPLETE.value}')"
    f" AND {SEQUENCE_OPENS.format(sequence='m.sequence')}"
    " ORDER BY m.sequence, q.observation_field, f.id"
)
# The observation type is the field whose list has a blank. It has a row for each animal of the
# sequence, whichever batch asked it.
_TYPES_OF_SEQUENCE: Final = (
    "SELECT f.id FROM field_of_a_sequence f"  # noqa: S608  # nosec B608  # Joins a constant only.
    f" WHERE f.sequence = ? AND {FIELD_IN_FORCE}"
    " AND EXISTS (SELECT 1 FROM field_value v WHERE v.field = f.field AND v.camtrap_term = 'blank')"
    " ORDER BY f.id"
)
_SEQUENCES_THAT_OPEN: Final = (
    "SELECT given.value FROM json_each(?) given"  # noqa: S608  # nosec B608  # Joins module constants only.
    f" WHERE {SEQUENCE_OPENS.format(sequence='given.value')}"
)
# The answers on every row of a sequence, the rows of a removed animal among them, as PACHA reads
# them to choose the sequences that a person still answers. An answer that waits is on its author's
# computer alone, a discarded one counts as no answer, and a newer answer of the same person takes
# the place of a superseded one (D-370, D-521, D-419).
_ANSWERS_ON_SEQUENCE: Final = (
    "SELECT f.field, f.id, a.id, a.classified_by, a.counted FROM field_of_a_sequence f"
    " JOIN observation o ON o.field_of_a_sequence = f.id JOIN answer a ON a.id = o.id"
    " WHERE f.sequence = ? AND o.arrived_at IS NOT NULL AND a.state = ?"
    " AND a.id NOT IN (SELECT answer FROM discard_discarded_answers)"
)
_WHO_SHOWED: Final = (
    "SELECT DISTINCT person FROM shown_field"
    " WHERE field_of_a_sequence = ? AND arrived_at IS NOT NULL"
)


@dataclass(frozen=True)
class PeopleNeed:
    """The people that one field of one animal still takes, and those whom PACHA asks no more.

    Attributes:
        more_people: How many more people the field takes if each of them agrees.
        asked_no_more: The people who already answered it and will not answer it again. For an
            annotator, an answer on any animal of the sequence is enough; for an expert, only an
            answer on this animal. An expert who showed the answers on this animal as a
            coordinator is one of them, whether or not she answered (UC-16 E9).
    """

    more_people: int
    asked_no_more: frozenset[PersonId] = frozenset()

    def free_places(self, people: BatchPeople) -> int:
        """Count the answers that nobody of the batch will give.

        Example: a field takes 2 more people. Ana holds the batch and has not answered the field,
        so 1 place is free. Had she answered it, both would be.

        Args:
            people: The people of the batch.

        Returns:
            The places the field leaves free; below 0 when more holders than it needs will answer.
        """
        return self.more_people - len(people.holders - self.asked_no_more)

    def once_answers_count(self, given_by: Collection[PersonId]) -> Self:
        """Give the need of a field whose answers have no vote yet but will have one.

        Example: a field without any vote takes 3 people. Two have answered it, so it takes 1 more.

        Args:
            given_by: The people whose answer waits for its vote. They answered the animal whose
                individual the field names, since an answer on another animal never votes on it.

        Returns:
            The same need, less the people who gave those answers.
        """
        return replace(self, more_people=max(0, self.more_people - len(given_by)))


def count_places(people: BatchPeople, needs: Iterable[PeopleNeed]) -> int:
    """Count the places of a batch: those its people fill and those its neediest field adds.

    Args:
        people: The people of the batch.
        needs: What each field of the batch that is still open needs.

    Returns:
        The places; as many as the people when no field leaves one free.
    """
    return len(people) + max([0, *(need.free_places(people) for need in needs)])


def people_lacking(
    fields: "FieldNeeds", batch: BatchId, people: BatchPeople, *, review: bool
) -> int:
    """Count the further people that a batch takes, or the holders whom no field of it needs.

    The offer never falls below the people of the batch, since PACHA takes a batch from nobody
    (``count_places``). The preview of late answers also tells a coordinator how many holders the
    answers would leave without a use (CE-7, D-690).

    Example: two annotators hold a batch whose one field takes 1 more person, and neither answered
    it. The batch lacks -1 people, so one of the two is one more than it needs. Once the field is
    Final, nobody needs either of them, and the batch lacks -2.

    Args:
        fields: Reads what each field of the batch needs.
        batch: The batch.
        people: The people of the batch.
        review: Whether it is a review batch, whose fields need experts.

    Returns:
        The further people that its neediest field takes beside the holders who have still to
        answer it; below 0, how many people hold the batch beyond its need. An experts' check lacks
        nobody, and neither does a batch without any field that the rule judges.
    """
    if fields.is_experts_check(batch):
        # PACHA cuts a check for one expert, who owes a blind answer on every row that it keeps. No
        # state of a field therefore asks for another person or frees her (UC-47 V6).
        return 0
    found = fields.of_experts(batch) if review else fields.of_annotators(batch)
    needs = [need for need in found if need is not None]
    wanted = [need.free_places(people) for need in needs if need.more_people > 0]
    if wanted:
        return max(wanted)
    return -len(frozenset().union(*(people.holders - need.asked_no_more for need in needs)))


class ConsensusLimits(BatchLimits):
    """Counts the places of a batch over Annotation's own file."""

    def __init__(self, own: OwnFile, experts: ExpertsInForce | None = None) -> None:
        """Keep the module's own file and the reader of the experts.

        Args:
            own: The module's own file, which the subscriber's transaction may have open.
            experts: Reads the experts on hand at an answer's arrival, as the consensus rule does
                when it judges the field; None waives no expert.
        """
        self._connection = own.connection
        self._experts = experts

    def people_allowed(
        self,
        batch: BatchId,
        people: BatchPeople,
        discarded: frozenset[ObservationId] = frozenset(),
    ) -> int | None:
        """Give the number of people that the batch may have, from the records that arrived.

        Args:
            batch: The batch.
            people: The people who fill a place of it.
            discarded: The answers that the same act discards, which count as given by nobody.

        Returns:
            The number, or None while the batch's organisation has no consensus rule.
        """
        kind = self._connection.execute(_KIND, (str(batch),)).fetchone()
        if kind is not None and kind[0]:
            return _PEOPLE_OF_A_CHECK
        # One reader of the rule serves one count, since its caches hold until a record arrives.
        states = FieldStates(self._connection, self._experts)
        fields = FieldNeeds(self._connection, states, discarded)
        needs = list(fields.of_annotators(batch) if kind is None else fields.of_experts(batch))
        # A field whose creation has not arrived, or whose deletion has, takes nobody (D-904). When
        # no field has a judgement, the founding's rule has not arrived (D-1098).
        judged = [need for need in needs if need is not None]
        return count_places(people, judged) if judged or not needs else None


@dataclass(frozen=True)
class _Given:
    """One answer of a sequence, as the count reads it.

    Attributes:
        field: The observation field answered.
        row: The field of the sequence answered, which belongs to one animal.
        author: Who answered.
        counts: Whether the consensus rule counts the answer. The rule leaves out an answer that
            arrived after its assignment closed, for example, yet its author is not asked again.
    """

    field: str
    row: str
    author: PersonId
    counts: bool


class FieldNeeds:
    """Reads, for one count, what each field of a batch still needs.

    A field that the rule cannot judge gives None in place of its need.
    """

    def __init__(
        self,
        connection: Connection,
        states: FieldStates,
        discarded: frozenset[ObservationId] = frozenset(),
        *,
        closed_too: bool = False,
    ) -> None:
        """Keep the connection, the reader of the states and what an act not yet in the file does.

        Args:
            connection: The connection to Annotation's own file.
            states: Judges the fields; its caches hold until a record arrives.
            discarded: The answers that the act discards, which count as given by nobody.
            closed_too: Whether a field that takes nobody gives a need of 0 people, with those who
                have nothing left to answer on it. The offer leaves such a field out.
        """
        self._connection = connection
        self._states = states
        self._discarded = discarded
        self._closed_too = closed_too
        # A field with no row takes the same people on every sequence, so the rule judges it once.
        self._without_row: dict[str, FieldJudgement | None] = {}

    def is_experts_check(self, batch: BatchId) -> bool:
        """Tell whether PACHA cut the batch for one expert, to measure the experts' error.

        Args:
            batch: A batch of either kind.

        Returns:
            True for an experts' check; False for any other review batch and an annotation batch.
        """
        found = self._connection.execute(_KIND, (str(batch),)).fetchone()
        return found is not None and bool(found[0])

    def of_annotators(self, batch: BatchId) -> Iterator[PeopleNeed | None]:
        """Read the fields that an annotation batch asks of its sequences.

        A sequence is answered once, so everyone who answered the field on any animal of it is out
        of the need.

        Args:
            batch: An annotation batch.

        Yields:
            The need of each open field on each sequence whose media open.
        """
        rows = self._connection.execute(_ROWS_OF_SEQUENCES, (str(batch),))
        for sequence, asked in groupby(rows, key=itemgetter(0)):
            fields = [
                (str(field), None if row is None else str(row), state)
                for _, field, row, state in asked
            ]
            yield from self._of_sequence(str(sequence), fields)

    def _of_sequence(
        self, sequence: str, asked: list[tuple[str, str | None, object]]
    ) -> Iterator[PeopleNeed | None]:
        answers = self._answers_on(sequence)
        # The rows that may still take people, with None for a field that has no row.
        readings = {
            row: None if row is None else self._read(row)
            for _, row, state in asked
            if row is None or self._may_be_open(state)
        }
        # People who all call a sequence blank leave its other fields without an answer, since a
        # blank has no animal to describe (D-277). A row whose answers a blank or a discard ended is
        # one of them. On any other sequence, a field without an answer takes as many people as the
        # rule asks of a field that nobody answered yet (D-269).
        empty = {
            row
            for row, reading in readings.items()
            if row is None or (reading is not None and _is_unanswered(reading))
        }
        spared = empty if empty and self._shows_no_animal(sequence) else frozenset()
        for field, row, _ in asked:
            if row in readings and row not in spared:
                yield self._annotators_on(field, row, readings[row], answers)
            elif self._closed_too:
                yield PeopleNeed(0, frozenset(given.author for given in answers))

    def _annotators_on(
        self, field: str, row: str | None, reading: FieldReading | None, answers: list[_Given]
    ) -> PeopleNeed | None:
        answered_by = frozenset(given.author for given in answers if given.field == field)
        if row is None:
            judged = self._judge_without_row(field)
            return None if judged is None else PeopleNeed(judged.more_annotators, answered_by)
        if reading is None:
            return None
        need = PeopleNeed(reading.judgement.more_annotators, answered_by)
        if not reading.waits_for_species:
            return need
        # The answers on an individual count together once the species is Final, so nobody has to
        # give again an answer that has no vote yet (UC-48 E9).
        return need.once_answers_count({g.author for g in answers if g.row == row and g.counts})

    def of_experts(self, batch: BatchId) -> Iterator[PeopleNeed | None]:
        """Read the doubtful fields that a review batch holds.

        An expert receives a doubtful field one animal at a time, so only an answer on that animal
        takes its author out of the need (UC-16 V4). Showing the answers on it does the same (UC-16
        E9). An animal that nobody doubted is not asked.

        Args:
            batch: A review batch.

        Yields:
            The need of each doubtful field on each animal that waits for an expert.
        """
        left = self._states.without(self._discarded)
        held = DoubtRows(self._connection).held_by(batch, left, until_arrival=True)
        sequences = identifier_list({each.doubt.sequence for each in held})
        opening = {
            str(value) for (value,) in self._connection.execute(_SEQUENCES_THAT_OPEN, (sequences,))
        }
        for each in held:
            if str(each.doubt.sequence) not in opening:
                continue
            if each.asks_an_expert or self._closed_too:
                yield self._experts_on(each)

    def _experts_on(self, doubted: RowInReview) -> PeopleNeed | None:
        # The rule needs nobody more on a Final row, so the row itself tells what it asks.
        more = doubted.answers_asked
        if not doubted.is_final:
            reading = self._read(str(doubted.identifier))
            if reading is None:
                return None
            more = reading.judgement.more_experts
        given = self._answers_on(str(doubted.doubt.sequence))
        row = str(doubted.identifier)
        authors = frozenset(each.author for each in given if each.row == row)
        return PeopleNeed(more, authors | self._who_showed(row))

    def _who_showed(self, row: str) -> frozenset[PersonId]:
        found = self._connection.execute(_WHO_SHOWED, (row,))
        return frozenset(PersonId(uuid.UUID(str(person))) for (person,) in found)

    def _may_be_open(self, state: object) -> bool:
        # The state is the one that the last judgement left, with the discarded answers in it.
        return state != FieldState.FINAL.value or bool(self._discarded)

    def _read(self, row: str) -> FieldReading | None:
        return self._states.reading(FieldOfASequenceId(uuid.UUID(row)), self._discarded)

    def _judge_without_row(self, field: str) -> FieldJudgement | None:
        if field not in self._without_row:
            identifier = ObservationFieldId(uuid.UUID(field))
            self._without_row[field] = self._states.unanswered(identifier)
        return self._without_row[field]

    def _shows_no_animal(self, sequence: str) -> bool:
        # One animal is enough to leave something to describe, and so is a type whose votes put
        # nothing ahead. A type without an answer in force shows nothing, as in ``is_complete``.
        types = self._connection.execute(_TYPES_OF_SEQUENCE, (sequence,)).fetchall()
        readings = [self._read(str(row)) for (row,) in types]
        answered = [each for each in readings if each is None or not _is_unanswered(each)]
        return bool(answered) and all(each is not None and each.blank_ahead for each in answered)

    def _answers_on(self, sequence: str) -> list[_Given]:
        rows = self._connection.execute(_ANSWERS_ON_SEQUENCE, (sequence, AnswerState.CURRENT.value))
        return [
            _Given(str(field), str(row), PersonId(uuid.UUID(str(author))), bool(counts))
            for field, row, answer, author, counts in rows
            if ObservationId(uuid.UUID(str(answer))) not in self._discarded
        ]


def _is_unanswered(reading: FieldReading) -> bool:
    return reading.judgement.state is FieldState.UNANNOTATED
