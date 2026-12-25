"""The rules of the review screen, which read no file: who is left a field, in which order.

An expert or a specialist answers the doubtful fields of her review batch and the fields that
another expert escalated to her (UC-16). The rules here pick the field that waits for her, order
the fields of her work, say whether her answer is locked and put the vote's standing into words
for the screen. The service reads the rows from Annotation's own file and passes them in, so each
rule is a plain function that a test calls with plain values (C9 of D-1066).
"""

import datetime as dt
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.annotation.answering import COUNT_ABOVE_TRACKS
from pacha.annotation.consensus.demand import Mix
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    Direction,
    FieldState,
    ReviewReason,
    Role,
    Severity,
    TaxonRank,
    WaitsFor,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    InferenceRunId,
    MediaId,
    MessageId,
    ModelId,
    ObservationFieldId,
    ObservationId,
    PersonId,
    SequenceId,
    TrackId,
)

# The review's rows feed the judge, through the completion of emptied assignments, so the judge's
# module is imported for the type alone, which keeps the two out of a cycle.
if TYPE_CHECKING:
    from pacha.annotation.consensus.field_states import FieldReading

COUNT_OF_ZERO: Final = "an animal with a count of zero"
"""The name of the consistency rule that an answer of zero animals breaks (UC-16 E5.1)."""

_MAY_ESCALATE: Final = frozenset({Role.EXPERT})
"""The role that may escalate a field: a specialist never escalates (UC-16 V13)."""


@dataclass(frozen=True, slots=True)
class HeldRow:  # pylint: disable=too-many-instance-attributes  # One row of the review screen.
    """One row of a field that an open assignment of the person holds, and what she did with it.

    A field answered per animal has one row for each animal. A review batch holds a doubt on a
    sequence and a field, so it holds every row of that field (UC-16 V4).

    Attributes:
        field: The row's identifier.
        sequence: Its sequence.
        assignment: The open assignment that holds it.
        batch: The review batch of that assignment; None for a field escalated to her by name.
        lead: How far the leading value leads, so a small lead means a doubtful field (D-691).
        escalated: Whether an escalation holds it, which comes before a review batch's fields.
        waiting: Whether a queue entry of the row still waits for an answer.
        answered: Whether she answered it, and no coordinator discarded the answer.
        flagged: Whether she flagged it, by a flagged answer or by the doubt of a queue entry.
        shown: Whether she showed the field's answers as a coordinator (UC-16 E9, D-744).
        in_repair: Whether a medium of its sequence is unreadable now, so nobody answers it until
            the coordinator restores the file (UC-16 E1.2, D-301).
        returned_at: When its sequence left repair after her assignment was issued, or None when
            it did not (UC-16 E1.2).
    """

    field: FieldOfASequenceId
    sequence: SequenceId
    assignment: AssignmentId
    batch: BatchId | None
    lead: float
    escalated: bool
    waiting: bool
    answered: bool
    flagged: bool
    shown: bool
    in_repair: bool = False
    returned_at: dt.datetime | None = None


@dataclass(frozen=True, slots=True)
class ProposalRow:
    """One proposal that a model made on a row of a field, as the file keeps it.

    Attributes:
        model: The model that made it.
        value: The value it proposed, by the text of the value's identifier.
        probability: How sure the model was, from 0 to 1.
        run: The inference run that made it.
    """

    model: ModelId
    value: str
    probability: float
    run: InferenceRunId


@dataclass(frozen=True, slots=True)
class MessageRow:  # pylint: disable=too-many-instance-attributes  # One row of the file.
    """One message of a row's conversation, as the file keeps it.

    Attributes:
        message: The message's identifier.
        author: Who wrote it.
        role: The role she held when she wrote it.
        written_at: When she wrote it.
        text: Its words, or None when it has none.
        erased: Whether a coordinator erased its words.
        addressed_to: The person it is addressed to, or None for a message open to everyone.
        points_to: The medium it points to, or None.
        instant: The moment of that medium it points to, or None.
    """

    message: MessageId
    author: PersonId
    role: Role
    written_at: dt.datetime
    text: str | None
    erased: bool
    addressed_to: PersonId | None
    points_to: MediaId | None
    instant: dt.timedelta | None


def is_only_expert_among(person: PersonId, experts: Collection[PersonId]) -> bool:
    """Tell whether a person is the only active expert, who also answers the fields she showed.

    A field whose answers an expert showed as a coordinator goes to another expert. While the
    organisation has nobody else, PACHA offers her that field marked not blind (UC-16 E9, D-744,
    D-782). A specialist is no other expert, and an expert who showed the field too is one (D-787).
    When the only active expert is somebody else, the field is work of that expert.

    Args:
        person: The person, who may hold a review batch as a specialist alone.
        experts: The active people who hold the expert role in force, and no specialist.

    Returns:
        True when she is one of the experts and the organisation has no other.
    """
    return set(experts) == {person}


def left_for_her(
    rows: Iterable[HeldRow],
    *,
    holds_here: Callable[[SequenceId], bool] | None,
    is_only_expert: bool,
) -> list[HeldRow]:
    """Keep the rows that still wait for her answer.

    A row she answered or flagged waits for another expert (UC-16 E2). So does a row whose answers
    she showed as a coordinator, unless she is the only active expert (UC-16 E9, D-744). A row
    whose sequence is in repair has no work left until its media open again (UC-16 E1.2, D-301).

    Args:
        rows: The rows that her open assignments hold.
        holds_here: Tells whether this computer holds the media of a sequence, or None to ignore
            where the media are. She works offline on the fields whose media are here (UC-16 E4).
        is_only_expert: Whether she is the only active expert, as ``is_only_expert_among`` tells.

    Returns:
        The rows in the order that the file gave them.
    """
    return [
        row
        for row in still_waiting(rows, is_only_expert=is_only_expert)
        if not row.in_repair and (holds_here is None or holds_here(row.sequence))
    ]


def still_waiting(rows: Iterable[HeldRow], *, is_only_expert: bool) -> list[HeldRow]:
    """Keep the rows of an assignment whose field still waits for an answer of its holder.

    A field whose sequence is in repair counts, since it returns to her batch once its media open
    again (UC-16 E1.2). The fields that keep a batch open after a change of the rule are those
    that still wait (UC-16 V14.1, D-731). The replacement of a person on an escalation reads these
    rows too (UC-19 E10.1).

    Args:
        rows: The rows that the assignment holds.
        is_only_expert: Whether the holder is the only active expert, who also answers a field
            whose answers she showed as a coordinator (UC-16 E9, D-782).

    Returns:
        The rows in the order that the file gave them.
    """
    return [
        row
        for row in rows
        if row.waiting and not (row.answered or row.flagged) and (is_only_expert or not row.shown)
    ]


def anything_left(rows: Iterable[HeldRow], *, is_only_expert: bool) -> bool:
    """Tell whether an assignment still has a field for its holder to answer.

    Args:
        rows: The rows that the assignment holds.
        is_only_expert: Whether the holder is the only active expert, as in ``still_waiting``.

    Returns:
        True when a row still waits for her.
    """
    return bool(still_waiting(rows, is_only_expert=is_only_expert))


def next_in_order(
    rows: Iterable[HeldRow],
    *,
    set_aside: Sequence[FieldOfASequenceId],
    left_open: Mapping[FieldOfASequenceId, dt.datetime],
) -> list[HeldRow]:
    """Order the rows that wait for her, the one to show first at the head.

    The rows come in four groups:

    1. The field that was open on her screen when her session ended comes first, so she goes on
       where she stopped (UC-16 E3.1).
    2. The fields without work of hers follow: the escalated ones, then the least certain, which
       is the smallest lead (UC-16 main.1).
    3. The fields she set aside come next, in the order she set them aside (UC-16 V5.2).
    4. A field whose sequence came back from repair during her assignment comes last, in the order
       it came back, whether or not she kept work on it, so a field she set aside after the repair
       comes before it (UC-16 E1.2). Once she has changed it after its return, it was open on her
       screen and belongs to the first group.

    Rows that tie on all of it order by their identifiers, so every read gives the same order.

    Example: fields at leads 0.9 and 0.4, the 0.4 one set aside, come as 0.9, 0.4. A field at lead
    0.95 that she left open comes before both, and one at lead 0.1 that came back from repair
    comes after both.

    Args:
        rows: The rows that wait for her.
        set_aside: The fields she set aside, in the order she set them aside.
        left_open: When she last changed each field that she left open, the latest first.

    Returns:
        The rows, the next one first.
    """
    held = list(rows)
    place = {field: position for position, field in enumerate(set_aside)}
    opened = [
        row
        for field, changed_at in left_open.items()
        for row in held
        if row.field == field and (row.returned_at is None or row.returned_at <= changed_at)
    ]
    # Each row belongs to one group, so a row that came back leaves the middle groups even when
    # she set its field aside, and appears once, at the end (UC-16 E1.2).
    resting = [row for row in held if row not in opened]
    others = sorted(
        (row for row in resting if row.returned_at is None),
        key=lambda row: (
            row.field in place,
            place.get(row.field, 0),
            not row.escalated,
            row.lead,
            str(row.sequence),
            str(row.field),
        ),
    )
    returned = sorted(
        ((row.returned_at, row) for row in resting if row.returned_at is not None),
        key=lambda pair: (pair[0], str(pair[1].field)),
    )
    return [*opened, *others, *(row for _, row in returned)]


def in_batch_order(
    rows: Iterable[HeldRow], taken: Mapping[SequenceId, dt.datetime]
) -> list[HeldRow]:
    """Order the rows of one assignment as the review batch lists them, whatever she answered.

    The place of a field in its batch never changes, so «13th of 62» stays «13th of 62» while she
    answers other fields. Escalated fields come first, then the rows in the camera's order, the
    moment their sequences were taken (UC-16 main.2).

    Args:
        rows: The rows of one assignment.
        taken: When each row's sequence was taken.

    Returns:
        The rows in the batch's own order.
    """
    return sorted(
        rows,
        key=lambda row: (not row.escalated, taken[row.sequence], str(row.sequence), str(row.field)),
    )


def position_of(
    rows: Iterable[HeldRow], field: FieldOfASequenceId, taken: Mapping[SequenceId, dt.datetime]
) -> dtos.BatchPosition:
    """Give the place of a field among the fields that its assignment holds.

    Args:
        rows: The rows of the assignment that holds the field, field included.
        field: The row.
        taken: When each row's sequence was taken.

    Returns:
        Its place, such as the 7th of 62.

    Raises:
        ValueError: When the rows do not hold the field.
    """
    ordered = in_batch_order(rows, taken)
    for place, row in enumerate(ordered, start=1):
        if row.field == field:
            return dtos.BatchPosition(position=place, total=len(ordered))
    message = f"field {field} is not among the fields of its assignment"
    raise ValueError(message)


def neighbour(
    rows: Iterable[HeldRow],
    field: FieldOfASequenceId,
    direction: Direction,
    taken: Mapping[SequenceId, dt.datetime],
) -> HeldRow | None:
    """Find the row before or after a field in the batch's own order (UC-16 V11.1).

    Args:
        rows: The rows of the assignment that holds the field, field included.
        field: The row to start from.
        direction: Whether to look at the previous row or the next one.
        taken: When each row's sequence was taken.

    Returns:
        The neighbour, or None when the field is the first and she asks for the previous one, or
        the last and she asks for the next one.

    Raises:
        ValueError: When the rows do not hold the field.
    """
    ordered = in_batch_order(rows, taken)
    places = [row.field for row in ordered]
    if field not in places:
        message = f"field {field} is not among the fields of its assignment"
        raise ValueError(message)
    target = places.index(field) + (1 if direction is Direction.NEXT else -1)
    return ordered[target] if 0 <= target < len(ordered) else None


def answer_lock(*, locked: bool, state: FieldState, roles: frozenset[Role]) -> dtos.AnswerLock:
    """Say whether her answer is locked and what she may still do (UC-16 V12).

    A person who locked her answer saw the earlier answers, so changing it would count their
    evidence twice (D-737). She may comment on it. She may escalate while the field is not Final,
    and only as an expert.

    Args:
        locked: Whether an answer of hers on the field is locked.
        state: The field's state.
        roles: The roles she holds in force.

    Returns:
        The lock.
    """
    return dtos.AnswerLock(
        locked=locked,
        may_add_comment=locked,
        may_escalate=state is not FieldState.FINAL and bool(roles & _MAY_ESCALATE),
    )


def answer_mixes(mixes: Iterable[Mix]) -> tuple[dtos.AnswerMix, ...]:
    """Turn the rule's mixes of further agreeing answers into what the screen shows.

    Args:
        mixes: The mixes that each make the field Final.

    Returns:
        The same mixes, as data of the local API, the one with the fewest experts first.
    """
    return tuple(
        dtos.AnswerMix(experts_or_specialists=mix.experts, annotators=mix.annotators)
        for mix in sorted(mixes, key=lambda each: (each.experts, each.annotators))
    )


def rule_standing(reading: "FieldReading") -> dtos.RuleStanding:
    """Put the vote's standing into the data that names the rule in plain words (UC-16 main.4).

    The screen says how far the leading value is ahead, which is the gap between its points and
    the next value's, and the lead that the rule asks (D-691). The points are in millionths.

    Args:
        reading: The reading of the field, whose judgement holds each option's points, and the
            lead that the rule asks.

    Returns:
        The options, the leading one first, the lead the rule asks and the people who agree on the
        leader.
    """
    options = tuple(
        dtos.OptionStanding(value=vote.option, points=vote.points, agreeing_people=vote.people)
        for vote in reading.judgement.options
    )
    return dtos.RuleStanding(
        options=options,
        retirement_threshold=reading.target,
        agreeing_people=options[0].agreeing_people if options else 0,
    )


def waits_for(*, held_by_holder: bool, needs_another_expert: bool) -> WaitsFor:
    """Say what an escalated field waits for, which the screen shows after she escalates it.

    Args:
        held_by_holder: Whether the person she named still holds the field through the
            escalation.
        needs_another_expert: Whether the field waits on the coordinators' list «necesita otro
            experto o un especialista» (UC-16 V13, D-941).

    Returns:
        The person named, the coordinators' list or the next review batch.
    """
    if held_by_holder:
        return WaitsFor.NAMED_PERSON
    return WaitsFor.COORDINATORS_LIST if needs_another_expert else WaitsFor.NEXT_REVIEW_BATCH


@dataclass(frozen=True, slots=True)
class FieldFacts:
    """What the file keeps of one row of a field, which the review screen reads.

    Attributes:
        sequence: Its sequence.
        observation_field: The observation field behind it.
        track: The track it covers, or None for a field of the whole sequence.
        state: Its state, which the consensus rule derived.
        waiting: Whether a queue entry of the row still waits for an answer.
        needs_another_expert: Whether it waits on the coordinators' list «necesita otro experto
            o un especialista» (D-941).
    """

    sequence: SequenceId
    observation_field: ObservationFieldId
    track: TrackId | None
    state: FieldState
    waiting: bool
    needs_another_expert: bool


@dataclass(frozen=True, slots=True)
class AnswerRow:  # pylint: disable=too-many-instance-attributes  # One row of the file.
    """One current answer on a row of a field, as the file keeps it.

    Attributes:
        answer: The answer's identifier.
        author: Who answered.
        role: The role she held when the answer arrived, or None when none was set.
        kind: A value, not visible or unknown.
        comment: Her comment, or None.
        flagged: Whether a doubt flags the answer.
        not_blind: Whether she answered after she showed the field's answers (D-744).
        counted: Whether the answer counts, since its arrival check passed.
        number: The number of a number field, or None.
        values: The values she chose in a list field, sorted.
    """

    answer: ObservationId
    author: PersonId
    role: Role | None
    kind: AnswerKind
    comment: str | None
    flagged: bool
    not_blind: bool
    counted: bool
    number: float | None
    values: tuple[str, ...]


def broken_rules(
    answer: dtos.Answer, *, part: ObservationFieldId, animals: int
) -> list[dtos.BrokenRule]:
    """List the consistency rules that an answer breaks on a field, the errors first (UC-16 E5).

    A count of zero names an animal that is not there, which blocks the save. A count above the
    animals that the detector and the people drew on the sequence asks for a second look, and
    saving again keeps it (D-305).

    Example: a sequence with one track and an answer of «little red brocket» with a count of 2
    gives one warning, and a count of 0 gives one error.

    Args:
        answer: Her answer, before she saves it.
        part: The observation field of the answer, which the rule names.
        animals: The tracks of the sequence whose kind is animal.

    Returns:
        The rules broken, none for an answer that is no value or gives no count.
    """
    if answer.kind is not AnswerKind.VALUE or answer.count is None:
        return []
    if answer.count == 0:
        return [dtos.BrokenRule(rule=COUNT_OF_ZERO, part=part, severity=Severity.ERROR)]
    if answer.count > animals:
        return [dtos.BrokenRule(rule=COUNT_ABOVE_TRACKS, part=part, severity=Severity.WARNING)]
    return []


def answer_view(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # Each part comes from another read.
    row: AnswerRow,
    *,
    author: str,
    tracks: tuple[dtos.TrackSummary, ...],
    doubt_text: str | None,
    points: int | None,
    count: int | None,
    rank: TaxonRank | None = None,
) -> dtos.AnswerView:
    """Give an answer as the screen shows it after she has answered (UC-16 main.4).

    The answer's value is the text of the values she chose, the identifiers of a list field's
    values joined by a comma. An answer that kept no role shows as an annotator's.

    Args:
        row: The answer as the file keeps it.
        author: The display name of its author.
        tracks: The tracks she drew or fixed, with her boxes.
        doubt_text: The words of the doubt that flags the answer, or the ready doubt with which
            PACHA sent the finer ranks of a coarser answer to the experts (UC-02 V3), or None.
        points: What the answer adds to the vote, or None when it gives no vote.
        count: The number she answered in a number field, or None.
        rank: The taxon rank of the species she chose, or None for any other answer.

    Returns:
        The view.
    """
    return dtos.AnswerView(
        author=author,
        author_role=row.role if row.role is not None else Role.ANNOTATOR,
        kind=row.kind,
        value=",".join(row.values) or None,
        rank=rank,
        count=count,
        comment=row.comment,
        tracks=tracks,
        flagged=row.flagged,
        doubt=dtos.Doubt(reason=ReviewReason.FLAG, text=doubt_text)
        if row.flagged or doubt_text is not None
        else None,
        counted_as_vote=points is not None,
        points=points,
        not_blind=row.not_blind,
    )


def end_of_limit(issued_at: dt.datetime, limit: dt.timedelta | None) -> dt.datetime | None:
    """Give the instant at which an assignment's time limit ends.

    Args:
        issued_at: When the assignment was issued.
        limit: The time that the issuer gave its holder, or None for no limit (D-270).

    Returns:
        The instant, or None when no limit was given.
    """
    return None if limit is None else issued_at + limit


def deadline_of(issued_at: dt.datetime, limit: dt.timedelta | None) -> dt.date | None:
    """Give the date on which an assignment's time limit ends.

    Args:
        issued_at: When the assignment was issued.
        limit: The time that the issuer gave its holder, or None for no limit (D-270).

    Returns:
        The date of the instant at which the limit ends, or None when no limit was given.
    """
    end = end_of_limit(issued_at, limit)
    return None if end is None else end.date()
