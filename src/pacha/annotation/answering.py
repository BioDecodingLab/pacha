"""The rules that shape what the annotation screen shows of one assignment (UC-02).

The service reads the rows of Annotation's own file and hands them to these functions, which
decide the order of the sequences left and of the fields she answers, the counts at the end of a
batch, the consistency rules that an answer breaks, who reads a comment and the notice of a closed
assignment. Each function is pure, so a unit test checks it without a file.
"""

import datetime as dt
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from pacha.shared_kernel.dtos import (
    AnswerCounts,
    LocalisedText,
    RaisedCount,
    RuleViolation,
    SequenceAnswer,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FieldReaders,
    NoticeKind,
    Role,
    ViolationSeverity,
)
from pacha.shared_kernel.field_reading import may_answer
from pacha.shared_kernel.identifiers import ObservationFieldId, SequenceId, TrackId
from pacha.shared_kernel.values import MultilingualText

MISSING_FIELD: Final = "asked field without an answer"
"""The rule that each field the batch asks takes a value, not visible or a flag (UC-02 E8)."""

COUNT_ABOVE_TRACKS: Final = "count above its tracks"
"""The rule that a count above the tracks of its species asks for a second look (UC-02 E5)."""

SPECIES_COLUMN: Final = "scientificName"
"""The Camtrap DP column of the field that holds the species (D-083)."""

COUNT_COLUMN: Final = "count"
"""The Camtrap DP column of the number field that holds the count (D-083)."""

# A comment on an answer is read by the coordinators and, once they answered, by the experts and
# specialists; no other annotator reads it (UC-02 V20.2, D-744). A field kept to the coordinators
# narrows its comment to them, as it narrows the field itself (D-955).
_COMMENT_READERS: Final = {
    FieldReaders.EVERY_MEMBER: (Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST),
    FieldReaders.COORDINATORS_ONLY: (Role.COORDINATOR,),
    FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS: (
        Role.COORDINATOR,
        Role.EXPERT,
        Role.SPECIALIST,
    ),
}

# The notice of a closed assignment follows its state; Issued and Being worked have none of their
# own (UC-02 E4, E9, E13, V19).
_NOTICE_OF_STATE: Final = {
    AssignmentState.COMPLETE: NoticeKind.COMPLETED,
    AssignmentState.REASSIGNED: NoticeKind.REPLACED,
    AssignmentState.HANDED_BACK: NoticeKind.HANDED_BACK_ELSEWHERE,
    AssignmentState.CANCELLED: NoticeKind.ASSIGNMENT_CANCELLED,
}


@dataclass(frozen=True, slots=True)
class OwnStanding:
    """What Annotation's own file says of one sequence for the annotator who holds its batch.

    Attributes:
        answered: Whether she has a Current answer on it that a coordinator did not discard
            (D-521).
        complete: Whether every field the batch asks of it is Final or spared by a Final blank
            (``is_complete``, UC-02 main.1, D-277).
        flagged: Whether one of her Current answers on it carries a flag (UC-02 V4).
        blank: Whether she says that it shows nothing: she saved a blank last (UC-02 main.3), or a
            removal ended every track of it (UC-02 V7.4).
        in_repair: Whether a medium of the sequence is unreadable now, so nobody answers it
            (UC-02 E1.2, D-301).
        last_returned_at: When its last repair ended, or None when it never left repair.
    """

    answered: bool
    complete: bool
    flagged: bool
    blank: bool
    in_repair: bool
    last_returned_at: dt.datetime | None

    def is_left(self, *, left_open: bool) -> bool:
        """Tell whether the sequence still waits for her answer.

        A sequence that she has not answered waits until the sequence is complete, since other
        people's answers may complete it first (UC-02 main.1, V19). One that she answered waits
        only while she left work open on it: accepting one proposal saves an answer at once,
        before she has answered the rest, and a correction of a saved answer may stay unsaved too
        (UC-02 V5.3, V10, E2.1). Such a sequence waits even when every field is Final, because
        saving a correction may open a field again (UC-02 V10.4).

        The answering screen orders the sequences left, and her home counts them. The summary of
        her assignment and her record count those that the assignment covers. All four ask this rule
        (UC-02 main.1, UC-51 main.2, UC-36 main-retrieve.2). Her unsaved work stays on the computer
        where she left it (UC-02 E2), so a summary or a record opened on another one counts as
        answered each sequence that she left open after saving an answer on it.

        Args:
            left_open: Whether the sequence was open on her screen with work not yet saved.

        Returns:
            True while she has something to answer on it.
        """
        if self.in_repair:
            return False
        if self.answered:
            return left_open
        return not self.complete


@dataclass(frozen=True, slots=True)
class SequenceStanding:
    """What one sequence of a batch means to the annotator who holds the batch.

    Attributes:
        sequence: The sequence.
        confidence: The model's confidence in the sequence, from 0 to 1, or None without a model.
        captured_at: When the camera fired its first medium.
        own: What Annotation's own file says of it, since Media holds the two facts above.
        returned_at: When the sequence left repair during her assignment, or None when it did not.
    """

    sequence: SequenceId
    confidence: float | None
    captured_at: dt.datetime
    own: OwnStanding
    returned_at: dt.datetime | None


def sequences_to_answer(
    standings: Iterable[SequenceStanding],
    *,
    set_aside: Collection[SequenceId],
    left_open: Mapping[SequenceId, dt.datetime],
) -> tuple[SequenceId, ...]:
    """Order the sequences that the annotator still has to answer, the next one first.

    The sequences left are those whose ``OwnStanding.is_left`` holds, and they come in four groups:

    1. The sequence that was open on her screen when her session ended comes first, so she goes on
       where she stopped, also when she had already accepted a proposal on it or was correcting
       her saved answer (UC-02 E2.1).
    2. The sequences without work of hers follow. The model's least sure one leads them, and one
       without a confidence comes after every one with it (UC-02 main.2).
    3. The sequences she set aside come next, in the order she set them aside (UC-02 V11.2).
    4. A sequence that came back from repair during her assignment comes last, in the order it
       came back, whether or not she kept work on it, so a sequence she set aside after the
       repair comes before it (UC-02 E1.2). Once she has changed it after its return, it was open
       on her screen and belongs to the first group.

    Two sequences that tie on the model's doubt and the camera's time, or that came back together,
    order by their identifiers, so every read gives the same order.

    Example: sequences at 0.9, 0.4 and None, with the 0.4 one set aside, come as 0.9, None, 0.4.
    A fourth sequence at 0.95 that she left open comes before all three. A fifth at 0.1 that came
    back from repair comes after them, and so does a sixth that she had set aside before it went
    to repair.

    Args:
        standings: Every sequence that the batch holds now.
        set_aside: The sequences she set aside, in the order she set them aside.
        left_open: When she last changed each sequence that she left open, the latest first.

    Returns:
        The sequences left, in the order the screen shows them.
    """
    left = {s.sequence: s for s in standings if s.own.is_left(left_open=s.sequence in left_open)}
    came_back = {
        s.sequence: s.returned_at
        for s in left.values()
        if s.returned_at is not None
        and (s.sequence not in left_open or left_open[s.sequence] < s.returned_at)
    }
    # A sequence that came back leaves the first three groups even when she kept work on it, so
    # it appears once, at the end (UC-02 E1.2).
    opened = [s for s in left_open if s in left and s not in came_back]
    placed = {*opened, *set_aside, *came_back}
    fresh = sorted(
        (s for s in left.values() if s.sequence not in placed),
        key=lambda s: (
            s.confidence is None,
            s.confidence or 0.0,
            s.captured_at,
            str(s.sequence),
        ),
    )
    returned = sorted(came_back, key=lambda sequence: (came_back[sequence], str(sequence)))
    return (
        *opened,
        *(s.sequence for s in fresh),
        *(sequence for sequence in set_aside if sequence in left and sequence not in came_back),
        *returned,
    )


def returned_during(returned_at: dt.datetime | None, issued_at: dt.datetime) -> dt.datetime | None:
    """Give the return from repair that happened after her assignment was issued.

    Only a return after the issue sends the sequence to the end of her work. A sequence that came
    back before she took the batch keeps its place by the model's doubt (UC-02 E1.2, UC-16 E1.2).

    Example: a return at 10:00 with the assignment issued at 10:00 gives None, and one at 10:01
    gives 10:01.

    Args:
        returned_at: When the sequence left repair, or None when it never was in repair.
        issued_at: When the assignment was issued.

    Returns:
        The return, or None when the sequence did not come back after the issue.
    """
    if returned_at is None or returned_at <= issued_at:
        return None
    return returned_at


def answer_counts(standings: Iterable[SequenceStanding]) -> AnswerCounts:
    """Count the annotator's sequences as answered, flagged or blank, each sequence once.

    The three counts add up to the sequences she answered, as the end question shows them
    (UC-02 V12.1): a flag wins over a blank, and a blank over a plain answer.

    Example: 40 answered sequences, 2 with a flag and 1 answered as a blank, give 37, 2 and 1.

    Args:
        standings: Every sequence that the batch holds now.

    Returns:
        The three counts.
    """
    answered = [s.own for s in standings if s.own.answered]
    flagged = sum(1 for s in answered if s.flagged)
    blank = sum(1 for s in answered if not s.flagged and s.blank)
    return AnswerCounts(answered=len(answered) - flagged - blank, flagged=flagged, blank=blank)


def rule_violations(
    answer: SequenceAnswer,
    owed: Collection[ObservationFieldId],
    counts: Collection[ObservationFieldId],
    species: Collection[ObservationFieldId],
) -> list[RuleViolation]:
    """List the consistency rules that an answer breaks, the errors first.

    Each field she owes takes an answer on every track she answers, and a missing one blocks the
    save (UC-02 E8). A count above the tracks she answered as its species asks for a second look,
    and saving again keeps it (UC-02 main.3, E5.1, D-305). A track without a species answer joins
    no species, as in raised_counts, so its count breaks no count rule.

    Example: two tracks answered as tapir and one as deer, where the deer's count is 2, give one
    warning on the deer's count; a tapir count of 2 gives none.

    Args:
        answer: Her answer, before she saves it.
        owed: The fields the batch asks that her roles may answer.
        counts: The number fields that hold a count.
        species: The fields that hold the species.

    Returns:
        Each rule broken, with the track and the field that break it.
    """
    errors: list[RuleViolation] = []
    species_of: dict[TrackId, str] = {}
    for track_answer in answer.track_answers:
        given = {g.field for g in track_answer.field_answers}
        errors.extend(
            RuleViolation(
                rule=MISSING_FIELD,
                track=track_answer.track,
                field=field,
                severity=ViolationSeverity.ERROR,
            )
            for field in sorted(owed, key=str)
            if field not in given
        )
        named = [
            g.value
            for g in track_answer.field_answers
            if g.field in species and g.value is not None
        ]
        if named:
            species_of[track_answer.track] = named[0]
    tracks = Counter(species_of.values())
    warnings = [
        _count_warning(track_answer.track, g.field)
        for track_answer in answer.track_answers
        if track_answer.track in species_of
        for g in track_answer.field_answers
        if g.field in counts and _above(g.value, tracks[species_of[track_answer.track]])
    ]
    warnings.extend(
        _count_warning(None, None)
        for raised in answer.raised_counts
        if raised.count > tracks[raised.species]
    )
    return [*errors, *warnings]


def raised_counts(
    species_of: Mapping[TrackId, str], counts_of: Mapping[TrackId, float]
) -> tuple[RaisedCount, ...]:
    """Give the counts that the annotator raised above the tracks of their species.

    The window counts the tracks of each species and sends that number as the count, so a count
    above it is one she raised by hand, as for a group too large to box one by one (UC-02 E5,
    D-305). A track without a species answer joins no species, and a species keeps the highest
    count of its tracks.

    Example: three tracks answered as one species, each with the count 7, give one raised count
    of 7; the same tracks with the count 3 give none.

    Args:
        species_of: The species she answered on each track.
        counts_of: The count she answered on each track.

    Returns:
        One raised count per species, ordered by species.
    """
    tracks = Counter(species_of.values())
    highest: dict[str, float] = {}
    for track, count in counts_of.items():
        named = species_of.get(track)
        if named is not None:
            highest[named] = max(count, highest.get(named, count))
    return tuple(
        RaisedCount(species=species, count=int(count))
        for species, count in sorted(highest.items())
        if count > tracks[species]
    )


def keeps_raised_counts(answer: SequenceAnswer, columns: Mapping[ObservationFieldId, str]) -> bool:
    """Tell whether the counts on the animals repeat every raised count of an answer.

    Example: a raised count of 7 tapirs is kept where each animal answered as tapir holds the count
    7. It is not kept where one of them holds the count 1, or where no animal is a tapir.

    Args:
        answer: Her answer, before she saves it.
        columns: The Camtrap DP column of the field of the species and of the field of the count.

    Returns:
        True when each raised count stands on every animal of its species, which is where
        ``raised_counts`` reads it back.
    """
    counts_of: defaultdict[str, set[float | None]] = defaultdict(set)
    for given in answer.track_answers:
        said = {columns.get(each.field): each.value for each in given.field_answers}
        named = said.get(SPECIES_COLUMN)
        if named is not None:
            counts_of[named].add(_number_in(said.get(COUNT_COLUMN)))
    return all(counts_of[raised.species] == {raised.count} for raised in answer.raised_counts)


def _count_warning(track: TrackId | None, field: ObservationFieldId | None) -> RuleViolation:
    return RuleViolation(
        rule=COUNT_ABOVE_TRACKS, track=track, field=field, severity=ViolationSeverity.WARNING
    )


def _above(value: str | None, tracks: int) -> bool:
    number = _number_in(value)
    return number is not None and number > tracks


def _number_in(value: str | None) -> float | None:
    # A number field keeps its answer as text; a text that is no number breaks no count rule,
    # since the value check of the field refuses it on its own.
    try:
        return None if value is None else float(value)
    except ValueError:
        return None


def comment_readers(readers: Iterable[FieldReaders], roles: frozenset[Role]) -> tuple[Role, ...]:
    """Give the roles that read the annotator's comment on the fields she answers.

    Args:
        readers: Who may read each field of the sequence (D-955).
        roles: Her roles, which decide the fields she answers.

    Returns:
        The roles, coordinator first, then expert and specialist (UC-02 V20.2).
    """
    found = {
        role
        for kept_to in readers
        if may_answer(kept_to, roles)
        for role in _COMMENT_READERS[kept_to]
    }
    return tuple(role for role in (Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST) if role in found)


def notice_kind(
    state: AssignmentState,
    *,
    batch_cancelled: bool,
    changed: NoticeKind | None,
    left: int,
) -> NoticeKind | None:
    """Give the notice that tells why the assignment can no longer be worked as before.

    A cancelled batch wins over the assignment's own state (UC-02 E13). A change that completed
    the assignment wins over Complete, since she must hear why (UC-02 E10). An open assignment
    has a notice once a coordinator freed sequences of its batch or restricted one of its fields
    from her (UC-02 E10, E15), or once nothing is left for her to answer (UC-02 V19).

    Args:
        state: The assignment's state.
        batch_cancelled: Whether a coordinator cancelled the batch.
        changed: What changed her batch since she took it, sequences freed or field restricted,
            or None. For a Complete assignment, only the change that completed it.
        left: The sequences left for her.

    Returns:
        The notice, or None for an open assignment that nothing changed.
    """
    if batch_cancelled:
        return NoticeKind.BATCH_CANCELLED
    if state is AssignmentState.COMPLETE and changed is not None:
        return changed
    if state in _NOTICE_OF_STATE:
        return _NOTICE_OF_STATE[state]
    if changed is not None:
        return changed
    return NoticeKind.COMPLETED if left == 0 else None


def recent_first[T](values: Iterable[T], recent: Mapping[T, dt.datetime]) -> tuple[T, ...]:
    """Put the values the annotator chose most recently first, the others in their own order.

    Her own most recent species come first among the choices (UC-02 main.2).

    Args:
        values: The field's values, in the order the coordinators gave them.
        recent: When she last chose each value she chose.

    Returns:
        The values in the order the screen offers them.
    """
    given = tuple(values)
    chosen = sorted((v for v in given if v in recent), key=lambda v: recent[v], reverse=True)
    return (*chosen, *(v for v in given if v not in recent))


@dataclass(frozen=True, slots=True)
class FieldToPlace:
    """One field that she is asked, as the order of the annotation screen reads it.

    Attributes:
        field: The field.
        name: The field's name as its author wrote it.
        depends_on: Every field that it depends on, including those that she is not asked (A66).
    """

    field: ObservationFieldId
    name: str
    depends_on: frozenset[ObservationFieldId]


def _letters_of(name: str) -> str:
    # A name compares by its letters alone first, so «Águila» sorts beside «Aguila» (D-1114).
    bare = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    return bare.casefold()


def name_order(name: str, identifier: UUID) -> tuple[str, str, str]:
    """Give the key that puts names in order: by their letters, then accents, then identifier.

    The annotation screen orders fields by it, and the import of a model orders the values of a
    job's field by it, so the two lists never order names differently (D-1114).

    Example: «Águila» and «aguila» share their letters, so the accent breaks the tie, and two
    values with the same name keep the order of their identifiers on every computer.

    Args:
        name: The name as its author wrote it.
        identifier: The identifier of what carries the name.

    Returns:
        A key that sorts by the name's letters, without case and accents, then by the name as
        written, then by the identifier.
    """
    # Every computer holds the name as written and the identifier, so a tie of letters falls to
    # the first and a tie of names to the second, and all computers list the same order (D-1114).
    return (_letters_of(name), name, str(identifier))


def _by_name(each: FieldToPlace) -> tuple[str, str, str]:
    return name_order(each.name, each.field)


def fields_in_order(fields: Iterable[FieldToPlace]) -> tuple[ObservationFieldId, ...]:
    """Order the fields she answers: each after the fields it depends on, the others by name.

    A field waits only for the fields in the list, so a dependency that she is not asked holds
    no field back (A66, D-805). Among the fields that wait for nothing, the one that comes first
    by name goes next, so the order follows the names wherever the dependencies allow it. The
    planner decided this order on 2 December 2026, and it stays reopenable (D-1114).

    Args:
        fields: The fields that she is asked, in any order.

    Returns:
        Every field once. When no waiting field is ready, as in a circle of dependencies that PACHA
        refuses to save (D-805), the waiting field that comes first by name goes next, so that a
        store that holds a circle still gives every field.
    """
    waiting = {each.field: each for each in fields}
    placed: list[ObservationFieldId] = []
    while waiting:
        ready = [each for each in waiting.values() if waiting.keys().isdisjoint(each.depends_on)]
        # Without a ready field every waiting field is in a circle or behind one, so the waiting
        # field that comes first by name goes next: the loop ends and no field is lost (D-805).
        chosen = min(ready or waiting.values(), key=_by_name)
        placed.append(chosen.field)
        del waiting[chosen.field]
    return tuple(placed)


def translations_of(wording: MultilingualText) -> tuple[LocalisedText, ...]:
    """Give the translations of a wording beside its original, one per language.

    The screen shows the original as its author wrote it and each translation in its language,
    so a language without a translation shows the original (D-806, D-807, D-808).

    Args:
        wording: A name or a definition with its translations.

    Returns:
        The translations, in the order of their languages.
    """
    return tuple(
        LocalisedText(language=language, text=text)
        for language, text in sorted(wording.translations.items(), key=lambda item: item[0])
    )
