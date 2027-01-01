"""Tests of the rules that move, regroup and re-time a card's media (UC-14 V3, V8, V12, V14)."""

import datetime as dt
import itertools
import uuid
from collections import defaultdict
from pathlib import PurePosixPath
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.card_changes import plan_move, refreshed_capture_times
from pacha.media.domain import Card, CardMedium, Sequence, SequenceRemoval
from pacha.media.rules import Firing, TimeCorrection, TimePlan, cut_firings
from pacha.shared_kernel.enumerations import AnalysisUse, CaptureMethod, FileState
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, PersonId, SequenceId, VisitId
from pacha.shared_kernel.values import Interval
from tests.support.media_world import invented_file

START: Final = dt.datetime(2025, 11, 2, 15, 0, tzinfo=dt.UTC)
HERE: Final = DeploymentId(uuid.UUID(int=31))
THERE: Final = DeploymentId(uuid.UUID(int=32))
THIRTY: Final = dt.timedelta(seconds=30)
CARD: Final = Card.create(
    "CAM03_R4", THIRTY, HERE, VisitId(uuid.UUID(int=51)), period=Interval(START, None)
)
HOUR: Final = dt.timedelta(hours=1)


def medium(
    number: int,
    seconds: float,
    sequence: int,
    *,
    unrecoverable: bool = False,
    confirmed: bool = True,
) -> CardMedium:
    """Make photo IMG_<number> of the invented card, taken some seconds after the start."""
    file = invented_file(f"DCIM/IMG_{number:04d}.JPG", None, seed=number)
    taken = START + dt.timedelta(seconds=seconds)
    made = CardMedium.create(
        file,
        CARD,
        HERE,
        PersonId(uuid.UUID(int=1)),
        START,
        CaptureMethod.ACTIVITY_DETECTION,
        taken,
        taken,
        FileState.AVAILABLE,
        time_confirmed=confirmed and not unrecoverable,
        time_unrecoverable=unrecoverable,
        marked_camera_setup=False,
        store_path=PurePosixPath(CARD.label) / file.file,
    )
    return made.replace_sequence(SequenceId(uuid.UUID(int=sequence)))


def _ids(*media: CardMedium) -> list[MediaId]:
    return [m.id for m in media]


def _members(media: list[CardMedium]) -> dict[SequenceId, list[CardMedium]]:
    members: defaultdict[SequenceId, list[CardMedium]] = defaultdict(list)
    for m in media:
        if m.sequence is not None:
            members[m.sequence].append(m)
    return dict(members)


def _plan(corrections: dict[CardMedium, TimeCorrection]) -> TimePlan:
    """Make the plan that the clock's readings give, by each medium's path in the card folder."""
    return TimePlan({m.card_path: c for m, c in corrections.items()}, frozenset())


def test_a_gap_equal_to_the_interval_opens_a_new_group() -> None:
    """A gap of 30 seconds opens a group; 29.999 seconds joins the one before (MI2, D-260)."""
    first, joins, opens = medium(1, 0, 1), medium(2, 29.999, 1), medium(3, 59.999, 1)

    groups = cut_firings({m.id: m.firing for m in (first, joins, opens)}, THIRTY)

    assert groups == [_ids(first, joins), _ids(opens)]


def test_the_gap_counts_from_the_end_of_a_clip() -> None:
    """A photo 40 seconds after a clip's start joins it when the clip runs 20 seconds."""
    clip = Firing(START, START + dt.timedelta(seconds=20))
    photo = Firing(START + dt.timedelta(seconds=40), START + dt.timedelta(seconds=40))
    keys = [MediaId(uuid.UUID(int=1)), MediaId(uuid.UUID(int=2))]

    assert cut_firings(dict(zip(keys, [clip, photo], strict=True)), THIRTY) == [keys]


def test_the_gap_counts_from_the_latest_end_of_the_group() -> None:
    """A photo at 80 seconds joins a clip of 60 seconds that a photo at 10 seconds follows.

    The group ends when its longest firing ends, never when its last firing started (D-260).
    """
    seconds = [(0, 60), (10, 10), (80, 80)]
    firings = [
        Firing(START + dt.timedelta(seconds=a), START + dt.timedelta(seconds=b)) for a, b in seconds
    ]
    keys = [MediaId(uuid.UUID(int=n)) for n in (1, 2, 3)]

    assert cut_firings(dict(zip(keys, firings, strict=True)), THIRTY) == [keys]


def test_without_an_interval_each_firing_is_a_group() -> None:
    """A time-lapse card groups nothing (D-680)."""
    media = [medium(1, 0, 1), medium(2, 1, 1)]

    assert cut_firings({m.id: m.firing for m in media}, None) == [[media[0].id], [media[1].id]]


_SECONDS = st.lists(st.integers(min_value=0, max_value=600), min_size=1, max_size=12)


@given(seconds=_SECONDS, interval=st.integers(min_value=1, max_value=120))
def test_groups_split_the_media_at_every_gap_of_the_interval(
    seconds: list[int], interval: int
) -> None:
    """Every medium lies in one group, cut wherever a gap reaches the interval (D-260)."""
    media = [medium(n, s, 1) for n, s in enumerate(seconds, start=1)]
    by_id = {m.id: m for m in media}
    limit = dt.timedelta(seconds=interval)

    groups = cut_firings({m.id: m.firing for m in media}, limit)

    assert sorted(i for g in groups for i in g) == sorted(by_id)
    times = [[by_id[i].timestamp for i in g] for g in groups]
    assert all(b - a < limit for g in times for a, b in itertools.pairwise(g))
    assert all(nxt[0] - prev[-1] >= limit for prev, nxt in itertools.pairwise(times))


@given(seconds=_SECONDS, short=st.integers(min_value=1, max_value=60), more=st.integers(0, 60))
def test_a_longer_interval_never_makes_more_groups(
    seconds: list[int], short: int, more: int
) -> None:
    """Each group of a longer interval is a union of groups of the shorter one."""
    media = [medium(n, s, 1) for n, s in enumerate(seconds, start=1)]
    firings = {m.id: m.firing for m in media}

    narrow = cut_firings(firings, dt.timedelta(seconds=short))
    wide = cut_firings(firings, dt.timedelta(seconds=short + more))

    assert len(wide) <= len(narrow)
    assert all(any(set(n) <= set(w) for w in wide) for n in narrow)


def test_regroup_makes_a_sequence_per_group_and_removes_the_old_ones() -> None:
    """Two old sequences become one with 60 seconds, and both end as removals (UC-14 V8.2)."""
    media = [medium(1, 0, 1), medium(2, 10, 1), medium(3, 60, 2), medium(4, 70, 2)]

    change = CARD.regroup(dt.timedelta(seconds=60), media)

    assert [card.grouping_interval for card in change.cards] == [dt.timedelta(seconds=60)]
    assert len(change.sequences) == 1
    assert {m.sequence for m in change.media} == {change.sequences[0].id}
    assert change.removed == (
        SequenceRemoval(SequenceId(uuid.UUID(int=1))),
        SequenceRemoval(SequenceId(uuid.UUID(int=2))),
    )


def test_regroup_keeps_an_unrecoverable_time_alone() -> None:
    """A medium whose time cannot be rebuilt stays a sequence of its own (MI15, UC-14 E4.3)."""
    media = [medium(1, 0, 1), medium(2, 5, 1, unrecoverable=True), medium(3, 10, 1)]

    change = CARD.regroup(THIRTY, media)

    sizes = sorted(sum(m.sequence == s.id for m in change.media) for s in change.sequences)
    assert sizes == [1, 2]


_SEQUENCES = st.lists(
    st.tuples(st.integers(0, 300), st.integers(1, 3), st.booleans()), min_size=1, max_size=10
)


def _card(rows: list[tuple[int, int, bool]]) -> list[CardMedium]:
    """Make the media of a card from (seconds, sequence, unrecoverable) rows."""
    return [medium(n, s, q, unrecoverable=lost) for n, (s, q, lost) in enumerate(rows, start=1)]


@given(rows=_SEQUENCES, interval=st.integers(min_value=1, max_value=120))
def test_a_regrouping_puts_every_medium_in_one_new_sequence_and_ends_every_old_one(
    rows: list[tuple[int, int, bool]], interval: int
) -> None:
    """Each medium ends in a new sequence of one deployment, and no old sequence stays."""
    media = _card(rows)

    change = CARD.regroup(dt.timedelta(seconds=interval), media)

    new = {s.id for s in change.sequences}
    assert sorted(m.id for m in change.media) == sorted(m.id for m in media)
    assert all(m.sequence in new for m in change.media)
    assert {r.id for r in change.removed} == {m.sequence for m in media}
    for sequence in new:
        names = [m for m in change.media if m.sequence == sequence]
        assert len(names) == 1 or not any(m.time_unrecoverable for m in names)


def test_a_move_splits_a_sequence_that_nobody_holds_between_the_two_deployments() -> None:
    """The photo that moves and the two that stay make one sequence each (UC-14 V3.2)."""
    media = [medium(1, 0, 1), medium(2, 10, 1), medium(3, 20, 1)]
    members = {SequenceId(uuid.UUID(int=1)): media}

    plan = plan_move([media[2]], members, set(), THERE, {CARD.id: CARD})

    ending = {m.id: m for m in plan.change.media}
    assert plan.moved == {media[2].id}
    assert ending[media[2].id].deployment == THERE
    assert ending[media[0].id].sequence == ending[media[1].id].sequence
    assert ending[media[2].id].sequence != ending[media[0].id].sequence
    assert len(plan.change.sequences) == 2


def test_a_held_sequence_moves_whole_and_keeps_its_sequence() -> None:
    """A sequence with an answer takes every medium along and is never regrouped (D-681)."""
    media = [medium(1, 0, 1), medium(2, 10, 1)]
    held = SequenceId(uuid.UUID(int=1))

    plan = plan_move([media[0]], {held: media}, {held}, THERE, {CARD.id: CARD})

    assert plan.moved == {media[0].id, media[1].id}
    assert all(m.deployment == THERE and m.sequence == held for m in plan.change.media)
    assert not plan.change.sequences
    assert not plan.change.removed


@given(
    rows=_SEQUENCES,
    held=st.sets(st.integers(1, 3)),
    picks=st.lists(st.booleans(), min_size=10, max_size=10),
)
def test_a_move_cuts_only_unheld_touched_sequences_and_moves_held_ones_whole(
    rows: list[tuple[int, int, bool]], held: set[int], picks: list[bool]
) -> None:
    """A move cuts only the unheld sequences it touches, and moves a held one whole (D-681).

    Every medium of a cut sequence ends in a new sequence of one deployment, no held sequence
    changes, and every medium that moves lands in the new deployment.
    """
    media = _card(rows)
    selected = [m for m, pick in zip(media, picks, strict=False) if pick] or media[:1]
    holds = {SequenceId(uuid.UUID(int=q)) for q in held}

    plan = plan_move(selected, _members(media), holds, THERE, {CARD.id: CARD})

    ending = {m.id: m for m in plan.change.media}
    new = {s.id for s in plan.change.sequences}
    touched = {m.sequence for m in selected}
    for m in media:
        after = ending.get(m.id, m)
        assert after.deployment == (THERE if m.id in plan.moved else HERE)
        if m.sequence in holds or m.sequence not in touched:
            assert after.sequence == m.sequence
        else:
            assert after.sequence in new
    assert {m.id for m in selected} <= plan.moved
    assert {r.id for r in plan.change.removed} == touched - holds
    places = {s: {e.deployment for e in ending.values() if e.sequence == s} for s in new}
    assert all(len(deployments) == 1 for deployments in places.values())


def test_a_correction_moves_marks_and_picks_and_leaves_an_unreached_file() -> None:
    """A correction changes only the files that a reading reaches (Q1, Q2 of correct_clock).

    A placed medium moves and counts as confirmed, a lost one keeps the camera's time, a pick
    becomes a setup file, and a file that no reading reaches stays unconfirmed. The placed medium
    starts unconfirmed, as an import leaves a file whose clocks disagree (UC-14 V14).
    """
    placed, failed = medium(1, 0, 1, confirmed=False), medium(2, 10, 1)
    untouched = medium(3, 20, 1, confirmed=False)
    plan = _plan(
        {
            placed: TimeCorrection(shift=-HOUR, confirmed=True),
            failed: TimeCorrection(unrecoverable=True),
        }
    )

    change = CARD.correct_times(
        plan, control_photos={placed.id}, answered=set(), media=[placed, failed, untouched]
    )

    changed = {m.id: m for m in change.media}
    assert changed[placed.id].timestamp == placed.camera_timestamp - HOUR
    assert changed[placed.id].time_confirmed
    assert changed[placed.id].marked_camera_setup
    assert changed[failed.id].time_unrecoverable
    assert changed[failed.id].analysis_use is AnalysisUse.SPECIES_SEEN_ONLY
    assert untouched.id not in changed


def test_a_lost_time_returns_to_the_camera_time_after_an_earlier_correction() -> None:
    """A second correction that loses a moved time gives back the camera's time (Q3).

    The first correction moved both photos one hour later; the second marks them unrecoverable.
    """
    moved = [m.correct_time(HOUR) for m in (medium(1, 0, 1), medium(2, 10, 1))]
    plan = _plan(dict.fromkeys(moved, TimeCorrection(unrecoverable=True)))

    change = CARD.correct_times(plan, control_photos=set(), answered=set(), media=moved)

    assert {m.id: m.timestamp for m in change.media} == {m.id: m.camera_timestamp for m in moved}
    assert all(m.time_unrecoverable for m in change.media)


def test_a_correction_splits_lost_times_off_unheld_sequences_only() -> None:
    """Lost times leave an unheld sequence; a held one keeps them, and a lone one stays put."""
    one, lone, kept = (SequenceId(uuid.UUID(int=n)) for n in (1, 3, 4))
    media = [
        medium(1, 0, 1),
        medium(2, 5, 1),
        medium(3, 100, 3),
        medium(4, 200, 4),
        medium(5, 205, 4),
    ]
    plan = _plan(dict.fromkeys(media, TimeCorrection(unrecoverable=True)))

    change = CARD.correct_times(plan, control_photos=set(), answered={kept}, media=media)

    ending = {m.id: m.sequence for m in change.media}
    assert len(change.sequences) == 2
    assert ending[media[2].id] == lone
    assert ending[media[3].id] == ending[media[4].id] == kept
    assert change.removed == (SequenceRemoval(one),)


_FATES = st.lists(st.sampled_from(["none", "shift", "lost"]), min_size=10, max_size=10)
_KINDS: Final = {
    "none": TimeCorrection(),
    "shift": TimeCorrection(shift=HOUR, confirmed=True),
    "lost": TimeCorrection(unrecoverable=True),
}


@given(rows=_SEQUENCES, held=st.sets(st.integers(1, 3)), fates=_FATES)
def test_a_correction_never_cuts_a_held_sequence(
    rows: list[tuple[int, int, bool]], held: set[int], fates: list[str]
) -> None:
    """A correction splits lost times off unheld sequences only (UC-14 V14.3).

    Each newly lost time of an unheld sequence of two or more ends alone, every other medium
    keeps its sequence, and a sequence ends only when all its media left.
    """
    media = [m for m in _card(rows) if not m.time_unrecoverable]
    holds = {SequenceId(uuid.UUID(int=q)) for q in held}
    fate = dict(zip((m.id for m in media), fates, strict=False))
    plan = _plan({m: _KINDS[fate[m.id]] for m in media})
    members = _members(media)

    change = CARD.correct_times(plan, control_photos=set(), answered=holds, media=media)

    ending = {m.id: m for m in change.media}
    new = {s.id for s in change.sequences}
    for m in media:
        after = ending.get(m.id, m)
        assert m.sequence is not None
        alone = fate[m.id] == "lost" and m.sequence not in holds and len(members[m.sequence]) > 1
        if alone:
            assert after.sequence in new
            assert [e for e in ending.values() if e.sequence == after.sequence] == [after]
        else:
            assert after.sequence == m.sequence
        assert (m.id in ending) == (fate[m.id] != "none")
    emptied = {s for s, ms in members.items() if all(ending.get(m.id, m).sequence != s for m in ms)}
    assert {r.id for r in change.removed} == emptied


def test_a_kept_sequence_takes_the_earliest_corrected_time() -> None:
    """A sequence's capture time follows its media after a correction (D-235)."""
    media = [medium(1, 0, 1), medium(2, 10, 1)]
    sequence = SequenceId(uuid.UUID(int=1))
    old = Sequence.create(set(media))
    plan = _plan(dict.fromkeys(media, TimeCorrection(shift=-HOUR, confirmed=True)))

    refreshed = refreshed_capture_times(
        {sequence: old},
        {sequence: media},
        CARD.correct_times(plan, control_photos=set(), answered=set(), media=media),
    )

    assert [s.captured_at for s in refreshed] == [START - HOUR]


@pytest.mark.parametrize(
    ("fates", "kept_photo"),
    [
        pytest.param(["lost", "shift"], 1, id="lost-earlier-photo-leaves"),
        pytest.param(["shift", "lost", "lost"], 0, id="both-later-photos-leave"),
    ],
)
def test_a_kept_sequence_ignores_the_times_of_media_that_left_it(
    fates: list[str], kept_photo: int
) -> None:
    """The capture time follows only the media that the sequence keeps (D-235, MC6).

    A lost photo leaves the sequence with the camera's earlier time, while the kept photo
    moves one hour later. The kept sequence must take the kept photo's new time.
    """
    media = [medium(n + 1, 10 * n, 1) for n in range(len(fates))]
    sequence = SequenceId(uuid.UUID(int=1))
    plan = _plan({m: _KINDS[fate] for m, fate in zip(media, fates, strict=True)})

    refreshed = refreshed_capture_times(
        {sequence: Sequence.create(set(media))},
        {sequence: media},
        CARD.correct_times(plan, control_photos=set(), answered=set(), media=media),
    )

    assert [s.captured_at for s in refreshed] == [media[kept_photo].camera_timestamp + HOUR]
