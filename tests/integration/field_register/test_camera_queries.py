"""Integration tests of the camera queries over the register's real SQLite file (UC-12).

RegisterWorld opens the module's own file in the test's folder, and the commands write each row
through the record bus, so every query here reads rows that SQLite holds (D-1057).
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.camera_views import code_only_place
from pacha.field_register.domain import Station
from pacha.field_register.records import RecordWriter, entity_of
from pacha.field_register.tables import OwnerRow, StationRow
from pacha.shared_kernel.dtos import CameraRow, HeightBand, NewStation, Position, StationPlace
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    RegistrationOutcomeKind,
    RetrievalResult,
    Role,
    UndoRefusalReason,
    VisitAction,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import OwnerId, PersonId, StationId
from pacha.shared_kernel.values import CameraNames
from tests.contract_bindings.field_register.camera_events import (
    PLACED_AGAIN,
    TODAY,
    deployments_of,
    event,
    only_event,
    placed_again,
    retrieved,
    swapped,
)
from tests.contract_bindings.field_register.camera_queries import registered
from tests.contract_bindings.field_register.cameras import deleted, details, register
from tests.contract_bindings.field_register.scenes import placed
from tests.contract_bindings.field_register.surveys import EXPERT
from tests.support.field_register import (
    COORDINATOR,
    KEY,
    RegisterWorld,
    new_deployment,
    new_visit,
)

_READER: Final = PersonId(uuid.UUID(int=41))
"""A member who reads «Cámaras» without acting there, as every role but the coordinator does."""

_EXACT: Final = Position(latitude=-0.6132, longitude=-78.2871)
"""A station's exact place, which rounds to -0.61, -78.29 at the generalised precision (D-874)."""

_FAILED_ON: Final = dt.datetime(2026, 6, 2, 15, 0, tzinfo=dt.UTC)
"""When CAM 207 comes back from ST22 with a failure."""

_REPAIRED_LATE: Final = dt.date(2026, 6, 10)
"""The day that a coordinator first gives the repair by mistake, and then undoes."""

_REPAIRED_ON: Final = dt.date(2026, 6, 5)
"""The repair's real day, recorded again after the undo, earlier than the undone one."""


def test_an_expert_lists_the_cameras_with_the_station_code_and_no_owner(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        placed(world)
        world.service.create_camera(COORDINATOR, details("CAM 216", owner="Owl Ridge Trust"))

        listed = world.service.list_cameras(EXPERT, None, None)
        coordinator_sees = world.service.list_cameras(COORDINATOR, None, None)

        assert [(item.identifier, item.station, item.owner) for item in listed] == [
            ("CAM 207", "ST22", None),
            ("CAM 216", None, None),
        ]
        assert [item.owner for item in coordinator_sees] == [None, "Owl Ridge Trust"]


def test_a_table_row_of_a_deleted_cameras_identifier_waits_for_its_restore(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        deleted(world, "CAM 211")
        rows = [
            CameraRow(identifier=label, camera_make=None, camera_model=None, owner=None)
            for label in ("CAM 211", "CAM 214")
        ]

        world.service.create_cameras(COORDINATOR, rows)
        outcomes = world.service.list_registration_outcomes(COORDINATOR, ["CAM 211", "CAM 214"])

        assert [item.outcome for item in outcomes] == [
            RegistrationOutcomeKind.RESTORE_PROPOSED,
            RegistrationOutcomeKind.REGISTERED,
        ]
        assert world.service.list_cameras(COORDINATOR, None, None)[0].identifier == "CAM 214"


def test_a_live_holder_comes_before_the_deleted_camera_of_the_same_identifier(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        old = deleted(world)
        new = register(world, "CAM 203")

        holder = world.service.get_camera_holding_identifier(COORDINATOR, "CAM 203")
        offers = world.service.list_deleted_cameras(COORDINATOR)

        assert holder is not None
        assert (holder.camera, holder.deleted) == (new, False)
        assert [(offer.camera.camera, offer.needs_fix) for offer in offers] == [(old, True)]


@pytest.mark.parametrize(
    "role", [Role.EXPERT, Role.SPECIALIST, Role.ANNOTATOR, Role.ML_PRACTITIONER]
)
def test_another_role_reads_a_camera_without_its_owner_comment_reason_or_place(
    tmp_path: Path, role: Role
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.people[_READER] = frozenset({role})
        history = retrieved(world, camera_on=True)
        typed = details("CAM 207", owner="Owl Ridge Trust", comment="Strap mended in May")
        world.service.update_camera(COORDINATOR, history.camera, typed)
        withdrawn = event(CameraEventKind.WITHDRAWN_FROM_USE, reason="Lent to a partner")
        world.service.record_camera_event(COORDINATOR, history.camera, withdrawn)

        seen = world.service.get_camera(_READER, history.camera)
        coordinator_sees = world.service.get_camera(COORDINATOR, history.camera)

    assert (seen.owner, seen.comment) == (None, None)
    assert [item.reason for item in seen.events] == [None, None, None]
    assert [item.place for item in seen.deployments] == [code_only_place("ST22")]
    assert (coordinator_sees.owner, coordinator_sees.comment) == (typed.owner, typed.comment)
    assert coordinator_sees.events[-1].reason == "Lent to a partner"


def test_a_coordinator_reads_the_whole_place_of_a_cameras_station(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        camera, survey = world.camera(), world.survey()
        lookout = NewStation(code="ST24", location_name="Upper lookout", coordinates=_EXACT)
        world.place(new_deployment(camera, frozenset({survey}), place=lookout))
        (row,) = world.rows(StationRow)
        world.service.record_habitat(COORDINATOR, StationId(uuid.UUID(row.id)), "Montane forest")
        _record_height(world, 2140.0)

        profile = world.service.get_camera(COORDINATOR, camera)

    # A coordinator reads the generalised position and the band beside the exact values, which
    # only coordinators read (D-354, D-874); a station 2,140 m high lies in the band 2,000-2,500 m.
    assert [item.place for item in profile.deployments] == [
        StationPlace(
            code="ST24",
            generalised_position=Position(latitude=-0.61, longitude=-78.29),
            height_band=HeightBand(from_metres=2000, to_metres=2500),
            exact_coordinates=_EXACT,
            location_name="Upper lookout",
            height=2140.0,
            habitat="Montane forest",
        )
    ]


def test_a_camera_shows_its_events_and_deployments_in_order(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=True)
        placed_again(world, history)
        (second,) = [
            x.id for x in deployments_of(world, history.camera) if x.period.start == PLACED_AGAIN
        ]
        out = new_visit(
            VisitAction.RETRIEVAL, PLACED_AGAIN + dt.timedelta(days=10), camera_on=False
        )
        world.service.add_visit_by_hand(COORDINATOR, second, out)
        # Two events of one date follow their records' making time, so the clock moves on.
        world.clock.advance(dt.timedelta(minutes=5))
        failed = only_event(world, history.camera, CameraEventKind.RETRIEVED_AND_FAILED)
        world.service.change_retrieval_result(
            COORDINATOR, history.camera, failed, RetrievalResult.RETRIEVED_WORKING
        )

        profile = world.service.get_camera(COORDINATOR, history.camera)

    # The correction keeps the failed retrieval and adds a working one of the same date, made
    # later, so the history lists both before the correction of today (D-626).
    assert [(item.kind, item.correcting) for item in profile.events] == [
        (CameraEventKind.REGISTERED, False),
        (CameraEventKind.RETRIEVED_AND_WORKING, False),
        (CameraEventKind.RETRIEVED_AND_FAILED, False),
        (CameraEventKind.RETRIEVED_AND_WORKING, False),
        (CameraEventKind.CORRECTION, True),
    ]
    assert [item.corrected for item in profile.events] == [None, None, None, None, failed]
    assert [item.stands for item in profile.events] == [True, True, False, True, False]
    assert profile.events[2].event == failed
    assert len({item.event for item in profile.events}) == len(profile.events)
    assert [item.deployment for item in profile.deployments] == [history.deployment, second]


def test_a_repair_recorded_again_on_an_earlier_day_stands_after_the_undone_one(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        scene = placed(world)
        out = new_visit(VisitAction.RETRIEVAL, _FAILED_ON, camera_on=False)
        world.service.add_visit_by_hand(COORDINATOR, scene.deployment, out)
        late, again = (event(CameraEventKind.REPAIRED, x) for x in (_REPAIRED_LATE, _REPAIRED_ON))
        world.service.record_camera_event(COORDINATOR, scene.camera, late)
        wrong = only_event(world, scene.camera, CameraEventKind.REPAIRED)
        world.service.undo_last_camera_event(COORDINATOR, scene.camera, wrong)
        world.service.record_camera_event(COORDINATOR, scene.camera, again)

        profile = world.service.get_camera(COORDINATOR, scene.camera)

    # The history follows the dates, so the repair of 5 June sorts before the undone repair of
    # 10 June; only the link of the correction tells which repair stands (UC-12 E4, D-622).
    assert [(item.kind, item.stands) for item in profile.events] == [
        (CameraEventKind.REGISTERED, True),
        (CameraEventKind.RETRIEVED_AND_FAILED, True),
        (CameraEventKind.REPAIRED, True),
        (CameraEventKind.REPAIRED, False),
        (CameraEventKind.CORRECTION, False),
    ]
    assert [item.date for item in profile.events[1:]] == [
        _FAILED_ON.date(),
        _REPAIRED_ON,
        _REPAIRED_LATE,
        TODAY,
    ]
    assert profile.events[3].event == wrong
    assert profile.events[-1].corrected == wrong


def test_an_expert_meets_a_refusal_when_she_filters_the_cameras_by_owner(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        world.people[EXPERT] = frozenset({Role.EXPERT})
        world.service.create_camera(COORDINATOR, details("CAM 216", owner="Owl Ridge Trust"))
        owner = OwnerId(uuid.UUID(world.rows(OwnerRow)[0].id))

        with pytest.raises(InvalidInputError) as refused:
            world.service.list_cameras(EXPERT, None, owner)
        listed = world.service.list_cameras(COORDINATOR, None, owner)

    assert refused.value.location == "owner"
    assert [item.identifier for item in listed] == ["CAM 216"]


def test_the_refusal_of_e9_offers_no_change_of_the_retrievals_result(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history = retrieved(world, camera_on=True)
        placed_again(world, history)

        refusal = world.service.get_undo_refusal(COORDINATOR, history.camera)

    assert refusal.reason is UndoRefusalReason.LATER_DEPLOYMENT
    assert refusal.later_deployment.start == PLACED_AGAIN
    assert not refusal.offers_result_change


def test_the_undo_of_a_swap_deletes_the_newer_deployment_that_holds_no_media(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        history, replacing = swapped(world)

        preview = world.service.get_undo_preview(COORDINATOR, history.camera)

    assert preview.newer_deployment is not None
    assert preview.newer_deployment.deployment == replacing
    assert preview.reopens_deployment
    assert preview.offers_result_change


def test_a_proposal_leaves_out_the_make_that_the_camera_already_records(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        registered(world, details("CAM 201", camera_make="Bushnell", camera_model="119938C"))
        camera = registered(world, details("CAM 213", camera_make="Bushnell"))
        world.photo_names.names[camera] = CameraNames(
            camera_make="BUSHNELL", camera_model="119938C", serial_number=None, card="ST11_R2"
        )

        proposal = world.service.get_make_model_proposal(COORDINATOR, camera)

    assert proposal is not None
    assert (proposal.camera_make, proposal.camera_model) == (None, "119938C")


def test_a_proposal_leaves_out_the_model_that_the_camera_already_records(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        # A camera that records its model records its make too (D-623), so the model's half of
        # the rule shows on a camera that lacks only its serial number (UC-12 V6.1, D-351).
        given = details("CAM 214", camera_make="Bushnell", camera_model="119938C")
        camera = registered(world, given)
        world.photo_names.names[camera] = CameraNames(
            camera_make="BUSHNELL", camera_model="119938C", serial_number="SN-4471", card="ST11_R3"
        )

        proposal = world.service.get_make_model_proposal(COORDINATOR, camera)

    assert proposal is not None
    assert (proposal.camera_make, proposal.camera_model, proposal.serial_number) == (
        None,
        None,
        "SN-4471",
    )


def test_a_proposal_leaves_out_the_serial_number_that_the_camera_already_records(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        registered(world, details("CAM 201", camera_make="Bushnell", camera_model="119938C"))
        given = details("CAM 215", camera_make="Bushnell", serial_number="SN-1002")
        camera = registered(world, given)
        world.photo_names.names[camera] = CameraNames(
            camera_make="BUSHNELL", camera_model="119938C", serial_number="SN-4471", card="ST11_R4"
        )

        proposal = world.service.get_make_model_proposal(COORDINATOR, camera)

    assert proposal is not None
    assert (proposal.camera_make, proposal.camera_model, proposal.serial_number) == (
        None,
        "119938C",
        None,
    )


def test_a_camera_that_records_every_name_gets_no_proposal(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        given = details(
            "CAM 217", camera_make="Bushnell", camera_model="119938C", serial_number="SN-1002"
        )
        camera = registered(world, given)
        world.photo_names.names[camera] = CameraNames(
            camera_make="BUSHNELL", camera_model="119938C", serial_number="SN-4471", card="ST11_R5"
        )

        proposal = world.service.get_make_model_proposal(COORDINATOR, camera)

    assert proposal is None


def _record_height(world: RegisterWorld, metres: float) -> None:
    """Record the height of the world's one station, which no command of the register sets yet.

    The revised station goes through the record bus, as a coordinator's own record would, so
    get_camera reads the height from the register's file (D-1057).
    """
    (row,) = world.rows(StationRow)
    with world.own.bound():
        station = entity_of(Station, row)
    revised = dataclasses.replace(station, altitude_metres=metres)
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, revised)
