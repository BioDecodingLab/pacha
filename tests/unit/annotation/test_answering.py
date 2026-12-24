"""Unit tests of the rules that shape the annotation screen's results (UC-02)."""

import datetime as dt
import uuid
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.answering import (
    COUNT_ABOVE_TRACKS,
    MISSING_FIELD,
    OwnStanding,
    SequenceStanding,
    answer_counts,
    comment_readers,
    field_state,
    notice_kind,
    raised_counts,
    recent_first,
    returned_during,
    rule_violations,
    sequences_to_answer,
)
from pacha.shared_kernel.dtos import (
    AnswerCounts,
    FieldAnswer,
    RaisedCount,
    SequenceAnswer,
    TrackAnswer,
)
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    FieldReaders,
    FieldState,
    NoticeKind,
    Role,
    ViolationSeverity,
)
from pacha.shared_kernel.identifiers import ObservationFieldId, SequenceId, TrackId
from tests.support.answers import given_value

_TIME = dt.datetime(2030, 1, 7, 9, 30, tzinfo=dt.UTC)
_MINUTE = dt.timedelta(minutes=1)


def _standing(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One keyword for each part of a standing.
    confidence: float | None,
    *,
    answered: bool = False,
    complete: bool = False,
    flagged: bool = False,
    tracks: int = 1,
    in_repair: bool = False,
    returned_at: dt.datetime | None = None,
) -> SequenceStanding:
    return SequenceStanding(
        SequenceId(uuid.uuid4()),
        confidence,
        _TIME,
        OwnStanding(answered, complete, flagged, tracks, in_repair, returned_at),
        returned_at=returned_at,
    )


def _answer(track: TrackId, *given: FieldAnswer) -> SequenceAnswer:
    return _answer_tracks({track: given})


def _answer_tracks(
    answers_of: dict[TrackId, tuple[FieldAnswer, ...]], *raised: RaisedCount
) -> SequenceAnswer:
    return SequenceAnswer(
        sequence=SequenceId(uuid.uuid4()),
        track_answers=tuple(
            TrackAnswer(track=track, field_answers=answers, behaviour_spans=())
            for track, answers in answers_of.items()
        ),
        blank=False,
        marked_camera_setup=False,
        raised_counts=raised,
        comment=None,
        time_on_screen=dt.timedelta(seconds=7),
        second_look_confirmed=False,
    )


def _value(field: ObservationFieldId, value: str) -> FieldAnswer:
    return given_value(field, value)


def test_the_least_sure_sequence_comes_first_and_one_without_a_model_after_the_rest() -> None:
    sure, unsure, unknown = _standing(0.9), _standing(0.4), _standing(None)

    order = sequences_to_answer([sure, unknown, unsure], set_aside=(), left_open={})

    assert order == (unsure.sequence, sure.sequence, unknown.sequence)


def test_sequences_without_a_confidence_come_in_the_cameras_order() -> None:
    # The later sequence takes the smaller identifier, so an order by identifier alone fails.
    later = replace(
        _standing(None), sequence=SequenceId(uuid.UUID(int=1)), captured_at=_TIME + _MINUTE
    )
    earlier = replace(_standing(None), sequence=SequenceId(uuid.UUID(int=2)))

    order = sequences_to_answer([later, earlier], set_aside=(), left_open={})

    assert order == (earlier.sequence, later.sequence)


def test_set_aside_sequences_come_last_in_the_order_she_left_them() -> None:
    first, second, fresh = _standing(0.1), _standing(0.2), _standing(0.9)

    order = sequences_to_answer(
        [first, second, fresh], set_aside=(second.sequence, first.sequence), left_open={}
    )

    assert order == (fresh.sequence, second.sequence, first.sequence)


def test_an_answered_or_complete_sequence_is_not_left() -> None:
    answered, complete, left = (
        _standing(0.1, answered=True),
        _standing(0.2, complete=True),
        _standing(0.3),
    )

    order = sequences_to_answer(
        [answered, complete, left], set_aside=(answered.sequence,), left_open={}
    )

    assert order == (left.sequence,)


def test_a_sequence_in_repair_is_not_left_until_it_comes_back() -> None:
    repairing, left = _standing(0.1, in_repair=True), _standing(0.9)

    order = sequences_to_answer([repairing, left], set_aside=(repairing.sequence,), left_open={})

    assert order == (left.sequence,)


def test_sequences_that_came_back_from_repair_come_last_in_the_order_they_came_back() -> None:
    # The later sequence has the lower identifier, so ordering by identifier would put it first.
    low, high = sorted((_standing(0.1), _standing(0.2)), key=lambda each: str(each.sequence))
    later = replace(low, returned_at=_TIME + 2 * _MINUTE)
    earlier = replace(high, returned_at=_TIME + _MINUTE)
    aside, fresh = _standing(0.3), _standing(0.9)

    order = sequences_to_answer(
        [later, earlier, aside, fresh], set_aside=(aside.sequence,), left_open={}
    )

    assert order == (fresh.sequence, aside.sequence, earlier.sequence, later.sequence)


def test_sequences_that_came_back_together_come_in_the_order_of_their_identifiers() -> None:
    low, high = sorted((_standing(0.1), _standing(0.2)), key=lambda each: str(each.sequence))
    together = _TIME + _MINUTE

    order = sequences_to_answer(
        [replace(high, returned_at=together), replace(low, returned_at=together)],
        set_aside=(),
        left_open={},
    )

    assert order == (low.sequence, high.sequence)


def test_a_set_aside_sequence_that_came_back_comes_once_after_those_set_aside_later() -> None:
    fresh, back, later = _standing(0.9), _standing(0.1), _standing(0.2)
    back = replace(back, returned_at=_TIME + _MINUTE)

    order = sequences_to_answer(
        [fresh, back, later], set_aside=(back.sequence, later.sequence), left_open={}
    )

    assert order == (fresh.sequence, later.sequence, back.sequence)


def test_the_sequences_left_open_come_before_every_other_the_latest_first() -> None:
    unsure, aside, earlier, latest = (_standing(c) for c in (0.1, 0.2, 0.8, 0.9))
    left_open = {latest.sequence: _TIME + _MINUTE, earlier.sequence: _TIME}

    order = sequences_to_answer(
        [unsure, aside, earlier, latest], set_aside=(aside.sequence,), left_open=left_open
    )

    assert order == (latest.sequence, earlier.sequence, unsure.sequence, aside.sequence)


@pytest.mark.parametrize(
    ("changed_at", "comes_first"),
    [(_TIME - _MINUTE, False), (_TIME, True), (_TIME + _MINUTE, True)],
    ids=["before its return", "at its return", "after its return"],
)
def test_a_repaired_sequence_comes_first_only_when_she_changed_it_after_its_return(
    changed_at: dt.datetime, *, comes_first: bool
) -> None:
    back, other = _standing(0.9, returned_at=_TIME), _standing(0.1)

    order = sequences_to_answer([back, other], set_aside=(), left_open={back.sequence: changed_at})

    # A sequence that went to repair with unsaved work on it returns at the end (UC-02 E1.2).
    expected = (back.sequence, other.sequence)
    assert order == (expected if comes_first else expected[::-1])


@pytest.mark.parametrize("complete", [False, True], ids=["a field not Final", "all Final"])
def test_an_answered_sequence_comes_first_while_she_left_work_open_on_it(*, complete: bool) -> None:
    # She accepted one proposal and had not saved the rest, or she was correcting an answer that
    # had made the species Final (UC-02 V5.3, V10, E2.1).
    answered, fresh = _standing(0.9, answered=True, complete=complete), _standing(0.1)

    order = sequences_to_answer(
        [fresh, answered], set_aside=(), left_open={answered.sequence: _TIME}
    )

    assert order == (answered.sequence, fresh.sequence)


def test_a_sequence_left_open_that_nobody_may_answer_now_is_not_left() -> None:
    # Since she left them open, other people's answers completed the first, which she never
    # answered (UC-02 V19), and the second, which she was correcting, went to repair (E1.2).
    complete = _standing(0.1, complete=True)
    repairing = _standing(0.2, answered=True, in_repair=True)
    left = _standing(0.9)

    order = sequences_to_answer(
        [complete, repairing, left],
        set_aside=(),
        left_open={complete.sequence: _TIME, repairing.sequence: _TIME},
    )

    assert order == (left.sequence,)


def test_a_sequence_that_came_back_is_left_only_while_she_has_work_on_it() -> None:
    # Each of the three came back, and none has work for her: she answered one, the rule made the
    # second Final, and the third went to repair again.
    answered = _standing(0.1, answered=True, returned_at=_TIME + _MINUTE)
    complete = _standing(0.2, complete=True, returned_at=_TIME + 2 * _MINUTE)
    again = _standing(0.3, in_repair=True, returned_at=_TIME + 3 * _MINUTE)
    left = _standing(0.9, returned_at=_TIME + 4 * _MINUTE)

    order = sequences_to_answer([answered, complete, again, left], set_aside=(), left_open={})

    assert order == (left.sequence,)


@pytest.mark.parametrize(
    ("minutes", "counts"), [(-1, False), (0, False), (1, True)], ids=["before", "at", "after"]
)
def test_a_return_counts_only_when_it_came_after_the_assignment_was_issued(
    minutes: int, *, counts: bool
) -> None:
    returned = _TIME + minutes * _MINUTE

    assert returned_during(returned, _TIME) == (returned if counts else None)


def test_a_sequence_that_never_was_in_repair_has_no_return() -> None:
    assert returned_during(None, _TIME) is None


@given(st.lists(st.tuples(st.booleans(), st.booleans(), st.integers(0, 3)), max_size=40))
def test_the_three_counts_add_up_to_the_sequences_she_answered(
    marks: list[tuple[bool, bool, int]],
) -> None:
    standings = [
        _standing(None, answered=answered, flagged=answered and flagged, tracks=tracks)
        for answered, flagged, tracks in marks
    ]

    counts = answer_counts(standings)

    assert counts.answered + counts.flagged + counts.blank == sum(s.own.answered for s in standings)


def test_forty_sequences_give_37_answered_2_flagged_and_1_blank() -> None:
    standings = [
        *(_standing(None, answered=True) for _ in range(37)),
        *(_standing(None, answered=True, flagged=True, tracks=0) for _ in range(2)),
        _standing(None, answered=True, tracks=0),
    ]

    assert answer_counts(standings) == AnswerCounts(answered=37, flagged=2, blank=1)


def test_a_missing_asked_field_is_an_error_and_a_count_above_its_species_a_warning() -> None:
    track = TrackId(uuid.uuid4())
    species, count, sex = (ObservationFieldId(uuid.uuid4()) for _ in range(3))

    found = rule_violations(
        _answer(track, _value(species, "tapir"), _value(count, "7")),
        owed={species, count, sex},
        counts={count},
        species={species},
    )

    assert [(v.rule, v.field, v.severity) for v in found] == [
        (MISSING_FIELD, sex, ViolationSeverity.ERROR),
        (COUNT_ABOVE_TRACKS, count, ViolationSeverity.WARNING),
    ]


def test_a_count_equal_to_the_tracks_of_its_species_breaks_no_rule() -> None:
    tapirs = [TrackId(uuid.uuid4()) for _ in range(3)]
    species, count = ObservationFieldId(uuid.uuid4()), ObservationFieldId(uuid.uuid4())
    answer = _answer_tracks(
        dict.fromkeys(tapirs, (_value(species, "tapir"), _value(count, "3"))),
        RaisedCount(species="tapir", count=3),
    )

    assert not rule_violations(answer, {species, count}, {count}, {species})


def test_a_count_is_measured_against_the_tracks_of_its_own_species() -> None:
    # Two tapir tracks and one deer track make three tracks, so a deer count of 2 stays under
    # the sequence's tracks and breaks the rule only against the deer's one track (UC-02 E5.1).
    tapirs = [TrackId(uuid.uuid4()) for _ in range(2)]
    deer = TrackId(uuid.uuid4())
    species, count = ObservationFieldId(uuid.uuid4()), ObservationFieldId(uuid.uuid4())
    answer = _answer_tracks(
        {
            **dict.fromkeys(tapirs, (_value(species, "tapir"), _value(count, "2"))),
            deer: (_value(species, "deer"), _value(count, "2")),
        },
        RaisedCount(species="deer", count=2),
        RaisedCount(species="tapir", count=2),
    )

    found = rule_violations(answer, {species, count}, {count}, {species})

    assert [(v.track, v.field) for v in found] == [(deer, count), (None, None)]


def test_a_count_on_a_track_without_a_species_warns_of_nothing() -> None:
    # The species she owes is missing, which already blocks the save (UC-02 E8).
    track = TrackId(uuid.uuid4())
    species, count = ObservationFieldId(uuid.uuid4()), ObservationFieldId(uuid.uuid4())

    found = rule_violations(
        _answer(track, _value(count, "9")), {species, count}, {count}, {species}
    )

    assert [(v.rule, v.field) for v in found] == [(MISSING_FIELD, species)]


def test_no_other_annotator_reads_a_comment_and_a_coordinators_field_narrows_it() -> None:
    roles = frozenset({Role.ANNOTATOR})

    every = comment_readers([FieldReaders.EVERY_MEMBER], roles)
    kept = comment_readers([FieldReaders.COORDINATORS_ONLY], frozenset({Role.COORDINATOR}))

    assert every == (Role.COORDINATOR, Role.EXPERT, Role.SPECIALIST)
    assert kept == (Role.COORDINATOR,)


def test_a_field_is_final_only_when_every_track_is() -> None:
    assert field_state([FieldState.FINAL, FieldState.OPEN]) is FieldState.OPEN
    assert field_state([FieldState.FINAL, FieldState.FINAL]) is FieldState.FINAL
    assert field_state([]) is FieldState.UNANNOTATED


def test_a_cancelled_batch_wins_and_an_untouched_open_assignment_has_no_notice() -> None:
    open_state, freed = AssignmentState.BEING_WORKED, NoticeKind.SEQUENCES_FREED

    cancelled = notice_kind(AssignmentState.COMPLETE, batch_cancelled=True, changed=None, left=0)
    changed = notice_kind(open_state, batch_cancelled=False, changed=freed, left=3)
    nothing = notice_kind(open_state, batch_cancelled=False, changed=None, left=3)
    done = notice_kind(open_state, batch_cancelled=False, changed=None, left=0)

    assert (cancelled, changed, nothing, done) == (
        NoticeKind.BATCH_CANCELLED,
        freed,
        None,
        NoticeKind.COMPLETED,
    )


@pytest.mark.parametrize(
    ("state", "changed", "expected"),
    [
        (AssignmentState.BEING_WORKED, NoticeKind.FIELD_RESTRICTED, NoticeKind.FIELD_RESTRICTED),
        (AssignmentState.COMPLETE, NoticeKind.SEQUENCES_FREED, NoticeKind.SEQUENCES_FREED),
        (AssignmentState.COMPLETE, None, NoticeKind.COMPLETED),
        (AssignmentState.REASSIGNED, NoticeKind.SEQUENCES_FREED, NoticeKind.REPLACED),
    ],
)
def test_a_change_of_her_batch_wins_over_nothing_left_and_over_complete(
    state: AssignmentState, changed: NoticeKind | None, expected: NoticeKind
) -> None:
    # A restriction that leaves her nothing to answer still tells why (UC-02 E15.1).
    kind = notice_kind(state, batch_cancelled=False, changed=changed, left=0)

    assert kind is expected


def test_her_most_recent_choice_comes_first() -> None:
    recent = {"b": _TIME, "c": _TIME + dt.timedelta(minutes=1)}

    assert recent_first(["a", "b", "c", "d"], recent) == ("c", "b", "a", "d")


def test_a_count_above_the_tracks_of_its_species_is_raised_and_one_at_them_is_not() -> None:
    guans = [TrackId(uuid.uuid4()) for _ in range(3)]
    fox = TrackId(uuid.uuid4())
    species_of = {**dict.fromkeys(guans, "guan"), fox: "fox"}

    raised = raised_counts(species_of, {guans[0]: 7.0, guans[1]: 3.0, fox: 1.0})

    assert raised == (RaisedCount(species="guan", count=7),)


def test_a_fox_count_of_2_over_its_one_track_among_four_is_raised() -> None:
    # Four tracks lie above the count of 2, so only the fox's own track makes it raised.
    guans = [TrackId(uuid.uuid4()) for _ in range(3)]
    fox = TrackId(uuid.uuid4())
    species_of = {**dict.fromkeys(guans, "guan"), fox: "fox"}

    raised = raised_counts(species_of, {guans[0]: 3.0, fox: 2.0})

    assert raised == (RaisedCount(species="fox", count=2),)


def test_a_count_on_a_track_without_a_species_is_never_raised() -> None:
    track = TrackId(uuid.uuid4())

    assert not raised_counts({}, {track: 9.0})
