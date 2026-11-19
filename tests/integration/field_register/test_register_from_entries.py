"""A deployment registered from Epicollect entries, and the cards that Media imports into it.

The tests run on the real SQLite file of the module and, for the second computer, on a real signed
record file. Media's Card records carry the card's row, one key per column of pacha.media.tables,
as Media's records do (D-1056).
"""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.domain import Camera, Deployment, PeriodWithoutWork, Station
from pacha.field_register.records import (
    COORDINATOR_RECORD_TYPES,
    RecordWriter,
    RowHandler,
    entity_of,
)
from pacha.field_register.tables import (
    CameraEventRow,
    CameraRow,
    DeploymentRow,
    EpicollectEntryRow,
    PeriodWithoutWorkRow,
    VisitRow,
)
from pacha.shared_kernel.enumerations import CameraEventKind, DeploymentState, VisitAction
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import CardId, DeploymentId, StationId, VisitId
from pacha.shared_kernel.record_files import FirstLine, write_record_file
from pacha.shared_kernel.records import Record, Verdict, decode_record, encode_record, make_record
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import OwnerFile
from tests.support.bus import arrival
from tests.support.field_register import (
    COORDINATOR,
    HERE,
    KEY,
    NOW,
    ORGANISATION,
    UTC_MINUS_5,
    RegisterWorld,
    entry,
    new_deployment,
    new_visit,
    typed_time,
)
from tests.support.field_register_reactions import Placed, copy, medium
from tests.support.records import signer_for_test

PLACED: Final = typed_time(2026, 2, 27, 9, 15)
REVISED: Final = typed_time(2026, 3, 28, 10, 0)
RETRIEVED: Final = typed_time(2026, 7, 2, 11, 30)
CARD_R1: Final = CardId(uuid.UUID(int=31))
CARD_R2: Final = CardId(uuid.UUID(int=32))
UTC_MINUS_4: Final = dt.timedelta(hours=-4)


def _register(world: RegisterWorld, *, retrieved: bool = True) -> dict[VisitAction, VisitId]:
    """Register CAM 207 at a new station from its entries, and give its visits by action."""
    surveys = frozenset({world.survey()})
    station = world.station_of(world.deployment(world.camera("CAM 301"), surveys))
    _register_at(world, station, retrieved=retrieved)
    rows = world.rows(VisitRow, VisitRow.deployment == _deployment(world).id)
    return {VisitAction(row.action): VisitId(uuid.UUID(row.id)) for row in rows}


def _register_at(world: RegisterWorld, station: StationId, *, retrieved: bool = True) -> None:
    """Register CAM 207 at a listed station from its placement, a revision and its retrieval."""
    entries = [entry(1, VisitAction.PLACEMENT, PLACED), entry(2, VisitAction.REVISION, REVISED)]
    if retrieved:
        entries.append(entry(3, VisitAction.RETRIEVAL, RETRIEVED))
    chosen = world.epicollect.add(*entries)
    world.service.register_deployment_from_entries(COORDINATOR, station, chosen)


def _write(world: RegisterWorld, *entities: Camera | Deployment | Station) -> None:
    """Write the records of objects that another act made, as the register's commands do."""
    RecordWriter(world.outbox, world.clock, KEY).append(COORDINATOR, *entities)


def _card(world: RegisterWorld, card: CardId, visit: VisitId | None) -> Record:
    """Make Media's record of a card taken out at a visit, with the columns of its row."""
    return make_record(
        world.clock,
        record_type="Card",
        version=1,
        author=COORDINATOR,
        key=KEY,
        body={
            "id": str(card),
            "label": "ST22_R1",
            "grouping_interval": 30_000_000,
            "imported_at": None,
            "period": '{"start": null, "end": null}',
            "times_confirmed": 1,
            "awaits_answer": 0,
            "backed_up": 0,
            "deployment": str(uuid.UUID(int=99)),
            "taken_out_at": None if visit is None else str(visit),
            "memory_card": None,
            "imported_by": None,
        },
    )


def _deployment(world: RegisterWorld) -> DeploymentRow:
    """Give the row of CAM 207's deployment, the one that the entries registered."""
    (camera,) = world.rows(
        CameraRow, CameraRow.identifier == "CAM 207", CameraRow.deleted_at.is_null()
    )
    (row,) = world.rows(DeploymentRow, DeploymentRow.camera == camera.id)
    return row


def _deployment_of(world: RegisterWorld, row: DeploymentRow) -> Deployment:
    # A deployment reads its surveys from their link table, so the file must be bound.
    with world.own.bound():
        return entity_of(Deployment, row)


def _state(world: RegisterWorld) -> str:
    return str(_deployment(world).state)


def _cards(world: RegisterWorld) -> dict[str, str | None]:
    return {str(row.action): row.card_taken_out for row in world.rows(VisitRow)}


def _at(typed: dt.datetime) -> dt.datetime:
    """Place a typed time at the offset of the register's deployments, UTC minus five."""
    return typed.replace(tzinfo=dt.timezone(UTC_MINUS_5))


def _periods(world: RegisterWorld, deployment: str) -> set[Interval[dt.datetime]]:
    rows = world.rows(PeriodWithoutWorkRow, PeriodWithoutWorkRow.deployment == deployment)
    with world.own.bound():
        return {entity_of(PeriodWithoutWork, row).period for row in rows}


@pytest.mark.parametrize(
    ("revision_found_on", "retrieval_counts_from"), [(True, REVISED), (False, REVISED)]
)
def test_the_same_visits_give_the_same_periods_by_hand_and_from_entries(
    tmp_path: Path, *, revision_found_on: bool, retrieval_counts_from: dt.datetime
) -> None:
    # The placement found the camera on and the retrieval found it off. A revision moves the
    # retrieval's period past the placement whether it found the camera working (D-666) or off,
    # since the team restarted it (D-648). A visit typed by hand always answers «Encendida», so
    # the unit tests cover the empty answer.
    with RegisterWorld.open(tmp_path / "by_hand") as world:
        surveys = frozenset({world.survey()})
        deployment = world.deployment(world.camera(), surveys, start=_at(PLACED))
        for action, typed, found_on in [
            (VisitAction.REVISION, REVISED, revision_found_on),
            (VisitAction.RETRIEVAL, RETRIEVED, False),
        ]:
            visit = new_visit(action, _at(typed), camera_on=found_on)
            world.service.add_visit_by_hand(COORDINATOR, deployment, visit)
        by_hand = _periods(world, str(deployment))
    with RegisterWorld.open(tmp_path / "from_entries") as world:
        surveys = frozenset({world.survey()})
        station = world.station_of(world.deployment(world.camera("CAM 301"), surveys))
        chosen = world.epicollect.add(
            entry(1, VisitAction.PLACEMENT, PLACED),
            entry(2, VisitAction.REVISION, REVISED, camera_on=revision_found_on),
            entry(3, VisitAction.RETRIEVAL, RETRIEVED, camera_on=False),
        )
        world.service.register_deployment_from_entries(COORDINATOR, station, chosen)
        from_entries = _periods(world, str(_deployment(world).id))
    assert Interval(_at(retrieval_counts_from), _at(RETRIEVED)) in by_hand
    assert from_entries == by_hand


def test_a_card_from_the_retrieval_makes_the_ended_deployment_ingested(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        visits = _register(world)
        assert _state(world) == DeploymentState.ENDED.value
        world.outbox.append(_card(world, CARD_R1, visits[VisitAction.RETRIEVAL]))
        assert _state(world) == DeploymentState.INGESTED.value
        assert _cards(world)["retrieval"] == str(CARD_R1)


def test_the_card_of_a_deployment_whose_files_have_copies_makes_it_archived(
    tmp_path: Path,
) -> None:
    # A backup decides Archived only for an Ingested deployment (D-863), so the copies made while
    # the deployment was Ended count once the retrieval's card makes it Ingested (D-679).
    with RegisterWorld.open(tmp_path) as world:
        visits = _register(world)
        deployment = DeploymentId(uuid.UUID(str(_deployment(world).id)))
        world.outbox.append(medium(world, 1, Placed(deployment), 1), copy(world, 1, 7, 2))
        assert _state(world) == DeploymentState.ENDED.value
        world.outbox.append(_card(world, CARD_R1, visits[VisitAction.RETRIEVAL]))
        assert _state(world) == DeploymentState.ARCHIVED.value


def test_the_visits_read_from_entries_are_not_added_by_hand(tmp_path: Path) -> None:
    # A visit with an Epicollect entry is no visit added by hand (D-665), and queries show the mark.
    with RegisterWorld.open(tmp_path) as world:
        _register(world)
        rows = world.rows(VisitRow, VisitRow.deployment == _deployment(world).id)
        assert len(rows) == 3
        assert not any(row.added_by_hand for row in rows)


def test_a_card_from_a_revision_leaves_the_deployment_active(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        visits = _register(world, retrieved=False)
        world.outbox.append(_card(world, CARD_R1, visits[VisitAction.REVISION]))
        (row,) = world.rows(VisitRow, VisitRow.id == str(visits[VisitAction.REVISION]))
        assert row.card_taken_out == str(CARD_R1)
        assert _state(world) == DeploymentState.ACTIVE.value


def test_a_card_moved_to_another_visit_takes_its_link_and_the_ingested_state(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        visits = _register(world)
        world.outbox.append(_card(world, CARD_R1, visits[VisitAction.RETRIEVAL]))
        world.outbox.append(_card(world, CARD_R1, visits[VisitAction.REVISION]))
        assert _cards(world)["retrieval"] is None
        assert _cards(world)["revision"] == str(CARD_R1)
        assert _state(world) == DeploymentState.ENDED.value
        world.outbox.append(_card(world, CARD_R1, None))
        assert set(_cards(world).values()) == {None}


def test_another_card_at_another_visit_keeps_the_first_cards_link(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        visits = _register(world)
        world.outbox.append(_card(world, CARD_R1, visits[VisitAction.REVISION]))
        world.outbox.append(_card(world, CARD_R2, visits[VisitAction.RETRIEVAL]))
        assert _cards(world)["revision"] == str(CARD_R1)
        assert _state(world) == DeploymentState.INGESTED.value


@pytest.mark.parametrize(
    ("verdict", "state", "link"),
    [
        (Verdict.COUNTS, DeploymentState.INGESTED, str(CARD_R1)),
        (Verdict.NOT_COUNTED, DeploymentState.ENDED, None),
    ],
)
def test_only_a_counted_card_links_its_visit_once_the_visits_arrived(
    tmp_path: Path, *, verdict: Verdict, state: DeploymentState, link: str | None
) -> None:
    # A refused record changes nothing (D-370). The register's records arrive first, so a counted
    # card finds its visit, and only the verdict tells the two cases apart.
    with RegisterWorld.open(tmp_path) as world:
        visits = _register(world)
        card = _card(world, CARD_R1, visits[VisitAction.RETRIEVAL])
        made = world.outbox.waiting.made
        world.outbox.waiting.history.land(
            *[arrival(record, n + 1) for n, record in enumerate(made)],
            arrival(card, len(made) + 1, verdict),
        )
        world.outbox.bus.catch_up()
        assert _state(world) == state.value
        assert _cards(world)["retrieval"] == link


def test_a_card_record_without_its_visit_key_keeps_the_link_it_found(tmp_path: Path) -> None:
    # A body without the visit key links nothing and unlinks nothing, so an earlier link stays.
    with RegisterWorld.open(tmp_path) as world:
        visits = _register(world)
        card = _card(world, CARD_R1, visits[VisitAction.RETRIEVAL])
        world.outbox.append(card)
        body = {key: value for key, value in card.body.items() if key != "taken_out_at"}
        world.outbox.append(_card(world, CARD_R1, None).model_copy(update={"body": body}))
        assert _state(world) == DeploymentState.INGESTED.value
        assert _cards(world)["retrieval"] == str(CARD_R1)


def test_a_second_computer_rebuilds_the_same_rows_from_the_record_file(tmp_path: Path) -> None:
    signer = signer_for_test()
    with RegisterWorld.open(tmp_path / "author") as author:
        visits = _register(author)
        author.outbox.append(_card(author, CARD_R1, visits[VisitAction.RETRIEVAL]))
        records = list(author.outbox.waiting.made)
        # The records of one act share a millisecond, so their identifiers may order them in any
        # way on arrival (D-1091). The test lands them in reverse, and Media's card last.
        minutes = [*range(len(records) - 1, 0, -1), len(records)]
        first = FirstLine(
            format=1,
            organisation=ORGANISATION,
            folder="coordinators",
            key=signer.key,
            number=1,
            previous=None,
        )
        written = write_record_file(first, [encode_record(r) for r in records], signer)
        lines = written.content.split(b"\n")[1 : 1 + len(records)]
        read_back = [decode_record(line) for line in lines]
        landed = zip(minutes, records, strict=True)
        author.outbox.waiting.history.land(*[arrival(r, m) for m, r in landed])
        author.outbox.bus.catch_up()
        with RegisterWorld.open(tmp_path / "reader") as reader:
            landed = zip(minutes, read_back, strict=True)
            reader.outbox.waiting.history.land(*[arrival(r, m) for m, r in landed])
            reader.outbox.bus.catch_up()
            assert _state(reader) == DeploymentState.INGESTED.value
    digests = {
        OwnerFile(own_file_path(tmp_path / name, Module.FIELD_REGISTER)).digest()
        for name in ("author", "reader")
    }
    assert len(digests) == 1


def test_the_entries_travel_only_to_the_coordinators_folder(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        _register(world)
        made = world.outbox.waiting.made
        kinds = [record.type for record in made]
        assert "EpicollectEntry" not in kinds
        whole = [record for record in made if record.type == "EpicollectEntryForCoordinators"]
        assert len(whole) == 3
        assert "EpicollectEntryForCoordinators" in COORDINATOR_RECORD_TYPES
        assert {record.body["altitude_metres"] for record in whole} == {2140.0}
        assert {record.body["station_name"] for record in whole} == {"Upper lookout"}
        assert all(record.body["gps_reading"] for record in whole)
        (row,) = world.rows(EpicollectEntryRow, EpicollectEntryRow.identifier.endswith("0003"))
        assert row.altitude_metres == 2140.0
        shared = whole[0].model_copy(update={"type": "EpicollectEntry"})
        with world.own.bound(), pytest.raises(ValueError, match="coordinators' folder"):
            RowHandler(world.own).handle(shared, None)


@pytest.mark.parametrize(
    ("retrieval_found_on", "result", "failed"),
    [
        (False, CameraEventKind.RETRIEVED_AND_FAILED, True),
        (None, CameraEventKind.RETRIEVED_AND_WORKING, False),
    ],
)
def test_only_a_retrieval_that_found_the_camera_off_fails(
    tmp_path: Path, *, retrieval_found_on: bool | None, result: CameraEventKind, failed: bool
) -> None:
    # Q32 fails a retrieval that found the camera off (D-666), and an empty «Encendida» shows
    # no failure (FR2-4). The revision leaves «Encendida» empty, so it records no period.
    with RegisterWorld.open(tmp_path) as world:
        surveys = frozenset({world.survey()})
        station = world.station_of(world.deployment(world.camera("CAM 301"), surveys))
        chosen = world.epicollect.add(
            entry(1, VisitAction.PLACEMENT, PLACED),
            entry(2, VisitAction.REVISION, REVISED, camera_on=None),
            entry(3, VisitAction.RETRIEVAL, RETRIEVED, camera_on=retrieval_found_on),
        )
        world.service.register_deployment_from_entries(COORDINATOR, station, chosen)
        row = _deployment(world)
        events = world.rows(CameraEventRow, CameraEventRow.camera == row.camera)
        periods = _periods(world, str(row.id))
    assert sorted(str(event.kind) for event in events) == sorted(
        [CameraEventKind.REGISTERED.value, result.value]
    )
    assert row.end_cause == result.value
    assert periods == ({Interval(_at(PLACED), _at(RETRIEVED))} if failed else set())


def test_entries_of_a_camera_that_pacha_knows_take_that_camera(tmp_path: Path) -> None:
    # Q1 to Q7 hold only while the camera is new to PACHA. Otherwise the deployment names the
    # camera that PACHA knows (Q12), which keeps its one registration.
    with RegisterWorld.open(tmp_path) as world:
        known = world.camera("CAM 207")
        _register(world)
        cameras = world.rows(CameraRow, CameraRow.identifier == "CAM 207")
        registered = world.rows(
            CameraEventRow,
            CameraEventRow.kind == CameraEventKind.REGISTERED.value,
            CameraEventRow.camera == str(known),
        )
        assert [row.id for row in cameras] == [str(known)]
        assert len(registered) == 1
        assert _deployment(world).camera == str(known)


def test_a_deleted_camera_with_the_label_leaves_the_entries_a_new_camera(tmp_path: Path) -> None:
    # A deleted camera takes no new deployment, so the entries register a camera of their own.
    with RegisterWorld.open(tmp_path) as world:
        deleted = world.camera("CAM 207")
        (row,) = world.rows(CameraRow, CameraRow.id == str(deleted))
        _write(world, dataclasses.replace(entity_of(Camera, row), deleted_at=NOW))
        _register(world)
        camera = _deployment(world).camera
    assert camera != str(deleted)


@pytest.mark.parametrize(("later_deleted", "offset"), [(False, UTC_MINUS_4), (True, UTC_MINUS_5)])
def test_the_typed_times_take_the_offset_of_the_live_deployment_that_starts_last(
    tmp_path: Path, *, later_deleted: bool, offset: dt.timedelta
) -> None:
    # FR2-3: the rows keep no author of an offset. The deployment that starts last is created
    # first, so the rule reads the start and not the order of creation.
    with RegisterWorld.open(tmp_path) as world:
        surveys = frozenset({world.survey()})
        late = dt.datetime(2026, 2, 10, 14, 0, tzinfo=dt.UTC)
        request = new_deployment(world.camera("CAM 302"), surveys, start=late)
        later = world.place(request.model_copy(update={"utc_offset": UTC_MINUS_4}))
        station = world.station_of(later)
        early = dt.datetime(2026, 1, 10, 14, 0, tzinfo=dt.UTC)
        world.place(new_deployment(world.camera("CAM 301"), surveys, start=early, station=station))
        if later_deleted:
            (row,) = world.rows(DeploymentRow, DeploymentRow.id == str(later))
            _write(world, dataclasses.replace(_deployment_of(world, row), deleted_at=NOW))
        _register_at(world, station)
        registered = _deployment_of(world, _deployment(world))
    assert registered.utc_offset == offset
    assert registered.period.start == PLACED.replace(tzinfo=dt.timezone(offset))


def test_the_typed_times_take_utc_while_the_register_holds_no_deployment(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        station = Station.create("ST22", ORGANISATION, location_name="Upper lookout", position=HERE)
        _write(world, station)
        _register_at(world, station.id)
        registered = _deployment_of(world, _deployment(world))
    assert registered.utc_offset == dt.timedelta(0)
    assert registered.period.start == PLACED.replace(tzinfo=dt.UTC)


def test_a_later_deployment_record_without_the_card_keeps_the_deployment_ingested(
    tmp_path: Path,
) -> None:
    # A coordinator who changes the deployment on a computer that lacks the card writes it as
    # Ended. The rule runs after that record too, so the card still makes it Ingested (FR2-6).
    with RegisterWorld.open(tmp_path) as world:
        visits = _register(world)
        own = str(_deployment(world).id)
        made = world.outbox.waiting.made
        (ended,) = [r for r in made if r.type == "Deployment" and r.body["id"] == own]
        world.outbox.append(_card(world, CARD_R1, visits[VisitAction.RETRIEVAL]))
        later = make_record(
            world.clock,
            record_type="Deployment",
            version=ended.version,
            author=COORDINATOR,
            key=KEY,
            body=ended.body,
        )
        world.outbox.append(later)
        assert ended.body["state"] == DeploymentState.ENDED.value
        assert _state(world) == DeploymentState.INGESTED.value


@pytest.mark.parametrize("moved_to", ["another deployment's visit", "no visit"])
def test_a_card_moved_out_of_the_retrieval_ends_its_deployment_again(
    tmp_path: Path, moved_to: str
) -> None:
    # D-679: only a retrieval's card makes the deployment Ingested, so the deployment is Ended
    # once the card leaves, whether the card goes to another deployment or to no visit.
    with RegisterWorld.open(tmp_path) as world:
        visits = _register(world)
        world.outbox.append(_card(world, CARD_R1, visits[VisitAction.RETRIEVAL]))
        other = None
        if moved_to == "another deployment's visit":
            (row,) = world.rows(VisitRow, VisitRow.deployment != _deployment(world).id)
            other = VisitId(uuid.UUID(row.id))
        world.outbox.append(_card(world, CARD_R1, other))
        holders = world.rows(VisitRow, VisitRow.card_taken_out == str(CARD_R1))
        assert _state(world) == DeploymentState.ENDED.value
        assert [row.id for row in holders] == ([] if other is None else [str(other)])
