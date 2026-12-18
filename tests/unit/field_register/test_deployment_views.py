"""Unit tests of the rules that shape what the screens of Manage deployments show (UC-13)."""

import dataclasses
import datetime as dt
import uuid
from typing import Any

import pytest

from pacha.field_register.deployment_views import (
    camera_settings_of,
    detection_geometry_of,
    effort_exclusions,
    generalised_place,
    group_of,
    nights_between_not_counted,
    period_gone_with_camera,
    proposed_end,
    proposed_end_before_camera_event,
    reopen_offered,
    restore_conflict_list,
    undo_changes,
)
from pacha.field_register.domain import (
    Camera,
    Deployment,
    PeriodWithoutWork,
    PeriodWithoutWorkId,
    StandingRestore,
    Station,
    Visit,
)
from pacha.field_register.reactions import WorkedWithoutData
from pacha.shared_kernel.dtos import (
    CameraStatus,
    DeploymentSummary,
    DetectionGeometry,
    EffortExclusion,
    HeightBand,
    Period,
    Position,
    RestoreFixes,
)
from pacha.shared_kernel.enumerations import (
    CameraState,
    CardProblem,
    DeploymentState,
    EffortExclusionKind,
    EndCause,
    PeriodOrigin,
    RestoreConflictKind,
    RetrievalResult,
    VisitAction,
)
from pacha.shared_kernel.identifiers import (
    CameraEventId,
    CardId,
    DeploymentId,
    OrganisationId,
)
from pacha.shared_kernel.values import Interval

_ORGANISATION = OrganisationId(uuid.UUID(int=7))
_ZONE = dt.timedelta(hours=-5)
_HERE = Position(latitude=-0.61, longitude=-78.29)


def _at(month: int, day: int, hour: int = 14) -> dt.datetime:
    return dt.datetime(2026, month, day, hour, 30, tzinfo=dt.UTC)


def _deployment(
    camera: str,
    start: dt.datetime,
    end: dt.datetime | None = None,
    *,
    station: Station | None = None,
    **changes: object,
) -> Deployment:
    """Give a deployment of the camera at ST22, from the start to the end given."""
    here = station or _STATION
    made = Deployment.create(
        f"ST22 {camera} {start.date()}",
        Interval(start, end),
        _ZONE,
        _camera_of(camera),
        here,
    )
    return dataclasses.replace(made, **changes)  # type: ignore[arg-type]  # A test sets any field.


_STATION = Station.create("ST22", _ORGANISATION)
_CAMERAS: dict[str, Camera] = {}


def _camera_of(identifier: str) -> Camera:
    """Give the same camera for the same label, as the register holds one row for each."""
    return _CAMERAS.setdefault(identifier, Camera.create(identifier, _ORGANISATION))


def test_an_expert_sees_the_station_s_code_position_and_band_but_never_its_exact_place() -> None:
    place = generalised_place(
        "ST04",
        generalised=Position(latitude=-0.61, longitude=-78.29),
        protected=False,
        altitude_metres=3620.0,
    )

    assert (place.code, place.generalised_position) == (
        "ST04",
        Position(latitude=-0.61, longitude=-78.29),
    )
    assert place.height_band == HeightBand(from_metres=3500, to_metres=4000)
    assert (place.exact_coordinates, place.location_name, place.height, place.habitat) == (
        None,
        None,
        None,
        None,
    )


def test_a_protected_station_shows_its_position_at_about_11_km() -> None:
    place = generalised_place(
        "ST04",
        generalised=Position(latitude=-0.61, longitude=-78.29),
        protected=True,
        altitude_metres=None,
    )

    assert place.generalised_position == Position(latitude=-0.6, longitude=-78.3)


def test_a_protected_station_without_a_position_shows_none() -> None:
    place = generalised_place("ST04", generalised=None, protected=True, altitude_metres=None)

    assert place.generalised_position is None


def test_a_station_without_an_altitude_shows_no_band() -> None:
    place = generalised_place("ST04", generalised=None, protected=False, altitude_metres=None)

    assert (place.height_band, place.generalised_position) == (None, None)


def test_a_deployment_without_settings_shows_a_delay_of_zero_and_no_capture_setting() -> None:
    settings = camera_settings_of(_deployment("CAM 207", _at(5, 15)))

    assert (settings.camera_delay, settings.capture_setting) == (dt.timedelta(0), "")


def test_a_deployment_with_settings_shows_them() -> None:
    given = _deployment(
        "CAM 207", _at(5, 15), camera_delay=dt.timedelta(seconds=30), capture_setting="3 photos"
    )

    settings = camera_settings_of(given)

    assert (settings.camera_delay, settings.capture_setting) == (
        dt.timedelta(seconds=30),
        "3 photos",
    )


def test_a_deployment_measured_whole_shows_its_geometry_with_the_calibration() -> None:
    measured = _deployment(
        "CAM 207",
        _at(5, 15),
        detection_distance=4.5,
        camera_height=1.2,
        camera_tilt=-10.0,
        camera_heading=180.0,
        angle_of_view_degrees=42.0,
        marked_area_square_metres=6.5,
    )

    assert detection_geometry_of(measured) == DetectionGeometry(
        distance=4.5,
        height=1.2,
        tilt=-10.0,
        heading=180.0,
        angle_of_view_degrees=42.0,
        marked_area_square_metres=6.5,
    )


@pytest.mark.parametrize(
    "missing", ["detection_distance", "camera_height", "camera_tilt", "camera_heading"]
)
def test_a_deployment_that_lacks_one_measure_shows_no_geometry(missing: str) -> None:
    whole: dict[str, Any] = {
        "detection_distance": 4.5,
        "camera_height": 1.2,
        "camera_tilt": -10.0,
        "camera_heading": 180.0,
    }
    whole[missing] = None

    deployment = _deployment("CAM 207", _at(5, 15), **whole)

    assert detection_geometry_of(deployment) is None


def _idle(start: dt.datetime, end: dt.datetime | None, reason: str | None) -> PeriodWithoutWork:
    return PeriodWithoutWork(
        id=PeriodWithoutWorkId(uuid.uuid4()),
        period=Interval(start, end),
        origin=PeriodOrigin.RECORDED_BY_HAND,
        reason=reason,
        nights=0,
        deployment=DeploymentId(uuid.uuid4()),
        found_at=None,
    )


def test_the_exclusions_come_in_the_order_of_their_days_with_their_kind_and_reason() -> None:
    # The local day of 05:00 UTC is the same day at UTC-5. The period without work comes first in
    # time, though its kind sorts after the card's, so only the days give this order.
    idle = _idle(_at(7, 2, 5), _at(8, 27, 5), "La cámara se cayó")
    card = WorkedWithoutData(
        card=CardId(uuid.uuid4()),
        kind=CardProblem.UNREADABLE,
        period=Interval(_at(9, 20, 5), _at(9, 27, 5)),
        nights=7,
    )

    shown = effort_exclusions([idle], [card], _ZONE)

    assert shown == (
        EffortExclusion(
            kind=EffortExclusionKind.PERIOD_WITHOUT_WORK,
            period=Period(start=dt.date(2026, 7, 2), end=dt.date(2026, 8, 27)),
            reason="La cámara se cayó",
        ),
        EffortExclusion(
            kind=EffortExclusionKind.NIGHTS_WORKED_WITHOUT_DATA,
            period=Period(start=dt.date(2026, 9, 20), end=dt.date(2026, 9, 27)),
            reason=CardProblem.UNREADABLE.value,
        ),
    )


def test_an_open_period_without_work_shows_its_first_day_twice() -> None:
    (only,) = effort_exclusions([_idle(_at(9, 20, 5), None, None)], [], _ZONE)

    assert only.period == Period(start=dt.date(2026, 9, 20), end=dt.date(2026, 9, 20))


def test_a_period_starts_on_the_local_day_not_the_utc_day() -> None:
    # 02:00 UTC on 20 September is 21:00 on 19 September at UTC-5.
    early = _idle(_at(9, 20, 2), _at(9, 27, 5), None)

    (only,) = effort_exclusions([early], [], _ZONE)

    assert only.period.start == dt.date(2026, 9, 19)


def test_a_period_ends_on_the_local_day_not_the_utc_day() -> None:
    # 02:00 UTC on 27 September is 21:00 on 26 September at UTC-5.
    late = _idle(_at(9, 20, 5), _at(9, 27, 2), None)

    (only,) = effort_exclusions([late], [], _ZONE)

    assert only.period.end == dt.date(2026, 9, 26)


def _visit(deployment: Deployment, moment: dt.datetime, *, card_out: bool = False) -> Visit:
    """Give a revision of the deployment, one that takes a card out when asked."""
    taken = CardId(uuid.uuid4()) if card_out else None
    return Visit.create(
        moment, VisitAction.REVISION, deployment, camera_on=True, card_taken_out=taken
    )


def _lost(cause: EndCause | None) -> Deployment:
    """Give CAM 212's deployment, from 4 February to 27 August, ended by the cause given."""
    return _deployment("CAM 212", _at(2, 4), _at(8, 27), end_cause=cause)


def test_the_card_that_went_with_a_stolen_camera_marks_the_nights_since_the_last_card_out() -> None:
    deployment = _lost(EndCause.STOLEN)
    visits = [_visit(deployment, _at(7, 2), card_out=True), _visit(deployment, _at(8, 27))]

    gone = period_gone_with_camera(deployment, visits)

    assert gone == Interval(_at(7, 2), _at(8, 27))


@pytest.mark.parametrize("cause", [EndCause.LOST, EndCause.NOT_FOUND_AT_A_VISIT])
def test_a_camera_that_was_lost_or_not_found_takes_its_card_too(cause: EndCause) -> None:
    deployment = _lost(cause)

    gone = period_gone_with_camera(deployment, [_visit(deployment, _at(7, 2), card_out=True)])

    assert gone == Interval(_at(7, 2), _at(8, 27))


def test_a_deployment_that_no_visit_took_a_card_out_of_loses_the_card_of_its_placement() -> None:
    deployment = _lost(EndCause.STOLEN)

    gone = period_gone_with_camera(deployment, [_visit(deployment, _at(7, 2))])

    assert gone == Interval(_at(2, 4), _at(8, 27))


def test_the_latest_visit_that_took_a_card_out_starts_the_period_whatever_the_order_given() -> None:
    deployment = _lost(EndCause.STOLEN)
    earlier = _visit(deployment, _at(5, 10), card_out=True)
    later = _visit(deployment, _at(7, 2), card_out=True)

    gone = period_gone_with_camera(deployment, [later, earlier])

    assert gone == Interval(_at(7, 2), _at(8, 27))


def test_a_card_taken_out_on_the_last_day_verified_working_leaves_no_night() -> None:
    deployment = _lost(EndCause.STOLEN)

    gone = period_gone_with_camera(deployment, [_visit(deployment, _at(8, 27), card_out=True)])

    assert gone is None


def test_a_visit_after_the_end_does_not_move_the_start_past_it() -> None:
    deployment = _lost(EndCause.STOLEN)
    after = _visit(deployment, _at(9, 5), card_out=True)

    gone = period_gone_with_camera(deployment, [after])

    assert gone == Interval(_at(2, 4), _at(8, 27))


@pytest.mark.parametrize(
    "cause",
    [None, EndCause.RETRIEVED_AND_WORKING, EndCause.RETRIEVED_AND_FAILED, EndCause.SWAPPED],
)
def test_a_deployment_that_did_not_end_by_a_loss_marks_no_card_gone(cause: EndCause | None) -> None:
    deployment = _lost(cause)

    assert (
        period_gone_with_camera(deployment, [_visit(deployment, _at(7, 2), card_out=True)]) is None
    )


def test_an_open_deployment_marks_no_card_gone() -> None:
    open_one = _deployment("CAM 212", _at(2, 4), None, end_cause=EndCause.LOST)

    assert period_gone_with_camera(open_one, []) is None


def test_the_card_gone_with_a_camera_shows_as_nights_worked_without_data() -> None:
    gone = Interval(_at(7, 2, 5), _at(8, 27, 5))

    (only,) = effort_exclusions([], [], _ZONE, gone)

    assert only == EffortExclusion(
        kind=EffortExclusionKind.NIGHTS_WORKED_WITHOUT_DATA,
        period=Period(start=dt.date(2026, 7, 2), end=dt.date(2026, 8, 27)),
        reason=CardProblem.LOST.value,
    )


def _linked(*deployments: Deployment) -> list[Deployment]:
    """Link each deployment to the one before it, as join_deployment_group does."""
    linked = [deployments[0]]
    for later in deployments[1:]:
        linked.append(dataclasses.replace(later, previous=linked[-1].id))
    return linked


def test_a_group_runs_from_the_first_deployment_to_the_last_in_the_order_of_time() -> None:
    chain = _linked(
        _deployment("CAM 207", _at(5, 15), _at(5, 25)),
        _deployment("CAM 216", _at(6, 1), _at(6, 10)),
        _deployment("CAM 208", _at(6, 12)),
    )
    first, second, third = chain[0], chain[1], chain[2]
    unlinked = _deployment("CAM 209", _at(6, 3), _at(6, 4))

    for chosen in (first, second, third):
        group = group_of(chosen.id, [third, unlinked, first, second])

        assert [x.id for x in group] == [first.id, second.id, third.id]


def test_a_deployment_that_no_other_links_stands_alone() -> None:
    alone = _deployment("CAM 207", _at(5, 15), _at(5, 25))
    other = _deployment("CAM 216", _at(6, 1))

    assert [x.id for x in group_of(alone.id, [alone, other])] == [alone.id]


def test_a_link_to_a_deployment_that_is_not_at_the_station_ends_the_chain() -> None:
    gone = _deployment("CAM 207", _at(5, 15), _at(5, 25))
    later = dataclasses.replace(_deployment("CAM 216", _at(6, 1)), previous=gone.id)

    assert [x.id for x in group_of(later.id, [later])] == [later.id]


def test_the_nights_between_two_deployments_count_in_no_effort() -> None:
    # CAM 212 ended on 27 August and CAM 206 starts on 19 October: 53 nights (UC-13 V1.4).
    earlier = _deployment("CAM 212", _at(2, 4), _at(8, 27))
    later = _deployment("CAM 206", _at(10, 19))

    assert nights_between_not_counted([earlier, later]) == 53


def test_a_deployment_that_has_not_ended_leaves_no_gap_after_it() -> None:
    running = _deployment("CAM 212", _at(2, 4))
    later = _deployment("CAM 206", _at(10, 19))

    assert nights_between_not_counted([running, later]) == 0


def test_a_deployment_that_starts_before_the_last_one_ended_leaves_no_negative_gap() -> None:
    earlier = _deployment("CAM 212", _at(2, 4), _at(8, 27))
    overlapping = _deployment("CAM 206", _at(8, 20))

    assert nights_between_not_counted([earlier, overlapping]) == 0


def test_the_gaps_of_a_group_add_up() -> None:
    first = _deployment("CAM 207", _at(5, 15), _at(5, 25))
    second = _deployment("CAM 216", _at(6, 1), _at(6, 10))
    third = _deployment("CAM 208", _at(6, 12))

    assert nights_between_not_counted([first, second, third]) == 7 + 2


def test_the_gaps_around_a_deployment_that_has_not_ended_still_count() -> None:
    ended = _deployment("CAM 207", _at(5, 15), _at(5, 25))
    running = _deployment("CAM 216", _at(6, 1))
    later = _deployment("CAM 208", _at(6, 12), _at(6, 20))
    last = _deployment("CAM 209", _at(6, 25))

    # The 7 nights between the first two and the 5 between the last two count; the running
    # deployment leaves none after it.
    assert nights_between_not_counted([ended, running, later, last]) == 7 + 5


_EVENT = CameraEventId(uuid.uuid4())


def _swap() -> tuple[Deployment, Deployment]:
    """Give CAM 210's deployment that a swap ended, and CAM 208's that it started, at ST13."""
    ended = _deployment("CAM 210", _at(5, 15), _at(10, 19), ending_event=_EVENT)
    started = dataclasses.replace(
        _deployment("CAM 208", _at(10, 19, 15)), previous=ended.id, station=ended.station
    )
    return started, ended


def _offered(started: Deployment, ended: Deployment | None, **given: object) -> bool:
    keywords: dict[str, object] = {
        "deployment": started,
        "media_count": 0,
        "replaced": ended,
        "last_event_of_replaced_camera": _EVENT,
        "replaced_camera_free": True,
    }
    return reopen_offered(**{**keywords, **given})  # type: ignore[arg-type]  # A test overrides one.


def test_the_offer_stands_for_a_swap_of_the_same_day_with_no_media_and_no_later_event() -> None:
    started, ended = _swap()

    assert _offered(started, ended)


def test_media_in_the_deployment_withdraw_the_offer() -> None:
    started, ended = _swap()

    assert not _offered(started, ended, media_count=1)


def test_a_deployment_that_replaced_none_makes_no_offer() -> None:
    started, _ = _swap()

    assert not _offered(started, None)


def test_a_deleted_replaced_deployment_is_not_offered() -> None:
    started, ended = _swap()
    gone = dataclasses.replace(ended, deleted_at=_at(10, 19))

    assert not _offered(started, gone)


def test_a_deployment_of_the_same_camera_is_no_replacement() -> None:
    started, ended = _swap()
    same = dataclasses.replace(started, camera=ended.camera)

    assert not _offered(same, ended)


def test_a_deployment_at_another_station_is_no_replacement() -> None:
    started, ended = _swap()
    elsewhere = dataclasses.replace(started, station=Station.create("ST99", _ORGANISATION).id)

    assert not _offered(elsewhere, ended)


def test_a_replaced_deployment_that_never_ended_is_not_offered() -> None:
    started, ended = _swap()
    open_ended = dataclasses.replace(ended, period=Interval(ended.period.start, None))

    assert not _offered(started, open_ended)


def test_a_replaced_deployment_without_an_ending_event_is_not_offered() -> None:
    started, ended = _swap()
    unended = dataclasses.replace(ended, ending_event=None)

    assert not _offered(started, unended, last_event_of_replaced_camera=None)


def test_a_replacement_of_another_day_is_not_offered() -> None:
    started, ended = _swap()
    next_day = dataclasses.replace(started, period=Interval(_at(10, 20), None))

    assert not _offered(next_day, ended)


def test_a_replaced_camera_that_went_out_again_withdraws_the_offer() -> None:
    started, ended = _swap()

    assert not _offered(started, ended, replaced_camera_free=False)


def test_an_event_of_the_replaced_camera_since_the_swap_withdraws_the_offer() -> None:
    started, ended = _swap()

    assert not _offered(started, ended, last_event_of_replaced_camera=CameraEventId(uuid.uuid4()))


def _summary(start: dt.datetime) -> DeploymentSummary:
    return DeploymentSummary(
        deployment=DeploymentId(uuid.uuid4()),
        code="ST22 CAM 216 2026-10-10",
        camera=None,
        station=_STATION.id,
        place=None,
        start=start,
        end=None,
        state=DeploymentState.ACTIVE,
        trap_nights=None,
    )


def test_the_proposed_end_is_where_the_blocking_deployment_starts() -> None:
    fix = proposed_end(_summary(_at(10, 10)), _at(1, 8))

    assert fix == RestoreFixes(
        ended_at=_at(10, 10),
        retrieval_result=RetrievalResult.RETRIEVED_WORKING,
        new_readable_code=None,
    )


def test_no_end_is_proposed_without_a_blocking_deployment() -> None:
    assert proposed_end(None, _at(1, 8)) is None


@pytest.mark.parametrize("blocking_start", [_at(1, 8), _at(1, 7)])
def test_no_end_is_proposed_when_the_blocking_deployment_starts_no_later(
    blocking_start: dt.datetime,
) -> None:
    assert proposed_end(_summary(blocking_start), _at(1, 8)) is None


def _status() -> CameraStatus:
    return CameraStatus(
        camera=_camera_of("PF 1702").id,
        state=CameraState.DEPLOYED,
        station="ST19",
        since=dt.date(2026, 10, 10),
    )


def test_each_conflict_of_a_restore_names_what_the_screen_needs_and_its_fix() -> None:
    deleted = _deployment("PF 1702", _at(1, 8))
    blocking = _summary(_at(10, 10))

    items = restore_conflict_list(
        [
            RestoreConflictKind.CAMERA_UNAVAILABLE,
            RestoreConflictKind.PERIOD_OVERLAP,
            RestoreConflictKind.IDENTIFIER_TAKEN,
        ],
        deployment=deleted,
        taken_codes={deleted.code},
        camera_status=_status(),
        blocking=blocking,
    )

    camera, overlap, code = items[0], items[1], items[2]
    end = proposed_end(blocking, deleted.period.start)
    assert (camera.camera_status, camera.conflicting_deployment, camera.proposed_fix) == (
        _status(),
        None,
        end,
    )
    assert (overlap.camera_status, overlap.conflicting_deployment, overlap.proposed_fix) == (
        None,
        blocking,
        end,
    )
    assert code.proposed_fix == RestoreFixes(
        ended_at=None, retrieval_result=None, new_readable_code=f"{deleted.code}-2"
    )
    assert (code.camera_status, code.conflicting_deployment) == (None, None)


def _standing_nowhere(since: dt.date | None) -> CameraStatus:
    """Give the state of a camera that stands at no station, since its last event."""
    return CameraStatus(
        camera=_camera_of("PF 1702").id, state=CameraState.RETIRED, station=None, since=since
    )


def test_the_end_before_a_camera_event_is_the_last_moment_of_the_day_before_it() -> None:
    # The camera's last event fell on 12 October: its deployment ends at the close of 11 October at
    # UTC-5, which is 04:59:59.999 UTC on 12 October.
    deleted = _deployment("PF 1702", _at(1, 8))

    fix = proposed_end_before_camera_event(deleted, _standing_nowhere(dt.date(2026, 10, 12)))

    assert fix == RestoreFixes(
        ended_at=dt.datetime(2026, 10, 12, 4, 59, 59, 999000, tzinfo=dt.UTC),
        retrieval_result=RetrievalResult.RETRIEVED_WORKING,
        new_readable_code=None,
    )


@pytest.mark.parametrize(
    ("event_day", "proposed"), [(dt.date(2026, 1, 8), False), (dt.date(2026, 1, 9), True)]
)
def test_no_end_is_proposed_before_an_event_of_the_first_day(
    event_day: dt.date, *, proposed: bool
) -> None:
    # The deployment starts at 09:30 on 8 January; the end of 8 January lies after it, and the end
    # of 7 January, the day before an event of 8 January, lies before it.
    deleted = _deployment("PF 1702", _at(1, 8))

    fix = proposed_end_before_camera_event(deleted, _standing_nowhere(event_day))

    assert (fix is not None) is proposed


def test_no_end_is_proposed_that_would_equal_the_start() -> None:
    # The deployment starts at the last millisecond of 11 October at UTC-5, which is where the end
    # before an event of 12 October would fall: a deployment of no length.
    last_moment = dt.datetime(2026, 10, 12, 4, 59, 59, 999000, tzinfo=dt.UTC)
    deleted = _deployment("PF 1702", last_moment)

    assert (
        proposed_end_before_camera_event(deleted, _standing_nowhere(dt.date(2026, 10, 12))) is None
    )


def test_no_end_is_proposed_before_the_event_of_a_camera_that_stands_at_a_station() -> None:
    # The state gives the day the camera was placed at ST19, which is no event that an end can
    # precede: a blocking deployment is what stands in the way.
    deleted = _deployment("PF 1702", _at(1, 8))

    assert proposed_end_before_camera_event(deleted, _status()) is None


def test_no_end_is_proposed_before_the_event_of_a_camera_whose_state_gives_no_date() -> None:
    deleted = _deployment("PF 1702", _at(1, 8))

    assert proposed_end_before_camera_event(deleted, _standing_nowhere(None)) is None


def test_the_camera_conflict_proposes_the_end_before_its_event_and_the_overlap_none() -> None:
    deleted = _deployment("PF 1702", _at(1, 8))
    earlier = _summary(_at(1, 7))

    items = restore_conflict_list(
        [RestoreConflictKind.CAMERA_UNAVAILABLE, RestoreConflictKind.PERIOD_OVERLAP],
        deployment=deleted,
        taken_codes=set(),
        camera_status=_standing_nowhere(dt.date(2026, 10, 12)),
        blocking=earlier,
    )

    camera, overlap = items[0], items[1]
    assert camera.proposed_fix == proposed_end_before_camera_event(
        deleted, _standing_nowhere(dt.date(2026, 10, 12))
    )
    assert camera.proposed_fix is not None
    assert overlap.proposed_fix is None


def test_the_end_where_a_blocking_deployment_starts_comes_before_the_end_before_the_event() -> None:
    deleted = _deployment("PF 1702", _at(1, 8))
    blocking = _summary(_at(9, 1))

    items = restore_conflict_list(
        [RestoreConflictKind.CAMERA_UNAVAILABLE],
        deployment=deleted,
        taken_codes=set(),
        camera_status=_standing_nowhere(dt.date(2026, 10, 12)),
        blocking=blocking,
    )

    assert items[0].proposed_fix == proposed_end(blocking, deleted.period.start)


def _standing(deployment: Deployment, **changes: object) -> StandingRestore:
    made = StandingRestore(
        deleted_at=_at(10, 6),
        period_end=deployment.period.end,
        code=deployment.code,
        state=DeploymentState.ACTIVE,
        end_cause=None,
        ending_event=None,
        restore_event=None,
        restore_period=None,
    )
    return dataclasses.replace(made, **changes)  # type: ignore[arg-type]  # A test sets any field.


def test_an_undo_that_changes_nothing_but_the_deletion_names_only_it() -> None:
    restored = _deployment("PF 1702", _at(1, 8))

    assert undo_changes(_standing(restored), restored) == ("deleted_again",)


def test_an_undo_gives_back_the_open_end_and_the_old_code() -> None:
    restored = _deployment("PF 1702", _at(1, 8), _at(10, 6))
    standing = _standing(restored, period_end=None, code="ST18 PF 1702 2026-01-08")

    assert undo_changes(standing, restored) == (
        "deleted_again",
        "end_returns_open",
        "code_returns:ST18 PF 1702 2026-01-08",
    )


def test_an_undo_gives_back_the_end_the_deployment_had_by_its_local_day() -> None:
    restored = _deployment("PF 1702", _at(1, 8), _at(10, 6))
    # 02:00 UTC on 9 October is 21:00 on 8 October at UTC-5.
    standing = _standing(restored, period_end=dt.datetime(2026, 10, 9, 2, 0, tzinfo=dt.UTC))

    assert undo_changes(standing, restored) == ("deleted_again", "end_returns:2026-10-08")
