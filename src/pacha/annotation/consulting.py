"""The rules of Consult sequences, all of them pure (UC-52, D-1057).

They say which filters a partition carries, which sequences match, in which order they list and
how a line of the review queue reads. The reads that feed them live in
``pacha.annotation.consult_reads``, and the service composes the two.
"""

import datetime as dt
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import Final

from pacha.annotation.consult_reads import (
    GivenAnswer,
    MembershipRow,
    ProposalRow,
    QueueRow,
    SequenceField,
)
from pacha.annotation.distribution import readable
from pacha.annotation.domain import (
    confidence_band,
    difficulty_class,
    difficulty_of_sequence,
    night_class,
)
from pacha.shared_kernel.dtos import (
    AnswerLine,
    BatchHolding,
    DoubtedField,
    FieldStateLine,
    FieldView,
    HistoryEntry,
    NothingMatches,
    ProposalSummary,
    SequenceFilters,
)
from pacha.shared_kernel.enumerations import (
    AnswerState,
    FieldState,
    FileState,
    HistoryEvent,
    InferenceRunState,
    NoProposalsReason,
    PartitionKind,
    ReviewHolding,
    ReviewReason,
    SequenceOrder,
    SequenceWhere,
    StopReason,
)
from pacha.shared_kernel.identifiers import (
    BatchId,
    CameraId,
    CardId,
    DeploymentId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    StationId,
)
from pacha.shared_kernel.views import CoveringRun

SCOPE_ITSELF: Final = "scope"
"""What ``NothingMatches`` names when no filter, taken away alone, brings a sequence back."""

_UNSOUND: Final = frozenset({FileState.UNVERIFIED, FileState.UNREADABLE})
_NEVER_CARRIED: Final = ("code", "card", "batch")
_FILTER_NAMES: Final = (
    "camera",
    "day_or_night",
    "difficulty",
    "confidence_band",
    "individually_identified",
    "card",
    "batch",
    "code",
    "where",
    "answered_by",
)
"""The filters of a listing that the module judges, in the order that a narrowing tries them."""
_CARRIED_WHERE: Final = {
    PartitionKind.ANNOTATION_BATCHES: SequenceWhere.IN_NO_BATCH,
    PartitionKind.REVIEW_BATCHES: SequenceWhere.WITH_DOUBTFUL_FIELDS,
}


@dataclass(frozen=True, slots=True)
class MediumDescription:
    """One medium of a sequence as Media's view describes it.

    Attributes:
        medium: The medium.
        state: Where its file stands.
        is_night: Whether it was taken at night; None when its time is marked «hora no
            recuperable», so that it counts as neither day nor night (D-981).
        erase_reason: The coordinator's reason, for a file that «Borrar el archivo» erased.
    """

    medium: MediaId
    state: FileState
    is_night: bool | None
    erase_reason: str | None = None


@dataclass(frozen=True, slots=True)
class SequenceDescription:  # pylint: disable=too-many-instance-attributes  # One flat record.
    """What Consult sequences reads of one sequence outside Annotation's own file.

    Attributes:
        sequence: The sequence.
        code: Its code: the label of its card and its place in the card's camera order, such as
            ``EST03_R1-0415`` (UC-52 main.2).
        station: The station where the camera stood.
        camera: The camera.
        deployment: The deployment of the camera at that station.
        card: The card it came from.
        captured_at: When the camera fired.
        media: Its media in the camera's order.
        confidence: The model's confidence in it, or None while no model has run on it (D-500).
        imported_at: When its card was imported.
        imported_by: Who imported the card.
    """

    sequence: SequenceId
    code: str
    station: StationId
    camera: CameraId
    deployment: DeploymentId
    card: CardId
    captured_at: dt.datetime
    media: tuple[MediumDescription, ...]
    confidence: float | None
    imported_at: dt.datetime
    imported_by: PersonId


@dataclass(frozen=True, slots=True)
class Listed:  # pylint: disable=too-many-instance-attributes  # One flat record.
    """One sequence of a listing with the facts that the filters and the order read.

    Attributes:
        description: What Media and the Field register say of it.
        best_proposal: The proposal with the highest confidence, or None.
        field_states: The state of each observation field of the sequence.
        open_batch: The open annotation batch that holds it now, or None.
        batches: Every batch that holds or held it.
        doubtful_fields: The observation fields that wait in the review queue.
        answered_by: The people with a current answer that counts.
        individually_identified: Whether a track of it names an individual.
        answers_missing: How many more answers its fields that are not Final still need.
    """

    description: SequenceDescription
    best_proposal: ProposalSummary | None
    field_states: tuple[FieldStateLine, ...]
    open_batch: BatchId | None
    batches: frozenset[BatchId]
    doubtful_fields: frozenset[ObservationFieldId]
    answered_by: frozenset[PersonId]
    individually_identified: bool
    answers_missing: int


def uncarried_filters(filters: SequenceFilters, kind: PartitionKind) -> list[str]:
    """Name the filters of a listing that a partition of this kind cannot carry over.

    A partition carries the scope, the period and its own filters, which ``partition_filters``
    holds. It draws only sequences that no open annotation batch holds, so «in no batch» holds by
    itself for annotation batches, and a review partition starts from the doubtful fields of the
    review queue, so «with doubtful fields» holds by itself for review batches. A code, a card, a
    batch and who answered carry into neither (UC-52 V3.2).

    Example: a listing filtered by card and by who answered gives ``["card", "answered_by"]``.

    Args:
        filters: The filters of the listing.
        kind: Whether the partition makes annotation batches or review batches.

    Returns:
        The names of the filters that are set and not carried, in the order code, card, batch,
        where, answered_by.
    """
    named = {
        "code": filters.code is not None,
        "card": filters.card is not None,
        "batch": filters.batch is not None,
        "where": filters.where is not None and filters.where is not _CARRIED_WHERE[kind],
        "answered_by": filters.answered_by is not None,
    }
    return [name for name in (*_NEVER_CARRIED, "where", "answered_by") if named[name]]


def _in_batch(filters: SequenceFilters, listed: Listed) -> bool:
    return filters.batch in listed.batches


def _where(filters: SequenceFilters, listed: Listed) -> bool:
    wanted = filters.where
    held = {
        SequenceWhere.IN_OPEN_ANNOTATION_BATCH: listed.open_batch is not None,
        SequenceWhere.IN_NO_BATCH: listed.open_batch is None,
        SequenceWhere.WITH_DOUBTFUL_FIELDS: bool(listed.doubtful_fields),
        SequenceWhere.WITH_MEDIUM_UNVERIFIED: any(
            medium.state in _UNSOUND for medium in listed.description.media
        ),
    }
    return wanted is not None and held[wanted]


def _tests() -> dict[str, Callable[[SequenceFilters, Listed], bool]]:
    return {
        "camera": lambda f, s: f.partition_filters.camera == s.description.camera,
        "day_or_night": lambda f, s: (
            night_class(medium.is_night for medium in s.description.media)
            is f.partition_filters.day_or_night
        ),
        "difficulty": lambda f, s: (
            f.partition_filters.difficulty is not None
            and difficulty_of_sequence(
                (medium.is_night for medium in s.description.media), s.description.confidence
            )
            is difficulty_class(f.partition_filters.difficulty)
        ),
        "confidence_band": lambda f, s: (
            confidence_band(s.description.confidence) is f.partition_filters.confidence_band
        ),
        "individually_identified": lambda f, s: (
            s.individually_identified is f.partition_filters.individually_identified
        ),
        "card": lambda f, s: f.card == s.description.card,
        "batch": _in_batch,
        "code": lambda f, s: (
            f.code is not None and f.code.strip().casefold() == s.description.code.casefold()
        ),
        "where": _where,
        "answered_by": lambda f, s: f.answered_by in s.answered_by,
    }


def _is_set(filters: SequenceFilters, name: str) -> bool:
    inner = filters.partition_filters
    return {
        "camera": inner.camera,
        "day_or_night": inner.day_or_night,
        "difficulty": inner.difficulty,
        "confidence_band": inner.confidence_band,
        "individually_identified": inner.individually_identified,
        "card": filters.card,
        "batch": filters.batch,
        "code": filters.code,
        "where": filters.where,
        "answered_by": filters.answered_by,
    }[name] is not None


def set_filters(filters: SequenceFilters) -> list[str]:
    """Name the filters of a listing that the coordinator set, in the order a narrowing tries.

    Args:
        filters: The filters of the listing.

    Returns:
        The names, such as ``camera`` or ``answered_by``.
    """
    return [name for name in _FILTER_NAMES if _is_set(filters, name)]


def matches(filters: SequenceFilters, listed: Listed, *, without: str | None = None) -> bool:
    """Tell whether a sequence passes every filter of a listing, one of them perhaps left out.

    Args:
        filters: The filters of the listing.
        listed: The sequence with the facts the filters read.
        without: The name of one filter to ignore, or None to apply them all.

    Returns:
        True when the sequence passes each filter that is set.
    """
    tests = _tests()
    return all(tests[name](filters, listed) for name in set_filters(filters) if name != without)


def most_restrictive(candidates: Iterable[Listed], filters: SequenceFilters) -> NothingMatches:
    """Name the filter that leaves out the most sequences when nothing matches (UC-52 E1.1).

    Each filter is taken away alone, and the one whose absence brings back the most sequences
    wins; among equals the first in the order of ``set_filters`` wins, so every computer names
    the same one. When no filter alone brings a sequence back, the scope itself is empty.

    Example: a listing by card and by who answered finds nothing. The card holds 23 sequences and
    nobody has answered them, while the person answered 5 sequences of other cards. Taking away
    «answered_by» brings back 23 and taking away «card» brings back 5, so the result is
    «answered_by» and 23.

    Args:
        candidates: The sequences of the scope, before any filter.
        filters: The filters of the listing.

    Returns:
        The filter and how many sequences would match without it.
    """
    pool = list(candidates)
    best = NothingMatches(filter_leaving_out_most=SCOPE_ITSELF, matches_without_it=0)
    for name in set_filters(filters):
        count = sum(1 for listed in pool if matches(filters, listed, without=name))
        if count > best.matches_without_it:
            best = NothingMatches(filter_leaving_out_most=name, matches_without_it=count)
    return best


def narrowing_of_queue(*, without_reason: int, without_field: int) -> NothingMatches:
    """Name the narrowing of the review queue that leaves out the most fields (UC-52 E1.1).

    Dropping a narrowing that she did not give leaves the same empty result, so its count is 0
    and it never wins.

    Args:
        without_reason: How many waiting fields of the scope match when her reason is dropped.
        without_field: How many match when her field is dropped.

    Returns:
        ``reason`` or ``field`` with how many would match without it, the reason first among
        equals, or ``scope`` with 0 when neither narrowing brings a field back.
    """
    best = NothingMatches(filter_leaving_out_most=SCOPE_ITSELF, matches_without_it=0)
    for name, count in (("reason", without_reason), ("field", without_field)):
        if count > best.matches_without_it:
            best = NothingMatches(filter_leaving_out_most=name, matches_without_it=count)
    return best


def best_proposal(proposals: Iterable[ProposalSummary]) -> ProposalSummary | None:
    """Pick the proposal with the highest confidence, the same one on every computer.

    Args:
        proposals: The proposals on the fields of one sequence.

    Returns:
        The one with the highest confidence; among equals the one with the smaller model
        identifier, then the smaller value. None when the sequence has no proposal.
    """
    return min(proposals, key=lambda p: (-p.confidence, str(p.model), p.value), default=None)


def why_no_proposals(
    runs: Sequence[CoveringRun], *, a_run_follows_an_import: bool
) -> NoProposalsReason | None:
    """Say why the current model gave no proposal to a sequence that shows none (UC-52 V9, D-833).

    PACHA runs the models in use over every card right after its import. A sequence that no run
    listed came before that rule, or it waits for a current model when an import would start no
    run now. A sequence that only an earlier model ran over waits for the new current model, and a
    run of the current model that read the sequence gives no reason, since that model found
    nothing in it.

    Example: a new detector becomes current after the old one found nothing in a sequence, so the
    sequence reads ``WaitingForNewCurrentModel``.

    Args:
        runs: The runs with the usual settings that listed the sequence, the one that changed
            last at the end.
        a_run_follows_an_import: Whether an import made now starts a run.

    Returns:
        The reason, or None when a run of the current model covered the sequence.
    """
    current = [run for run in runs if run.ran_model_in_use]
    if not current:
        if not runs and a_run_follows_an_import:
            return NoProposalsReason.IMPORTED_BEFORE_AUTOMATIC_RUN
        return NoProposalsReason.WAITING_FOR_NEW_CURRENT_MODEL
    if any(run.covered for run in current):
        return None
    # A run that failed for another cause than a cancellation, and a finished run that could not
    # read the sequence, also left its work undone, so each reads as not finished (UC-33).
    every_run_failed = all(run.state is InferenceRunState.FAILED for run in current)
    if every_run_failed and current[-1].stop_reason is StopReason.CANCELLED:
        return NoProposalsReason.RUN_CANCELLED
    return NoProposalsReason.RUN_NOT_FINISHED


def merged_state(states: Collection[FieldState]) -> FieldState:
    """Give the state of an observation field that has one row for each animal.

    The field is Final when every row is Final, Unannotated when none has an answer, and Open
    otherwise (UC-52 main.2).

    Args:
        states: The state of each row, at least one.

    Returns:
        The state of the field.
    """
    if all(state is FieldState.FINAL for state in states):
        return FieldState.FINAL
    if all(state is FieldState.UNANNOTATED for state in states):
        return FieldState.UNANNOTATED
    return FieldState.OPEN


def _camera_order(listed: Listed) -> tuple[dt.datetime, str, str]:
    description = listed.description
    return description.captured_at, description.code, str(description.sequence)


def listing_in_order(order: SequenceOrder, listing: Sequence[Listed]) -> list[Listed]:
    """Sort a listing in the order the coordinator asked (UC-52 V4).

    Every order breaks its ties in the camera's order, so each computer lists the same sequence
    first. A sequence with no confidence comes last in the order by confidence, since no model
    has run on it.

    Args:
        order: Camera order, most recent first, lowest model confidence first or most answers
            missing first.
        listing: The matching sequences.

    Returns:
        The sequences in that order.
    """
    if order is SequenceOrder.MOST_RECENT_FIRST:
        return sorted(
            listing, key=lambda s: (-s.description.captured_at.timestamp(), _camera_order(s)[1:])
        )
    if order is SequenceOrder.MODEL_CONFIDENCE_LOWEST_FIRST:
        return sorted(
            listing,
            key=lambda s: (
                s.description.confidence is None,
                s.description.confidence or 0.0,
                _camera_order(s),
            ),
        )
    if order is SequenceOrder.MOST_ANSWERS_MISSING_FIRST:
        return sorted(listing, key=lambda s: (-s.answers_missing, _camera_order(s)))
    return sorted(listing, key=_camera_order)


def holding_of(*, needs_another_expert: bool, in_open_review_batch: bool) -> ReviewHolding:
    """Say where a doubtful field of the review queue waits.

    A field that an open review batch holds is being reviewed, whatever else it needs. One that
    needs another expert or a specialist waits on the coordinators' list (D-941).

    Args:
        needs_another_expert: Whether no expert who may answer it exists.
        in_open_review_batch: Whether an open review batch holds it.

    Returns:
        Held by an open review batch, needs another expert, or waiting outside a batch.
    """
    if in_open_review_batch:
        return ReviewHolding.HELD_BY_OPEN_REVIEW_BATCH
    if needs_another_expert:
        return ReviewHolding.NEEDS_ANOTHER_EXPERT
    return ReviewHolding.WAITING_OUTSIDE_BATCH


def answer_text(answer: GivenAnswer, names: dict[FieldValueId, str]) -> str:
    """Write what an answer says: its values, its number or its kind.

    Args:
        answer: The answer.
        names: The original wording of each value's name.

    Returns:
        The names of its values joined by commas, its number, or «not visible» or «unknown».
    """
    if answer.values:
        return ", ".join(names[value] for value in answer.values)
    if answer.number is not None:
        return f"{answer.number:g}"
    return answer.kind.value


def proposal_summaries(
    rows: Iterable[ProposalRow], names: dict[FieldValueId, str]
) -> list[ProposalSummary]:
    """Turn the proposals of models into what a line and a view show, the surest first.

    A proposal that names a value shows the value's name, and one that names only the model's own
    category shows that category. A proposal with no probability shows 0.

    Args:
        rows: The proposals.
        names: The original wording of each value's name.

    Returns:
        The summaries, in the order of confidence, highest first.
    """
    summaries = [
        ProposalSummary(
            model=ModelId(row.model),
            value=names[row.value] if row.value is not None else (row.category or ""),
            confidence=row.confidence or 0.0,
        )
        for row in rows
    ]
    return sorted(summaries, key=lambda p: (-p.confidence, str(p.model), p.value))


def listed_from(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The facts of one sequence come from five reads.
    description: SequenceDescription,
    *,
    fields: Sequence[SequenceField],
    proposals: Sequence[ProposalSummary],
    memberships: Sequence[MembershipRow],
    queue: Sequence[QueueRow],
    answers: Sequence[GivenAnswer],
    identified: bool,
) -> Listed:
    """Gather what a listing reads of one sequence from the reads of its own file.

    Args:
        description: What Media and the Field register say of it.
        fields: The rows of its fields.
        proposals: The proposals on it.
        memberships: Its memberships in annotation batches, oldest first.
        queue: The entries that wait in the review queue on its fields.
        answers: The answers on it.
        identified: Whether a track of it names an individual.

    Returns:
        The sequence with its states, its best proposal, its batches and its doubtful fields.
    """
    by_field: dict[ObservationFieldId, list[FieldState]] = {}
    for row in fields:
        by_field.setdefault(row.field, []).append(row.state)
    holding = next((m.batch for m in memberships if m.held and m.open_batch), None)
    return Listed(
        description=description,
        best_proposal=best_proposal(proposals),
        field_states=tuple(
            FieldStateLine(field=field, state=merged_state(states))
            for field, states in sorted(by_field.items(), key=lambda item: str(item[0]))
        ),
        open_batch=holding,
        batches=frozenset(m.batch for m in memberships),
        doubtful_fields=frozenset(entry.field for entry in queue),
        answered_by=frozenset(
            a.author for a in answers if a.counted and a.state is AnswerState.CURRENT
        ),
        individually_identified=identified,
        answers_missing=sum(
            row.still_needed for row in fields if row.state is not FieldState.FINAL
        ),
    )


def answers_agree(counted: Sequence[GivenAnswer]) -> bool | None:
    """Tell whether the answers that count on a field say the same.

    Args:
        counted: The answers that count.

    Returns:
        True when they all say the same, False when two differ, and None while fewer than two
        answers exist, since one answer agrees with nobody.
    """
    if len(counted) < 2:  # noqa: PLR2004  # One answer agrees with nobody.
        return None
    kinds = {(a.values, a.number, a.kind) for a in counted}
    return len(kinds) == 1


def field_view(  # noqa: PLR0913  # pylint: disable=too-many-arguments,too-many-locals  # A field's view reads these facts.
    field: ObservationFieldId,
    rows: Sequence[SequenceField],
    answers: Sequence[GivenAnswer],
    reasons: Iterable[ReviewReason],
    names: dict[FieldValueId, str],
    *,
    restricted: bool,
    reader_is_expert: bool,
    still_to_answer: bool,
    coordinator: PersonId,
) -> FieldView:
    """Show a field of a sequence to a coordinator, hiding who answered when the rules say so.

    The field shows its state, how many answers count and why it is doubtful. Two cases hide the
    answers until she shows them on purpose, one field at a time (UC-52 step 4). When she also
    holds the expert role, a field not yet Final shows neither who answered nor whether the answers
    agree, since she would review it blind (D-744). When she still has to answer the sequence in a
    batch she holds, the field shows whether the answers agree and not who gave them (D-1018).

    Args:
        field: The observation field.
        rows: Its rows in the sequence, one for each animal for a field answered per animal.
        answers: The answers on those rows, current and superseded.
        reasons: The reasons of its waiting entries in the review queue.
        names: The original wording of each value's name.
        restricted: Whether the field is kept from some members (D-955).
        reader_is_expert: Whether the coordinator also holds the expert role.
        still_to_answer: Whether the sequence is still hers to answer in a batch she holds.
        coordinator: The coordinator who reads.

    Returns:
        The view of the field.
    """
    state = merged_state([row.state for row in rows])
    final = state is FieldState.FINAL
    shown = any(coordinator in row.shown_by for row in rows)
    open_to_her = readable(
        own=False,
        final=final,
        shown_by_her=shown,
        is_expert=reader_is_expert,
        still_to_answer=still_to_answer,
    )
    current = [a for a in answers if a.state is AnswerState.CURRENT]
    counted = [a for a in current if a.counted]
    blind_expert = reader_is_expert and not (final or shown)
    return FieldView(
        field=field,
        fields_of_a_sequence=frozenset(row.row for row in rows),
        state=state,
        answer_count=len(counted),
        answers_agree=None if blind_expert else answers_agree(counted),
        answers=(
            tuple(
                AnswerLine(
                    author=a.author,
                    value=answer_text(a, names),
                    arrived_at=a.arrived_at or a.written_at,
                    counted=a.counted,
                    not_counted_reason=a.not_counted_reason,
                    not_blind=a.not_blind,
                )
                for a in current
            )
            if open_to_her
            else None
        ),
        reasons=tuple(dict.fromkeys(reasons)),
        restricted=restricted,
    )


def field_views(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # A sequence's fields read these facts.
    rows: Sequence[SequenceField],
    answers: Sequence[GivenAnswer],
    queue: Sequence[QueueRow],
    names: dict[FieldValueId, str],
    restricted: dict[ObservationFieldId, bool],
    *,
    reader_is_expert: bool,
    still_to_answer: bool,
    coordinator: PersonId,
) -> tuple[FieldView, ...]:
    """Show each observation field of a sequence to a coordinator, in the order of the fields.

    Args:
        rows: The rows of the sequence's fields.
        answers: The answers on the sequence.
        queue: The entries that wait in the review queue on the sequence's fields.
        names: The original wording of each value's name.
        restricted: Whether each observation field is kept from some members (D-955); a field
            that is absent is not.
        reader_is_expert: Whether the coordinator also holds the expert role.
        still_to_answer: Whether the sequence is still hers to answer in a batch she holds.
        coordinator: The coordinator who reads.

    Returns:
        One view for each observation field that has a row.
    """
    return tuple(
        field_view(
            field,
            [row for row in rows if row.field == field],
            [answer for answer in answers if answer.field == field],
            [entry.reason for entry in queue if entry.field == field],
            names,
            restricted=restricted.get(field, False),
            reader_is_expert=reader_is_expert,
            still_to_answer=still_to_answer,
            coordinator=coordinator,
        )
        for field in sorted({row.field for row in rows}, key=str)
    )


def fields_with_authors(views: Iterable[FieldView]) -> frozenset[ObservationFieldId]:
    """Name the observation fields whose answers a coordinator reads with their authors.

    ``field_view`` shows the answer lines of a field exactly where D-744 and D-1018 let her read
    who answered, so the history reads the same result and never reaches a different one.

    Args:
        views: The views of the fields of one sequence, as she reads them.

    Returns:
        The fields whose view shows their answers.
    """
    return frozenset(view.field for view in views if view.answers is not None)


def holdings_of(memberships: Sequence[MembershipRow]) -> tuple[BatchHolding, ...]:
    """List each batch that held a sequence, with whether it holds it now, oldest first.

    Args:
        memberships: The memberships of the sequence, oldest first.

    Returns:
        One entry for each batch.
    """
    holds: dict[BatchId, bool] = {}
    for membership in memberships:
        holds[membership.batch] = holds.get(membership.batch, False) or membership.held
    return tuple(BatchHolding(batch=batch, holds_now=held) for batch, held in holds.items())


def doubts_of(queue: Sequence[QueueRow]) -> tuple[DoubtedField, ...]:
    """List the doubtful fields of a sequence with the reason of each, the oldest first.

    Args:
        queue: The entries that wait on its fields, oldest first.

    Returns:
        One entry for each waiting entry.
    """
    return tuple(DoubtedField(field=entry.field, reason=entry.reason) for entry in queue)


_EVENT_ORDER: Final = {event: place for place, event in enumerate(HistoryEvent)}


def history_of(
    description: SequenceDescription,
    memberships: Sequence[MembershipRow],
    answers: Sequence[GivenAnswer],
    proposals: Sequence[ProposalRow],
    authors_shown: Collection[ObservationFieldId],
) -> tuple[HistoryEntry, ...]:
    """Tell what happened to a sequence, from the camera to the last answer (UC-52 step 4).

    The history holds the camera's shot, the import of its card, each run of a model on it, each
    entry into a batch, each answer that arrived with the reason it does not count when it does not,
    and each time an annotator opened the experts' reply to her doubt (D-717). Two events at one
    instant keep the order in which the events are listed. An answer or a reply on a field that
    she may not read with its authors keeps its time and its batch and leaves its person empty,
    since the name would give away what the field view hides (D-744, D-1018).

    Args:
        description: What Media says of the sequence.
        memberships: Its memberships in batches.
        answers: The answers on it.
        proposals: The proposals on it.
        authors_shown: The observation fields whose answers she reads with their authors.

    Returns:
        The events, oldest first.
    """
    events = [
        HistoryEntry(
            event=HistoryEvent.CAMERA_TOOK_IT,
            at=description.captured_at,
            batch=None,
            person=None,
            not_counted_reason=None,
        ),
        HistoryEntry(
            event=HistoryEvent.CARD_IMPORTED,
            at=description.imported_at,
            batch=None,
            person=description.imported_by,
            not_counted_reason=None,
        ),
    ]
    first_of_run: dict[InferenceRunId, dt.datetime] = {}
    for proposal in proposals:
        first_of_run[proposal.run] = min(proposal.at, first_of_run.get(proposal.run, proposal.at))
    events += [
        HistoryEntry(
            event=HistoryEvent.MODEL_RAN, at=at, batch=None, person=None, not_counted_reason=None
        )
        for at in first_of_run.values()
    ]
    events += [
        HistoryEntry(
            event=HistoryEvent.ENTERED_BATCH,
            at=m.started_at,
            batch=m.batch,
            person=None,
            not_counted_reason=None,
        )
        for m in memberships
    ]
    for answer in answers:
        person = answer.author if answer.field in authors_shown else None
        if answer.arrived_at is not None:
            events.append(
                HistoryEntry(
                    event=HistoryEvent.ANSWER_ARRIVED,
                    at=answer.arrived_at,
                    batch=answer.batch,
                    person=person,
                    not_counted_reason=None if answer.counted else answer.not_counted_reason,
                )
            )
        if answer.reply_opened_at is not None:
            events.append(
                HistoryEntry(
                    event=HistoryEvent.ANNOTATOR_OPENED_REPLY,
                    at=answer.reply_opened_at,
                    batch=answer.batch,
                    person=person,
                    not_counted_reason=None,
                )
            )
    return tuple(sorted(events, key=lambda e: (e.at, _EVENT_ORDER[e.event])))
