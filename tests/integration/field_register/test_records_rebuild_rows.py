"""The Field register's rows follow from its records, on the real SQLite file and record file.

The records of the four commands go into a real signed record file. A second computer reads the
file's lines and applies them to a fresh file of its own; both files must then hold the same rows
(QA-4, S2 of D-1061). The records also arrive twice on the author's computer, and the rows stay.
"""

import dataclasses
import datetime as dt
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest

from pacha.field_register.domain import Station
from pacha.field_register.records import COORDINATOR_RECORD_TYPES, ROW_OF, RecordWriter, entity_of
from pacha.field_register.tables import (
    CameraRow,
    ContributorRow,
    DeploymentRow,
    StationRow,
    SurveyDeploymentsRow,
)
from pacha.shared_kernel.dtos import ContributorEntry, Period, SurveyData
from pacha.shared_kernel.enumerations import (
    CameraState,
    ContributorKind,
    SamplingDesign,
    VisitAction,
)
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.record_files import FirstLine, write_record_file
from pacha.shared_kernel.records import Record, Verdict, decode_record, encode_record
from pacha.shared_kernel.views import OwnerFile
from tests.contract_bindings.field_register.epicollect import confirm_all, connected, season
from tests.support.bus import arrival
from tests.support.field_register import COORDINATOR, KEY, ORGANISATION, RegisterWorld, new_visit
from tests.support.records import signer_for_test

if TYPE_CHECKING:
    import peewee

SWAPPED = dt.datetime(2026, 6, 16, 15, 0, tzinfo=dt.UTC)

# The columns that the class diagram keeps for coordinators, written out here so that a column
# missing from records.COORDINATORS_ONLY fails the tests (D-354, D-874).
HIDDEN: Final[dict[str, frozenset[str]]] = {
    "Station": frozenset({"location_name", "position", "altitude_metres", "random_code"}),
    "Deployment": frozenset({"setup_by"}),
    "Camera": frozenset({"comment"}),
    "Survey": frozenset({"area"}),
}


def _act(world: RegisterWorld) -> list[Record]:
    first = world.camera("CAM 207")
    deployment = world.deployment(first, frozenset({world.survey()}))
    brought = world.camera("CAM 216")
    swap = new_visit(VisitAction.SWAP, SWAPPED, camera_brought=brought, camera_on=False)
    world.service.add_visit_by_hand(COORDINATOR, deployment, swap)
    return list(world.outbox.waiting.made)


def _shared(records: list[Record]) -> list[Record]:
    """Give the records that a computer without the coordinators' folder receives."""
    return [r for r in records if r.type not in COORDINATOR_RECORD_TYPES]


def _rows(world: RegisterWorld) -> dict[str, list[str]]:
    """Give every row of the record tables, which the checkpoint of the subscriber leaves out."""
    tables: dict[str, type[peewee.Model]] = {**ROW_OF, "SurveyDeployments": SurveyDeploymentsRow}
    with world.own.bound():
        return {
            name: sorted(repr(row) for row in model.select().tuples())
            for name, model in tables.items()
        }


def _digest(folder: Path) -> str:
    return OwnerFile(own_file_path(folder, Module.FIELD_REGISTER)).digest()


def test_a_second_computer_rebuilds_the_same_rows_from_the_record_file(tmp_path: Path) -> None:
    signer = signer_for_test()
    with RegisterWorld.open(tmp_path / "author") as author:
        records = _act(author)
        first = FirstLine(
            format=1,
            organisation=ORGANISATION,
            folder="shared",
            key=signer.key,
            number=1,
            previous=None,
        )
        written = write_record_file(first, [encode_record(r) for r in records], signer)
        arrivals = [arrival(r, minute) for minute, r in enumerate(records)]
        lines = written.content.split(b"\n")[1 : 1 + len(records)]
        read_back = [decode_record(line) for line in lines]
        assert read_back == records
        history = author.outbox.waiting.history
        history.land(*arrivals)
        author.outbox.bus.catch_up()
        with RegisterWorld.open(tmp_path / "reader") as reader:
            reader.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(read_back)])
            reader.outbox.bus.catch_up()
            assert _digest(tmp_path / "reader") == _digest(tmp_path / "author")
            states = {row.identifier: row.state for row in reader.rows(CameraRow)}
    assert states == {"CAM 207": CameraState.FAULTY.value, "CAM 216": CameraState.DEPLOYED.value}


def test_a_refused_record_leaves_no_row_on_a_computer_that_did_not_make_it(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        records = _act(author)
    with RegisterWorld.open(tmp_path / "reader") as reader:
        refused = [
            arrival(r, m, Verdict.NOT_COUNTED) if r.type.startswith("Deployment") else arrival(r, m)
            for m, r in enumerate(records)
        ]
        reader.outbox.waiting.history.land(*refused)
        reader.outbox.bus.catch_up()
        assert not reader.rows(DeploymentRow)


def _of_type(records: list[Record], record_type: str) -> Record:
    (record,) = [r for r in records if r.type == record_type]
    return record


def _another_version(records: list[Record]) -> Record:
    return records[0].model_copy(update={"version": 2})


def _without_its_columns(records: list[Record]) -> Record:
    return records[0].model_copy(update={"body": {"name": "Monitoring 2026"}})


def _shared_station_with_its_position(records: list[Record]) -> Record:
    station = _of_type(records, "Station")
    position = _of_type(records, "StationForCoordinators").body["position"]
    return station.model_copy(update={"body": {**station.body, "position": position}})


def _without_a_column(record: Record, column: str) -> Record:
    body = {name: value for name, value in record.body.items() if name != column}
    return record.model_copy(update={"body": body})


def _shared_station_without_its_habitat(records: list[Record]) -> Record:
    return _without_a_column(_of_type(records, "Station"), "habitat")


def _station_for_coordinators_without_its_random_code(records: list[Record]) -> Record:
    return _without_a_column(_of_type(records, "StationForCoordinators"), "random_code")


@pytest.mark.parametrize(
    "misfit",
    [
        _another_version,
        _without_its_columns,
        _shared_station_with_its_position,
        _shared_station_without_its_habitat,
        _station_for_coordinators_without_its_random_code,
    ],
    ids=[
        "another version",
        "a body without its columns",
        "a shared record with a column for coordinators",
        "a shared record without a column that may stay empty",
        "a record for coordinators without a column that may stay empty",
    ],
)
def test_a_record_that_does_not_fit_its_type_is_refused(
    tmp_path: Path, misfit: Callable[[list[Record]], Record]
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        records = _act(world)
        before = world.snapshot()
        with pytest.raises(ExceptionGroup):
            world.outbox.bus.hand_on_waiting([misfit(records)])
        assert world.snapshot() == before


def test_the_shared_records_leave_out_the_columns_that_only_coordinators_read(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        records = _act(world)

    shared = [r for r in records if r.type in HIDDEN]
    whole = [r for r in records if r.type in {f"{kind}ForCoordinators" for kind in HIDDEN}]
    assert {r.type for r in shared} == set(HIDDEN)
    assert all(set(r.body).isdisjoint(HIDDEN[r.type]) for r in shared)
    # One record for coordinators for each object: the swap ends the first deployment and leaves
    # its field team as it was, so that change writes the shared record alone (D-1114).
    assert sorted(str(r.body["id"]) for r in whole) == sorted({str(r.body["id"]) for r in shared})
    assert all(HIDDEN[r.type.removesuffix("ForCoordinators")] <= set(r.body) for r in whole)


def _survey_with(*entries: ContributorEntry) -> SurveyData:
    return SurveyData(
        name="Dry season 2026",
        period=Period(start=dt.date(2026, 3, 1), end=dt.date(2026, 12, 31)),
        design=SamplingDesign.SYSTEMATIC_RANDOM,
        contributors=entries,
    )


TYPED_PERSON: Final = ContributorEntry(
    member=None, typed_name="Rita Invented", typed_kind=None, role="field technician"
)
TYPED_INSTITUTION: Final = ContributorEntry(
    member=None,
    typed_name="Highland Nature Trust",
    typed_kind=ContributorKind.INSTITUTION,
    role="partner",
)


def test_only_the_record_for_coordinators_carries_a_typed_persons_name(tmp_path: Path) -> None:
    # Everyone but a coordinator sees institutions and members only (D-928, UC-35 main-create 1).
    with RegisterWorld.open(tmp_path) as world:
        world.service.create_survey(COORDINATOR, _survey_with(TYPED_PERSON, TYPED_INSTITUTION))

        records = list(world.outbox.waiting.made)

    shared = {str(r.body["kind"]): r.body for r in records if r.type == "Contributor"}
    whole = [r.body for r in records if r.type == "ContributorForCoordinators"]
    assert "name" not in shared["person"]
    assert shared["institution"]["name"] == "Highland Nature Trust"
    assert [(body["kind"], body["name"]) for body in whole] == [("person", "Rita Invented")]


def test_a_record_for_coordinators_of_an_institution_is_refused(tmp_path: Path) -> None:
    # Everyone may read an institution's name, so RecordWriter writes no such record (D-928).
    with RegisterWorld.open(tmp_path) as world:
        world.service.create_survey(COORDINATOR, _survey_with(TYPED_INSTITUTION))
        shared = _of_type(list(world.outbox.waiting.made), "Contributor")
        whole = shared.model_copy(update={"type": "ContributorForCoordinators"})
        before = world.snapshot()

        with pytest.raises(ExceptionGroup) as refused:
            world.outbox.bus.hand_on_waiting([whole])

        assert refused.group_contains(ValueError, match="hides no column")
        assert world.snapshot() == before


def test_a_computer_without_the_coordinators_folder_shows_institutions_only(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        author.service.create_survey(COORDINATOR, _survey_with(TYPED_PERSON, TYPED_INSTITUTION))
        records = list(author.outbox.waiting.made)
    with RegisterWorld.open(tmp_path / "member") as member:
        member.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(_shared(records))])

        member.outbox.bus.catch_up()

        names = {row.kind: row.name for row in member.rows(ContributorRow)}
    assert names == {"person": None, "institution": "Highland Nature Trust"}


def _with_height_and_random_code(world: RegisterWorld) -> None:
    """Record the station's exact height and random code, which no command of FR1 sets yet."""
    (row,) = world.rows(StationRow)
    with world.own.bound():
        station = entity_of(Station, row)
    revised = dataclasses.replace(station, altitude_metres=2_850.0, random_code="QX7")
    RecordWriter(world.outbox, world.clock, KEY, world.own).append(COORDINATOR, revised)


def test_a_computer_without_the_coordinators_folder_keeps_those_columns_empty(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        _act(author)
        _with_height_and_random_code(author)
        records = list(author.outbox.waiting.made)
        (written,) = author.rows(StationRow)
    with RegisterWorld.open(tmp_path / "member") as member:
        member.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(_shared(records))])

        member.outbox.bus.catch_up()

        (station,) = member.rows(StationRow)
    assert (station.code, station.generalised_position) == ("ST22", written.generalised_position)
    hidden = (station.position, station.location_name, station.altitude_metres, station.random_code)
    assert hidden == (None, None, None, None)
    assert (written.altitude_metres, written.random_code) == (2_850.0, "QX7")


def _coordinators_first(records: list[Record]) -> list[Record]:
    return sorted(records, key=lambda r: r.type not in COORDINATOR_RECORD_TYPES)


def _coordinators_last_newest_first(records: list[Record]) -> list[Record]:
    # The creation's record for coordinators comes after the deployment's end, so it must not
    # bring back the shared columns that the end changed.
    return _shared(records) + [r for r in reversed(records) if r.type in COORDINATOR_RECORD_TYPES]


@pytest.mark.parametrize(
    "order",
    [_coordinators_first, _coordinators_last_newest_first],
    ids=["records for coordinators first", "records for coordinators last, newest first"],
)
def test_the_records_for_coordinators_leave_the_same_rows_in_any_order(
    tmp_path: Path, order: Callable[[list[Record]], list[Record]]
) -> None:
    # The checkpoint names the last record handled, which differs with the order, so the test
    # compares the rows of the record tables.
    with RegisterWorld.open(tmp_path / "author") as author:
        records = _act(author)
        written = _rows(author)
    with RegisterWorld.open(tmp_path / "coordinator") as coordinator:
        arrivals = [arrival(r, m) for m, r in enumerate(order(records))]
        coordinator.outbox.waiting.history.land(*arrivals)

        coordinator.outbox.bus.catch_up()

        assert _rows(coordinator) == written


@pytest.mark.parametrize(("kind", "column"), [("Visit", "id"), ("EpicollectEntry", "visit")])
def test_a_first_version_record_without_a_column_is_refused_by_its_name(
    tmp_path: Path, kind: str, column: str
) -> None:
    # The adapter of a first version reads the column before the handler checks the columns.
    with RegisterWorld.open(tmp_path) as world:
        connected(world)
        world.epicollect.add(*season(world))
        world.service.confirm_import(COORDINATOR, confirm_all(world, frozenset()))
        record = next(r for r in world.outbox.waiting.made if r.type.startswith(kind))
        body = {name: value for name, value in record.body.items() if name != column}
        cut = record.model_copy(update={"version": 1, "body": body})

        with pytest.raises(ExceptionGroup) as refused:
            world.outbox.bus.hand_on_waiting([cut])

        assert refused.group_contains(ValueError, match=rf"{kind}\w* record .* has other keys")
