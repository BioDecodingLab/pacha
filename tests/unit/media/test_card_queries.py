"""Unit tests of the rules that shape the import screen's queries (UC-14 main.2, E4.1, E7.1)."""

import dataclasses
import datetime as dt

from hypothesis import given
from hypothesis import strategies as st

from pacha.media.card_files import CameraTags, CardFile
from pacha.media.card_queries import (
    camera_proposal,
    from_other_camera,
    metadata_warnings,
    ordered_candidates,
    same_name_groups,
)
from pacha.media.rules import (
    INTERVAL_CHART,
    Firing,
    chart_intervals,
    clock_jumps,
    count_sequences,
    suggest_interval,
)
from pacha.shared_kernel.dtos import (
    CameraMetadataProposal,
    CardVisit,
    IntervalSequenceCount,
    MetadataWarning,
)
from pacha.shared_kernel.enumerations import CameraMetadataField, DeploymentState, VisitAction
from pacha.shared_kernel.values import Interval
from tests.support.media_world import CAMERA, DEPLOYMENT, RETRIEVAL, invented_file

START = dt.datetime(2025, 10, 1, 8, 0, tzinfo=dt.UTC)


def _firings(*seconds: int) -> list[Firing]:
    """Make stills at the given seconds after the start."""
    return [
        Firing(START + dt.timedelta(seconds=s), START + dt.timedelta(seconds=s)) for s in seconds
    ]


def test_a_gap_equal_to_the_interval_opens_a_sequence() -> None:
    firings = _firings(0, 29, 59)

    assert count_sequences(firings, dt.timedelta(seconds=30)) == 2


def test_a_clip_counts_its_gap_from_its_end() -> None:
    clip = Firing(START, START + dt.timedelta(seconds=40))
    still = _firings(60)[0]

    assert count_sequences([clip, still], dt.timedelta(seconds=30)) == 1


def test_a_still_inside_a_long_clip_keeps_the_reach_of_the_clip() -> None:
    clip = Firing(START, START + dt.timedelta(seconds=100))

    count = count_sequences([clip, *_firings(20, 110)], dt.timedelta(seconds=30))

    assert count == 1


def test_the_chart_adds_the_files_that_stand_alone_at_every_interval() -> None:
    firings = _firings(0, 10, 420)

    chart = chart_intervals(firings, 2)

    assert [c.sequence_count for c in chart] == [
        count_sequences(firings, i) + 2 for i in INTERVAL_CHART
    ]


def test_time_lapse_photos_make_one_sequence_each() -> None:
    assert count_sequences(_firings(0, 1, 2), None) == 3


@given(st.lists(st.integers(0, 10_000), min_size=1, max_size=40), st.integers(1, 600))
def test_a_wider_interval_never_makes_more_sequences(seconds: list[int], interval: int) -> None:
    firings = _firings(*seconds)

    narrow = count_sequences(firings, dt.timedelta(seconds=interval))
    wide = count_sequences(firings, dt.timedelta(seconds=interval + 1))

    assert 1 <= wide <= narrow <= len(firings)


def test_the_suggestion_is_the_middle_of_the_widest_stretch() -> None:
    # Bursts ten seconds inside and 400 seconds apart hold one count from 15 s to 300 s.
    firings = _firings(0, 10, 20, 420, 430, 840)

    chart = chart_intervals(firings, 0)

    assert [c.sequence_count for c in chart][:3] == [6, 6, 3]
    assert suggest_interval(chart) == dt.timedelta(seconds=60)


def test_the_first_of_two_equal_stretches_wins() -> None:
    chart = [
        IntervalSequenceCount(grouping_interval=i, sequence_count=1 if n < 2 else 2)
        for n, i in enumerate(INTERVAL_CHART[:4])
    ]

    assert suggest_interval(chart) == INTERVAL_CHART[0]
    assert suggest_interval([]) is None


def test_a_step_back_and_a_stretch_outside_the_period_are_jumps() -> None:
    period = Interval(START, START + dt.timedelta(days=30))
    times = [
        START + dt.timedelta(days=1),
        START + dt.timedelta(days=2),
        dt.datetime(2019, 1, 1, tzinfo=dt.UTC),
        dt.datetime(2019, 1, 1, tzinfo=dt.UTC),
        START + dt.timedelta(days=3),
        START + dt.timedelta(days=2, hours=20),
    ]

    jumps = clock_jumps(times, period)

    assert [(j.file_count, j.leaves_period) for j in jumps] == [(2, True), (1, False)]


def test_a_step_forward_inside_the_period_is_no_jump() -> None:
    period = Interval(START, None)

    assert not clock_jumps([START, START + dt.timedelta(days=9)], period)


def _tagged(make: str, seed: int) -> CardFile:
    """Make a file whose camera wrote a make, model X1 and serial SN1 into it."""
    file = invented_file(f"DCIM/100MEDIA/IMG_{seed:04d}.JPG", None, seed)
    tags = CameraTags(make=make, model="X1", serial_number="SN1")
    return dataclasses.replace(file, reading=dataclasses.replace(file.reading, camera=tags))


def test_the_photos_propose_what_most_carry_and_only_where_the_record_lacks_it() -> None:
    # The first and the last file each name a make that one file carries, so a preview that read
    # either of them would propose BETA or GAMMA.
    files = [_tagged("BETA", 1), _tagged("ACME", 2), _tagged("ACME", 3), _tagged("GAMMA", 4)]

    proposal = camera_proposal(files, CameraTags(model="X1", serial_number="SN1"))

    assert proposal == CameraMetadataProposal(make="ACME", model=None, serial_number=None)
    assert camera_proposal(files, CameraTags("ACME", "X1", "SN1")) is None
    assert camera_proposal([invented_file("A.JPG", None)], CameraTags()) is None


def test_a_field_where_most_photos_disagree_with_the_record_warns() -> None:
    # The first file agrees with the record and the last names a third make, so only the count of
    # every file finds ACME.
    files = [_tagged("BETA", 1), _tagged("ACME", 2), _tagged("ACME", 3), _tagged("GAMMA", 4)]

    warnings = metadata_warnings(files, CameraTags("BETA", "X1", None))

    assert warnings == (
        MetadataWarning(field=CameraMetadataField.MAKE, recorded="BETA", in_photos="ACME"),
    )


def test_a_file_without_a_serial_comes_from_no_other_camera() -> None:
    files = [invented_file("A.JPG", None)]

    assert from_other_camera(files, CameraTags(serial_number="SN1")) == []
    assert not metadata_warnings(files, CameraTags(serial_number="SN1"))


def test_files_group_only_when_they_share_a_name() -> None:
    files = [
        invented_file("DCIM/100MEDIA/06120001.JPG", None, 1),
        invented_file("DCIM/101MEDIA/06120001.JPG", None, 2),
        invented_file("DCIM/101MEDIA/06120002.JPG", None, 3),
    ]

    groups = same_name_groups(files)

    assert [(name, len(group)) for name, group in groups] == [("06120001.JPG", 2)]


def _visit(action: VisitAction, hours: int) -> CardVisit:
    """Make a visit of an invented station at the given hours after the start."""
    return CardVisit(
        visit=RETRIEVAL,
        action=action,
        moment=START + dt.timedelta(hours=hours),
        camera=CAMERA,
        deployment=DEPLOYMENT,
        deployment_state=DeploymentState.ACTIVE,
        station="ST01",
    )


def test_the_first_visit_after_the_first_photo_comes_first_and_a_serial_breaks_a_tie() -> None:
    placement, early, later = (
        _visit(VisitAction.PLACEMENT, 5),
        _visit(VisitAction.REVISION, -1),
        _visit(VisitAction.RETRIEVAL, 9),
    )
    tied = later.model_copy(update={"station": "ST02"})

    ordered = ordered_candidates(
        [(placement, START, ""), (early, START, ""), (tied, START, "B"), (later, START, "A")]
    )

    assert [v.station for v in ordered] == ["ST01", "ST02"]


def test_a_visit_at_the_moment_of_the_first_photo_may_take_the_card_out() -> None:
    retrieval = _visit(VisitAction.RETRIEVAL, 0)

    assert ordered_candidates([(retrieval, START, "")]) == [retrieval]
