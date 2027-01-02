"""The steps of the UC-13 flows that import the field register or register its entries.

The flows are V6, V9, V13, V14, V16, E14 and E15. Each runs against the register's own file and
the shared fakes of RegisterWorld, through the service layer (D-1047). The scenarios name some
cameras and stations; each flow invents the entries around them from the scenario's figures
(D-1082). The second computer of V13 synchronises through the synchronisation world, and the
step then runs the reaction that the running core starts after each exchange (UC-13 V13.2).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-lines  # One handler per step of the flows it runs.

import dataclasses
import datetime as dt
import functools
import re
import uuid
from collections.abc import Callable
from typing import Final, Self

from pacha.field_register.client_apps import (
    ClientApp,
    FolderClientApp,
    KeyringClientApp,
    follow_folder_app,
)
from pacha.field_register.domain import (
    CarcassAnswer,
    Entry,
    Visit,
    WrittenAnswer,
    read_camera_label,
)
from pacha.field_register.errors import DeploymentAlreadyRegistered
from pacha.field_register.records import FOR_COORDINATORS, RecordWriter
from pacha.field_register.tables import DeploymentRow, StationRow, VisitRow
from pacha.shared_kernel.dtos import (
    AnswerChoice,
    BuiltDeployment,
    DeletedEntrySuggestion,
    DeploymentDetail,
    DeploymentFilter,
    DeploymentRebuild,
    DoubtResolution,
    ExistingRegistration,
    ImportConfirmation,
    ImportDoubt,
    ImportPreview,
    ImportRequest,
    NewDeployment,
    NewStation,
    Period,
    Position,
    VisitAnswerChange,
    VisitChanges,
    VisitCorrection,
    VisitDeletion,
    VisitView,
)
from pacha.shared_kernel.enumerations import (
    AnswerSource,
    CameraState,
    DeletedEntryAction,
    DeploymentWarning,
    DoubtKind,
    EpicollectConnectionState,
    FeatureType,
    SuggestionReason,
    SynchronisationTrigger,
    VisitAction,
    VisitAnswerKind,
)
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    StationId,
    SurveyId,
    VisitId,
)
from pacha.shared_kernel.records import encode_record
from tests.acceptance.steps.scenario import Keyword, Step
from tests.contract_bindings.field_register.epicollect import NOTES, OFFSET, PROJECT, one
from tests.contract_bindings.field_register.import_queries import FORM
from tests.support.epicollect_server import FakeFolderFiles
from tests.support.exchange_world import world_in
from tests.support.field_register import (
    COORDINATOR,
    HERE,
    KEY,
    RegisterWorld,
    entry,
    new_deployment,
    typed_time,
)
from tests.support.media_upload import InlineApart
from tests.support.synchronisation import InMemoryKeyring

FLOWS: Final = frozenset({"V6", "V9", "V13", "V14", "V16", "E14", "E15"})

BEFORE_THE_IMPORTS: Final = dt.datetime(2026, 1, 5, 15, 0, tzinfo=dt.UTC)
"""The first instant of a register of these flows, before every day that they name in 2026."""

# The client app that the project holds before and after the manager replaced it.
_OLD_APP: Final = ("client-4471", "secret-old")
_NEW_APP: Final = ("client-4472", "secret-new")

# Each station of the generated registers lies about 1 km from the next, beyond both join limits.
_STEP_DEGREES: Final = 0.01
_MOVED_METRES: Final = 251
_DEGREE_METRES: Final = 111_320

# The question names that list_visit_answer_changes gives when no line of a mapping names one.
_CAMERA: Final = VisitAnswerKind.CAMERA.value
_TIME: Final = VisitAnswerKind.DATE_AND_TIME.value

# The dates of the deployments at «Rio Claro» in flow V14.
_RIO_CLARO_DATES: Final = (
    dt.datetime(2025, 2, 27, 14, 0, tzinfo=dt.UTC),
    dt.datetime(2025, 7, 2, 14, 0, tzinfo=dt.UTC),
)

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


def _changes(**given: object) -> VisitChanges:
    """Give the visit changes that hold what she gave and nothing else."""
    none: dict[str, object] = dict.fromkeys(VisitChanges.model_fields, ())
    return VisitChanges.model_validate(none | given)


def _instant(typed: dt.datetime) -> dt.datetime:
    """Give the instant of a time that the team typed on the place's clock, at UTC-5."""
    return (typed - OFFSET).replace(tzinfo=dt.UTC)


def _at(station: int) -> Position:
    """Give a point of its own for a generated station."""
    return Position(latitude=-0.9 - station * _STEP_DEGREES, longitude=HERE.longitude)


def _north(point: Position, metres: float) -> Position:
    return Position(latitude=point.latitude + metres / _DEGREE_METRES, longitude=point.longitude)


# A point with more decimals than the generalised position that the shared folder holds (D-635),
# so a search of the shared records finds the exact one only.
_BOSQUE_ALTO: Final = _north(_at(2), 37.0)
# The decimals keep the altitude apart from any run of digits in an identifier of a record.
_BOSQUE_ALTO_ALTITUDE: Final = 3_621.5


@dataclasses.dataclass(frozen=True)
class _Shown:
    """Holds what a deployment's screen shows of its dates and visits."""

    start: dt.datetime
    end: dt.datetime | None
    visits: tuple[VisitView, ...]

    def without(self, visit: VisitId | None) -> Self:
        """Give the deployment as it reads once one visit is left out of it."""
        kept = tuple(v for v in self.visits if v.visit != visit)
        return dataclasses.replace(self, visits=kept)


@dataclasses.dataclass
class _Entries:
    """The entries that a flow puts in the project, in the order the team uploaded them."""

    register: RegisterWorld
    number: int = 0

    def add(
        self,
        action: VisitAction,
        typed: dt.datetime,
        camera: str,
        station: str,
        reading: Position,
        **changes: object,
    ) -> Entry:
        """Put one entry in the project, with its camera read as the adapter reads it."""
        self.number += 1
        made = entry(
            self.number,
            action,
            typed,
            camera_label=read_camera_label(camera),
            created_at=_instant(typed),
        )
        label = read_camera_label(camera)
        made = dataclasses.replace(
            made,
            station_name=station,
            gps_reading=reading,
            camera_typed=None if camera == label else camera,
            **changes,  # type: ignore[arg-type]  # Each change names a field of Entry.
        )
        self.register.epicollect.add(made)
        return made


class ImportFlows:  # pylint: disable=too-many-instance-attributes  # One value per step that keeps it.
    """The steps of the import flows of one scenario."""

    # A step of its flow fills each of the following, and a later step of that flow reads it.
    entries: _Entries
    preview: ImportPreview
    history: dict[DeploymentId, _Shown]
    answers: dict[str, VisitAnswerChange]
    card: CardId
    early: VisitId
    repeating: VisitId
    other: VisitId
    by_hand: NewDeployment
    existing: ExistingRegistration

    def __init__(self, open_register: Callable[[], RegisterWorld]) -> None:
        """Start before the first step of the scenario.

        Args:
            open_register: Opens a register whose clock starts before every date of the flows,
                since the clock of a register never goes back.
        """
        self._open_register = open_register
        self._register: RegisterWorld | None = None
        self.request = ImportRequest(
            register_file=None, period=None, utc_offset=OFFSET, surveys=frozenset()
        )
        self.confirmation: ImportConfirmation | None = None
        self.survey: SurveyId | None = None
        self.stations: dict[str, Entry] = {}
        self.changes = VisitChanges(answer_choices=(), visit_deletions=(), doubt_resolutions=())
        self.visit: VisitId | None = None
        self.cameras: dict[str, CameraId] = {}
        self.second_app = KeyringClientApp(InMemoryKeyring())
        self.new_entry: Entry | None = None
        self.recorded_before = 0
        self.refusal: Exception | None = None

    @property
    def register(self) -> RegisterWorld:
        """The register of the scenario, which the first step opens."""
        assert self._register is not None, "a step opens the register before it reads it"
        return self._register

    def snapshot(self) -> bytes:
        """Digest the register of the scenario; empty before a step opens it."""
        return b"" if self._register is None else self._register.snapshot()

    def run(self, keyword: Keyword, step: Step) -> None:
        """Perform a step of one of the flows; a step without a handler fails the scenario."""
        if self._register is None:
            self._register = self._open_register()
            self.entries = _Entries(self._register)
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-13 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # What the steps share.

    def _connect(self) -> None:
        self.register.service.connect_epicollect_project(COORDINATOR, PROJECT, *_OLD_APP)

    def _preview(self) -> ImportPreview:
        return self.register.service.get_import_preview(COORDINATOR, self.request)

    def _confirm(self, preview: ImportPreview, *resolutions: DoubtResolution) -> None:
        """Confirm every deployment of a preview whose doubts the resolutions answer."""
        answered = {r.doubt for r in resolutions}
        self.register.service.confirm_import(
            COORDINATOR,
            ImportConfirmation(
                request=self.request,
                grouping_corrections=(),
                confirmed_deployments=frozenset(
                    d.built_deployment
                    for d in preview.deployments
                    if all(doubt.doubt in answered for doubt in d.doubts)
                ),
                doubt_resolutions=resolutions,
            ),
        )

    def _detail(self, deployment: DeploymentId) -> DeploymentDetail:
        return self.register.service.get_deployment(COORDINATOR, deployment)

    def _details(self, camera: str) -> list[DeploymentDetail]:
        """Give the deployments of a camera in the order of their starts."""
        found = self.register.camera_id(camera)
        rows = self.register.rows(DeploymentRow, DeploymentRow.camera == str(found))
        details = [self._detail(DeploymentId(uuid.UUID(row.id))) for row in rows]
        return sorted(details, key=lambda d: d.start)

    def _listed(self) -> int:
        everything = DeploymentFilter(
            survey=None, camera=None, state=None, period=None, purposes=frozenset()
        )
        return len(self.register.service.list_deployments(COORDINATOR, everything))

    def _assert_imported(self, *entries: Entry) -> None:
        """See that the register keeps each entry with who imported it and when (D-650)."""
        found = self.register.service.list_registered_entries(COORDINATOR, {e.id for e in entries})
        now = self.register.clock.now()
        assert {(e.registered_by, e.registered_at) for e in found} == {(COORDINATOR, now)}
        assert len(found) == len(entries)

    def _station_listed(self, code: str, point: Position, *, camera: str = "CAM 900") -> None:
        """Put a station in the list through an earlier deployment of another camera."""
        place = NewStation(code=code, location_name=code, coordinates=point)
        start = dt.datetime(2024, 5, 6, 14, 0, tzinfo=dt.UTC)
        self._place(
            new_deployment(self.register.camera(camera), frozenset(), start=start, place=place)
        )

    def _place(self, request: NewDeployment) -> DeploymentId:
        """Record a deployment by hand, with her word for each warning that it raises."""
        # The generated stations lie far apart and in no survey, which each wait for her word
        # (UC-13 E4, UC-13 E5).
        warned = frozenset(DeploymentWarning)
        return self.register.place(request.model_copy(update={"acknowledged_warnings": warned}))

    def _station_id(self, code: str) -> StationId:
        (row,) = self.register.rows(StationRow, StationRow.code == code)
        return StationId(uuid.UUID(row.id))

    def _deployment_of(
        self, preview: ImportPreview, camera: str, station: str = ""
    ) -> BuiltDeployment:
        return next(
            d
            for d in preview.deployments
            if d.camera_label == camera and station in ("", d.station_label)
        )

    def _doubts(self) -> list[ImportDoubt]:
        return self.register.service.list_import_doubts(COORDINATOR, self.request)

    def _kinds_of(self, camera: str) -> set[DoubtKind]:
        preview = self._preview()
        ids = {d.built_deployment for d in preview.deployments if d.camera_label == camera}
        return {d.kind for d in self._doubts() if d.built_deployment in ids}

    def _shared_records(self) -> bytes:
        """Give the lines of the records that go to the shared folder (D-874)."""
        return b"\n".join(
            encode_record(r)
            for r in self.register.outbox.waiting.made
            if not r.type.endswith(FOR_COORDINATORS)
        )

    @_step(Keyword.GIVEN, r"the coordinator is identified")
    def _identified(self, _: re.Match[str]) -> None:
        assert COORDINATOR in self.register.people

    # V6: a file exported from the project.

    @_step(Keyword.GIVEN, r"PACHA cannot reach the organisation's Epicollect project on .*")
    def _unreachable(self, _: re.Match[str]) -> None:
        self.register.clock.advance(
            dt.datetime(2026, 10, 20, 15, 0, tzinfo=dt.UTC) - self.register.clock.now()
        )
        self._connect()
        self.entries.add(
            VisitAction.PLACEMENT, typed_time(2026, 10, 1, 9, 0), "CAM 201", "ST21", HERE
        )
        preview = self._preview()
        self._confirm(preview)
        self.register.epicollect.refusing = True

    @_step(Keyword.GIVEN, r"the form's mapping was saved when the coordinator connected .*")
    def _mapping_saved(self, _: re.Match[str]) -> None:
        assert self.register.service.get_epicollect_connection(COORDINATOR).project_name == PROJECT

    @_step(Keyword.GIVEN, r'the survey "(?P<name>[^"]+)" exists')
    def _survey_exists(self, found: re.Match[str]) -> None:
        self.survey = self.register.survey(found["name"])

    @_step(Keyword.GIVEN, r'the export "(?P<name>[^"]+)" holds the entries already registered .*')
    def _export(self, found: re.Match[str]) -> None:
        self.new_entry = self.entries.add(
            VisitAction.PLACEMENT, typed_time(2026, 10, 20, 8, 15), "CAM 203", "ST23", _at(1)
        )
        # The service reads the file's text before the fake project reads its entries.
        export = self.register.folder / found["name"]
        rows = [e.identifier for e in self.register.epicollect.entries.values()]
        export.write_text("\n".join(["ec5_uuid", *rows]), encoding="utf-8")
        path = str(export)
        self.register.epicollect.files[path] = (
            list(self.register.epicollect.entries.values()),
            list(FORM),
        )
        self.register.epicollect.entries.clear()
        self.request = self.request.model_copy(update={"register_file": path})

    @_step(Keyword.WHEN, r'the coordinator imports "[^"]+" with the survey .* and the time zone .*')
    def _imports_file(self, _: re.Match[str]) -> None:
        assert self.survey is not None
        self.request = self.request.model_copy(update={"surveys": frozenset({self.survey})})
        self.preview = self._preview()

    @_step(
        Keyword.THEN, r"PACHA uses the saved mapping at once, and the coordinator matches nothing"
    )
    def _mapping_used(self, _: re.Match[str]) -> None:
        # Only the saved mapping reads the camera and the station of the file's new entry.
        (built,) = self._preview().deployments
        assert (built.camera_label, built.station_label) == ("CAM 203", "ST23")

    @_step(
        Keyword.THEN, r"PACHA builds the deployments with their visits, as it does from the project"
    )
    def _built_with_visits(self, _: re.Match[str]) -> None:
        (built,) = self._preview().deployments
        assert [v.action for v in built.visits] == [VisitAction.PLACEMENT]

    @_step(Keyword.THEN, r"PACHA does not suggest again the entries already registered")
    def _not_again(self, _: re.Match[str]) -> None:
        assert all(d.camera_label != "CAM 201" for d in self._preview().deployments)

    @_step(Keyword.THEN, r'PACHA proposes one new deployment, of "(?P<camera>[^"]+)" at .*')
    def _one_new(self, found: re.Match[str]) -> None:
        assert [d.camera_label for d in self._preview().deployments] == [found["camera"]]

    @_step(Keyword.WHEN, r"the coordinator checks it against its entry and confirms it")
    def _confirms_one(self, _: re.Match[str]) -> None:
        self._confirm(self.preview)

    @_step(Keyword.THEN, r"PACHA records it with who imported it and when")
    def _who_imported(self, _: re.Match[str]) -> None:
        (detail,) = self._details("CAM 203")
        assert [v.action for v in detail.visits] == [VisitAction.PLACEMENT]
        assert self.new_entry is not None
        self._assert_imported(self.new_entry)

    # V9: a year of the register.

    @_step(Keyword.GIVEN, r"the organisation's 2025 field register holds 363 entries")
    def _year(self, _: re.Match[str]) -> None:
        # Camera 22, camera 31 and camera 20 take the entries that the scenario describes. 142
        # other cameras fill the rest, so that the counts of the scenario come out: 164
        # deployments, 145 cameras in 238 spellings and 173 stations in 262.
        self._connect()
        self._station_listed("Rio Claro", HERE)
        self._station_listed("ST31", _at(31), camera="CAM 901")
        for number in range(142):
            self._year_of(number)

    def _year_of(self, number: int) -> None:
        """Put one of the 142 other cameras in the register: one deployment, or two."""
        camera = f"CAM {101 + number}"
        again = f"CAM{101 + number}" if number < 89 else camera
        name = f"Sendero {number}"
        point = _at(100 + number)
        add = self.entries.add
        add(VisitAction.PLACEMENT, typed_time(2025, 1, 6 + number % 20, 9, 0), camera, name, point)
        # Nine teams revised a camera at another place, under another name.
        if 18 <= number < 27:
            away, paso = _at(600 + number), f"Paso {number}"
            add(VisitAction.REVISION, typed_time(2025, 3, 10, 9, 0), camera, paso, away)
        elif 27 <= number < 52:
            add(VisitAction.REVISION, typed_time(2025, 4, 10, 9, 0), camera, name, point)
        # 87 teams wrote the station again in capitals at the retrieval.
        written = name.upper() if number < 87 else name
        end = typed_time(2025, 6, 1 + number % 25, 9, 0)
        add(VisitAction.RETRIEVAL, end, again, written, point)
        if number < 18:
            # The first camera's second station is the «Rio Claro» 400 m away.
            name = "Rio Claro" if number == 0 else f"Quebrada {number}"
            point = _north(HERE, 400) if number == 0 else _at(300 + number)
            start = typed_time(2025, 7, 1 + number, 9, 0)
            add(VisitAction.PLACEMENT, start, camera, name, point)
            add(VisitAction.RETRIEVAL, typed_time(2025, 11, 1 + number, 9, 0), camera, name, point)

    @_step(Keyword.GIVEN, r"the coordinator's last time zone was UTC-5")
    def _last_zone(self, _: re.Match[str]) -> None:
        assert self.request.utc_offset == dt.timedelta(hours=-5)

    @_step(Keyword.GIVEN, r"camera 22 has seven entries, written five ways: .*")
    def _camera_22(self, _: re.Match[str]) -> None:
        add = self.entries.add
        add(
            VisitAction.PLACEMENT,
            typed_time(2025, 2, 27, 9, 0),
            "CAM CT 22",
            "Rio Claro",
            HERE,
            team_names=("Team member A",),
            kept_answers=(WrittenAnswer(question=NOTES, text="Heavy rain"),),
        )
        # The entries that the later Givens describe: 60 m and 20 m from the station, and the
        # three ways that the team wrote it.
        add(
            VisitAction.REVISION,
            typed_time(2025, 3, 28, 9, 0),
            "CAMCT22",
            "Rio Claro",
            _north(HERE, 60),
        )
        add(
            VisitAction.REVISION,
            typed_time(2025, 5, 7, 11, 53),
            "CAM 22",
            "Rio Klaro",
            _north(HERE, 20),
        )
        add(VisitAction.RETRIEVAL, typed_time(2025, 7, 2, 9, 0), "CAM22", "rio claro", HERE)
        for action, month, day, camera in (
            (VisitAction.PLACEMENT, 7, 23, "CAM CT22"),
            (VisitAction.REVISION, 9, 19, "CAM 22"),
            (VisitAction.RETRIEVAL, 11, 7, "CAM 22"),
        ):
            add(
                action,
                typed_time(2025, month, day, 9, 0),
                camera,
                "Bosque Alto",
                _BOSQUE_ALTO,
                altitude_metres=_BOSQUE_ALTO_ALTITUDE,
            )

    @_step(Keyword.GIVEN, r"camera 22 was placed at .*")
    def _camera_22_placed(self, _: re.Match[str]) -> None:
        assert [e for e in self.register.epicollect.entries.values() if e.camera_label == "CAM 22"]

    @_step(Keyword.GIVEN, r'the team wrote the station "Rio Claro" three ways')
    def _three_ways(self, _: re.Match[str]) -> None:
        written = {e.station_name for e in self.register.epicollect.entries.values()}
        assert {"Rio Claro", "Rio Klaro", "rio claro"} <= written

    @_step(Keyword.GIVEN, r'an(other)? entry typed "[^"]+" has its reading .* from the station')
    def _reading(self, _: re.Match[str]) -> None:
        # Camera 22's revisions are 60 m and 20 m away, and another camera's placement 400 m.
        assert self.register.epicollect.entries

    @_step(Keyword.GIVEN, r"the control photos of camera 31 disagree with its retrieval of .*")
    @_step(Keyword.GIVEN, r"the last stretch of camera 31 has 18 nights, .*")
    def _camera_31(self, _: re.Match[str]) -> None:
        # Camera 31 was placed by hand on 1 August, and its card's import found the stretch.
        station = self._listed_or_new("ST31", _at(31))
        start = dt.datetime(2025, 8, 1, 14, 0, tzinfo=dt.UTC)
        camera = self.register.camera("CAM 31")
        recorded = self._place(new_deployment(camera, frozenset(), start=start, station=station))
        self.register.times.spans[recorded] = [
            Period(start=dt.date(2025, 9, 21), end=dt.date(2025, 10, 9))
        ]
        self.entries.add(
            VisitAction.RETRIEVAL, typed_time(2025, 10, 9, 9, 0), "CAM 31", "ST31", _at(31)
        )

    def _listed_or_new(self, code: str, point: Position) -> StationId:
        if not self.register.rows(StationRow, StationRow.code == code):
            self._station_listed(code, point, camera="CAM 901")
        return self._station_id(code)

    @_step(Keyword.GIVEN, r"the import cannot rebuild the times of camera 31 after .*")
    def _cannot_rebuild(self, _: re.Match[str]) -> None:
        assert self.register.times.spans

    @_step(Keyword.GIVEN, r"the form of 2025 asks neither question on the clock")
    def _no_clock_questions(self, _: re.Match[str]) -> None:
        assert all(e.clock_found_wrong is None for e in self.register.epicollect.entries.values())

    @_step(Keyword.GIVEN, r"camera 20 was placed on 22 August 2025 for biodiversity and .*")
    def _camera_20(self, _: re.Match[str]) -> None:
        self.new_entry = self.entries.add(
            VisitAction.PLACEMENT,
            typed_time(2025, 8, 22, 9, 0),
            "CAM 20",
            "Paramo 20",
            _at(20),
            purposes=("Biodiversidad", "Carroña"),
            carcass=CarcassAnswer(supplied=True, animal="chicken", weight=2.5, state="fresh"),
        )

    @_step(Keyword.WHEN, r"the coordinator imports the register on 23 October 2026, .*")
    def _imports_year(self, _: re.Match[str]) -> None:
        on = dt.datetime(2026, 10, 23, 15, 0, tzinfo=dt.UTC)
        self.register.clock.advance(on - self.register.clock.now())
        year = Period(start=dt.date(2025, 1, 1), end=dt.date(2025, 12, 31))
        self.request = self.request.model_copy(update={"period": year})
        self.preview = self._preview()

    @_step(Keyword.THEN, r"the time zone starts as UTC-5")
    def _zone(self, _: re.Match[str]) -> None:
        first = self._deployment_of(self._preview(), "CAM 22", "Rio Claro")
        assert first.start == dt.datetime(2025, 2, 27, 14, 0, tzinfo=dt.UTC)

    @_step(Keyword.THEN, r"PACHA builds 164 deployments, with 145 cameras .*")
    def _counts(self, _: re.Match[str]) -> None:
        preview = self._preview()
        spellings = sum(len(c.spellings) for c in preview.cameras)
        written = sum(len(s.spellings) for s in preview.stations)
        assert (len(preview.deployments), len(preview.cameras), spellings) == (164, 145, 238)
        assert (len(preview.stations), written) == (173, 262)

    @_step(Keyword.THEN, r"camera 22's entries make two deployments")
    def _two(self, _: re.Match[str]) -> None:
        preview = self._preview()
        stations = [d.station_label for d in preview.deployments if d.camera_label == "CAM 22"]
        assert sorted(stations) == ["Bosque Alto", "Rio Claro"]

    @_step(Keyword.THEN, r'the placement at "Rio Claro" makes camera 22 Deployed, .*')
    def _states(self, _: re.Match[str]) -> None:
        # The camera's state follows the visits that the confirmation records, so the preview
        # shows the order that leads to it, and the step after the confirmation reads it.
        first = self._deployment_of(self._preview(), "CAM 22", "Rio Claro")
        assert [v.action for v in first.visits] == [
            VisitAction.PLACEMENT,
            VisitAction.REVISION,
            VisitAction.REVISION,
            VisitAction.RETRIEVAL,
        ]
        assert first.end is not None
        assert first.end.date() == dt.date(2025, 7, 2)

    @_step(Keyword.THEN, r'the entries 60 m and 20 m from "Rio Claro" join that station')
    def _join(self, _: re.Match[str]) -> None:
        preview = self._preview()
        station = self._station_id("Rio Claro")
        (group,) = [s for s in preview.stations if s.station == station]
        assert group.spellings == frozenset({"Rio Claro", "Rio Klaro", "rio claro"})
        assert self._deployment_of(preview, "CAM 22", "Rio Claro").doubts == ()

    @_step(Keyword.THEN, r"the entry 400 m away becomes a proposed new station with a doubt")
    def _far(self, _: re.Match[str]) -> None:
        doubted = [s for s in self._preview().stations if s.doubt is not None]
        (far,) = doubted
        assert far.proposed_new
        assert far.spellings == frozenset({"Rio Claro"})
        assert far.doubt is not None
        assert far.doubt.kind is DoubtKind.NEW_STATION_FAR_FROM_NAME

    def _stretch(self) -> ImportDoubt:
        """Give the doubt of camera 31's unrecoverable stretch."""
        built = self._deployment_of(self._preview(), "CAM 31")
        (doubt,) = [d for d in built.doubts if "18 noches" in d.reason]
        return doubt

    @_step(Keyword.THEN, r"PACHA marks the stretch of camera 31 as a doubt")
    def _marked(self, _: re.Match[str]) -> None:
        assert self._stretch().built_deployment is not None

    @_step(Keyword.THEN, r'its 18 nights, from .* are marked "hora no recuperable" .*')
    def _nights(self, _: re.Match[str]) -> None:
        assert "hora no recuperable" in self._stretch().proposed_fix
        assert "esfuerzo" in self._stretch().proposed_fix

    @_step(Keyword.THEN, r"its media count only for which species were seen")
    def _species_only(self, _: re.Match[str]) -> None:
        # The fix takes the nights out of the effort alone, so their media stay for the species.
        assert "fuera del esfuerzo" in self._stretch().proposed_fix

    @_step(Keyword.THEN, r"no visit carries answers on the clock, .*")
    def _no_clock(self, _: re.Match[str]) -> None:
        visits = [v for d in self._preview().deployments for v in d.visits]
        assert visits
        assert all(
            v.clock_found_wrong is None and v.camera_time_before_correction is None for v in visits
        )

    @_step(Keyword.THEN, r"the deployment of camera 20 carries both purposes as values, .*")
    @_step(Keyword.THEN, r"the purposes create or fill no survey")
    @_step(Keyword.THEN, r"the deployment of camera 20 has carcass as its feature and bait .*")
    @_step(Keyword.THEN, r"the chicken's weight and state stay for viewing")
    def _camera_20_planned(self, _: re.Match[str]) -> None:
        # The preview shows no purpose and no carcass, so it shows the deployment that takes
        # them, and the step after the confirmation reads what PACHA recorded.
        built = self._deployment_of(self._preview(), "CAM 20")
        assert [v.action for v in built.visits] == [VisitAction.PLACEMENT]

    @_step(Keyword.WHEN, r"the coordinator confirms the deployments without doubts")
    def _confirms_clear(self, _: re.Match[str]) -> None:
        self.recorded_before = self._listed()
        self._confirm(self.preview)

    @_step(Keyword.THEN, r"PACHA records them with who imported them and when")
    def _recorded(self, _: re.Match[str]) -> None:
        clear = [d for d in self.preview.deployments if not d.doubts]
        assert clear
        assert self._listed() == self.recorded_before + len(clear)
        (detail,) = self._details("CAM 20")
        assert self.new_entry is not None
        self._assert_imported(self.new_entry)
        assert detail.purposes == frozenset({"Biodiversidad", "Carroña"})
        assert detail.survey_efforts == ()
        assert detail.visits
        (row,) = self.register.rows(DeploymentRow, DeploymentRow.id == str(detail.deployment))
        assert (row.feature_type, row.bait_use) == (FeatureType.CARCASS, True)
        carcass = self._detail(detail.deployment).carcass
        assert carcass is not None
        assert (carcass.animal, carcass.state) == ("chicken", "fresh")
        assert carcass.weight is not None

    @_step(Keyword.THEN, r'"CAM 22" enters the cameras')
    def _enters(self, _: re.Match[str]) -> None:
        cameras = self.register.service.list_cameras(COORDINATOR, CameraState.REGISTERED, None)
        assert self.register.camera_id("CAM 22") in {c.camera for c in cameras}

    @_step(Keyword.THEN, r"the five visits that took a card out wait for their cards")
    def _waiting(self, _: re.Match[str]) -> None:
        taken = [
            visit
            for detail in self._details("CAM 22")
            for visit in detail.visits
            if visit.action is not VisitAction.PLACEMENT
        ]
        assert len(taken) == 5
        assert all(not v.cards_out for v in taken)

    @_step(Keyword.THEN, r"each visit's GPS reading, .* go to the coordinators' folder")
    def _private(self, _: re.Match[str]) -> None:
        assert self._details("CAM 22")
        kept = repr(self.register.folder_secrets.private_values)
        assert "Team member A" in kept
        assert "Heavy rain" in kept
        assert str(_BOSQUE_ALTO.latitude) in kept
        assert str(_BOSQUE_ALTO_ALTITUDE) in kept

    @_step(Keyword.THEN, r"the shared folder holds only the station's code and its height band")
    def _shared(self, _: re.Match[str]) -> None:
        assert self._details("CAM 22")
        shared = self._shared_records()
        assert b"Bosque Alto" in shared
        assert "3500\u20134000 m".encode() in shared
        private = ("Team member A", "Heavy rain", str(_BOSQUE_ALTO.latitude))
        for value in (*private, str(_BOSQUE_ALTO_ALTITUDE)):
            assert value.encode() not in shared

    # What the flows on registered visits share.

    def _import_all(self, on: dt.datetime) -> None:
        """Import every entry of the project on a day, with no doubt left to answer."""
        self.register.clock.advance(on - self.register.clock.now())
        self._confirm(self._preview())

    def _visit_of(self, camera: str, moment: dt.datetime) -> VisitView:
        """Give the visit of a camera's deployments that the team made at a moment."""
        return next(
            visit
            for detail in self._details(camera)
            for visit in detail.visits
            if visit.moment == _instant(moment)
        )

    def _history(self) -> dict[DeploymentId, _Shown]:
        """Give every deployment's dates and visits, as its screen shows them."""
        rows = self.register.rows(DeploymentRow, DeploymentRow.deleted_at.is_null())
        details = [self._detail(DeploymentId(uuid.UUID(row.id))) for row in rows]
        return {d.deployment: _Shown(d.start, d.end, tuple(d.visits)) for d in details}

    def _confirm_changes(self, changes: VisitChanges) -> None:
        self.register.service.confirm_visit_changes(COORDINATOR, changes)

    def _correct(self, visit: VisitId, **answer: object) -> None:
        """Correct one answer of a registered visit in PACHA, as her screen does (D-656)."""
        left = dict.fromkeys(VisitCorrection.model_fields, None) | {"visit": visit}
        correction = VisitCorrection.model_validate(left | answer)
        self._confirm_changes(_changes(visit_corrections=(correction,)))

    def _team_retypes(self, moment: dt.datetime, camera: str) -> None:
        """Change in Epicollect the camera of the entry that the team typed at a moment."""
        project = self.register.epicollect
        old = next(e for e in project.entries.values() if e.typed_moment == moment)
        project.add(
            dataclasses.replace(
                old, camera_label=camera, camera_typed=None, uploaded_at=self.register.clock.now()
            )
        )

    def _advance_to(self, moment: dt.datetime) -> None:
        self.register.clock.advance(moment - self.register.clock.now())

    # V13: a replaced client app.

    @_step(Keyword.GIVEN, r"the Epicollect project is connected, and .* second coordinator")
    def _two_coordinators(self, _: re.Match[str]) -> None:
        self._connect()
        # The second coordinator's computer took the app when that coordinator last updated it.
        self.second_app.keep_secret(*_OLD_APP)
        self.entries.add(
            VisitAction.PLACEMENT, typed_time(2026, 10, 1, 9, 0), "CAM 201", "ST21", HERE
        )
        self._confirm(self._preview())
        self.history = self._history()

    @_step(Keyword.GIVEN, r"on 20 October 2026 a manager replaced the project's client app .*")
    def _manager_replaced(self, _: re.Match[str]) -> None:
        self._advance_to(dt.datetime(2026, 10, 20, 15, 0, tzinfo=dt.UTC))
        assert self.register.secrets.secret == _OLD_APP

    @_step(Keyword.WHEN, r"the coordinator gives PACHA the new client ID and secret")
    def _gives_app(self, _: re.Match[str]) -> None:
        self.register.service.replace_epicollect_client_app(COORDINATOR, *_NEW_APP)

    @_step(Keyword.THEN, r"PACHA checks the access and shows .* with the new client app")
    def _connected_anew(self, _: re.Match[str]) -> None:
        view = self.register.service.get_epicollect_connection(COORDINATOR)
        assert view.state is EpicollectConnectionState.CONNECTED
        assert self.register.epicollect.checked[-1] == _NEW_APP[0]

    @_step(Keyword.THEN, r"PACHA keeps the new secret in the coordinators' folder and .*")
    def _new_secret_kept(self, _: re.Match[str]) -> None:
        assert self.register.service.get_epicollect_connection(COORDINATOR).project_name == PROJECT
        assert self.register.folder_secrets.secret == _NEW_APP
        assert self.register.secrets.secret == _NEW_APP

    @_step(Keyword.THEN, r"PACHA removes the old secret from the folder and .* at once")
    def _old_secret_gone(self, _: re.Match[str]) -> None:
        assert self.register.service.get_epicollect_connection(COORDINATOR).project_name == PROJECT
        kept = (self.register.folder_secrets.secret, self.register.secrets.secret)
        assert _OLD_APP[1] not in repr(kept)

    @_step(Keyword.THEN, r"the deployments already imported stay as they are")
    def _deployments_stay(self, _: re.Match[str]) -> None:
        assert self._listed() == len(self.history)
        assert self._history() == self.history

    @_step(Keyword.WHEN, r"the second coordinator's computer makes its next update, .*")
    def _second_updates(self, _: re.Match[str]) -> None:
        self._advance_to(dt.datetime(2026, 10, 21, 13, 30, tzinfo=dt.UTC))
        with world_in(self.register.folder / "second", start=self.register.clock.now()) as world:
            world.computer("second").synchronise(SynchronisationTrigger.CLOCK)
        # The coordinators' folder holds what the first computer wrote at the replacement.
        folder = FolderClientApp(FakeFolderFiles())
        assert self.register.folder_secrets.secret is not None
        folder.replace_secret(*self.register.folder_secrets.secret)
        follow_folder_app(self.second_app, lambda: folder, InlineApart())

    @_step(Keyword.THEN, r"that computer removes the old secret from its secure store")
    def _second_dropped(self, _: re.Match[str]) -> None:
        assert self.register.service.get_epicollect_connection(COORDINATOR).project_name == PROJECT
        assert self.second_app.client_app() == ClientApp(*_NEW_APP)

    # V14: an entry changed in Epicollect after it was registered.

    @_step(Keyword.GIVEN, r"the revision of camera 22 of 7 May 2025 .* typed at 11:53")
    def _revision_registered(self, _: re.Match[str]) -> None:
        self._connect()
        self._station_listed("Rio Claro", HERE)
        for camera in ("CAM 22", "CAM 23", "CAM 24"):
            self.entries.add(
                VisitAction.PLACEMENT, typed_time(2025, 2, 27, 9, 0), camera, "Rio Claro", HERE
            )
            self.entries.add(
                VisitAction.RETRIEVAL, typed_time(2025, 7, 2, 9, 0), camera, "Rio Claro", HERE
            )
        for typed in (typed_time(2025, 3, 28, 9, 0), typed_time(2025, 5, 7, 11, 53)):
            self.entries.add(VisitAction.REVISION, typed, "CAM 22", "Rio Claro", HERE)
        self._import_all(dt.datetime(2026, 10, 1, 15, 0, tzinfo=dt.UTC))
        self.visit = self._visit_of("CAM 22", typed_time(2025, 5, 7, 11, 53)).visit

    @_step(Keyword.GIVEN, r"on 15 October 2026 the coordinator corrected its time to 09:53 .*")
    def _time_corrected(self, _: re.Match[str]) -> None:
        self._advance_to(dt.datetime(2026, 10, 15, 15, 0, tzinfo=dt.UTC))
        assert self.visit is not None
        self._correct(self.visit, moment=dt.datetime(2025, 5, 7, 14, 53, tzinfo=dt.UTC))

    @_step(Keyword.GIVEN, r"on 20 October 2026 the field team changed its camera .*")
    def _camera_retyped(self, _: re.Match[str]) -> None:
        self._advance_to(dt.datetime(2026, 10, 20, 15, 0, tzinfo=dt.UTC))
        self._team_retypes(typed_time(2025, 5, 7, 11, 53), "CAM 23")

    @_step(Keyword.WHEN, r"the coordinator imports the register again")
    def _imports_again(self, _: re.Match[str]) -> None:
        self.history = self._history()
        found = self.register.service.list_visit_answer_changes(COORDINATOR, self.request)
        self.answers = {c.question: c for c in found}
        assert {c.visit for c in found} == {self.visit}

    @_step(Keyword.THEN, r"PACHA shows the visit answer by answer beside what PACHA holds")
    def _answer_by_answer(self, _: re.Match[str]) -> None:
        found = self.register.service.list_visit_answer_changes(COORDINATOR, self.request)
        assert {c.question: c.held_answer for c in found} == {
            c.question: c.held_answer for c in self.answers.values()
        }
        assert self.answers[_CAMERA].held_answer == "CAM 22"

    @_step(Keyword.THEN, r'PACHA proposes the camera "(?P<camera>[^"]+)"')
    def _proposes_camera(self, found: re.Match[str]) -> None:
        assert self.answers[_CAMERA].epicollect_answer == found["camera"]
        assert self.register.service.list_visit_answer_changes(COORDINATOR, self.request)

    @_step(Keyword.THEN, r"PACHA keeps the time 09:53, since Epicollect did not change the time")
    def _time_kept(self, _: re.Match[str]) -> None:
        found = self.register.service.list_visit_answer_changes(COORDINATOR, self.request)
        assert all(c.epicollect_answer is None for c in found if c.question == _TIME)
        shown = self._visit_of("CAM 22", typed_time(2025, 5, 7, 9, 53))
        assert shown.visit == self.visit

    @_step(Keyword.THEN, r"nothing changes until the coordinator confirms")
    @_step(Keyword.THEN, r"nothing changes until the coordinator chooses one and confirms")
    def _unchanged(self, _: re.Match[str]) -> None:
        assert self.register.service.list_visit_answer_changes(COORDINATOR, self.request)
        assert self._history() == self.history

    @_step(Keyword.WHEN, r'the coordinator accepts "CAM 23"')
    def _accepts_camera(self, _: re.Match[str]) -> None:
        assert self.visit is not None
        choice = AnswerChoice(
            visit=self.visit, question=_CAMERA, chosen_source=AnswerSource.EPICOLLECT
        )
        self.changes = _changes(answer_choices=(choice,))

    def _rebuild_of(self, camera: str) -> DeploymentRebuild:
        """Give the rebuild of the one deployment of a camera among those the changes touch."""
        (detail,) = self._details(camera)
        found = self.register.service.list_deployment_rebuilds(COORDINATOR, self.changes)
        return next(r for r in found if r.deployment == detail.deployment)

    @_step(Keyword.THEN, r"PACHA builds again the deployments of that visit and shows them .*")
    def _rebuilt(self, _: re.Match[str]) -> None:
        touched = {self._details(c)[0].deployment for c in ("CAM 22", "CAM 23")}
        found = self.register.service.list_deployment_rebuilds(COORDINATOR, self.changes)
        assert {r.deployment for r in found} == touched

    @_step(Keyword.THEN, r'the deployment of "CAM 22" at "Rio Claro" no longer holds .*')
    def _left(self, _: re.Match[str]) -> None:
        # The rebuild shows dates and no visits; the step after the confirmation reads them.
        rebuild = self._rebuild_of("CAM 22")
        assert (rebuild.after.start, rebuild.after.end) == _RIO_CLARO_DATES
        assert rebuild.doubts == ()

    @_step(Keyword.THEN, r'the deployment of "CAM 23" at "Rio Claro", over the same dates, .*')
    def _joined(self, _: re.Match[str]) -> None:
        rebuild = self._rebuild_of("CAM 23")
        assert (rebuild.after.start, rebuild.after.end) == _RIO_CLARO_DATES
        assert rebuild.doubts == ()

    @_step(Keyword.WHEN, r"the coordinator confirms( them)?")
    def _confirms_changes(self, _: re.Match[str]) -> None:
        self.history = self._history()
        self._confirm_changes(self.changes)

    @_step(Keyword.THEN, r'PACHA records the visit with "CAM 23" and the time 09:53, .*')
    def _recorded_move(self, _: re.Match[str]) -> None:
        (detail,) = self._details("CAM 23")
        moved = next(v for v in detail.visits if v.visit == self.visit)
        assert moved.moment == dt.datetime(2025, 5, 7, 14, 53, tzinfo=dt.UTC)
        assert (moved.changed_by, moved.changed_at) == (COORDINATOR, self.register.clock.now())
        assert self.visit not in {v.visit for d in self._details("CAM 22") for v in d.visits}

    @_step(Keyword.THEN, r"no other visit and no other deployment changes")
    def _others_kept(self, _: re.Match[str]) -> None:
        def others(history: dict[DeploymentId, _Shown]) -> dict[DeploymentId, _Shown]:
            return {d: shown.without(self.visit) for d, shown in history.items()}

        assert self._listed() == len(self.history)
        assert others(self._history()) == others(self.history)

    @_step(Keyword.GIVEN, r'the coordinator corrected in PACHA the camera .* to "CAM 24"')
    def _camera_corrected(self, _: re.Match[str]) -> None:
        self.visit = self._visit_of("CAM 22", typed_time(2025, 3, 28, 9, 0)).visit
        self._correct(self.visit, camera=self.register.camera_id("CAM 24"))

    @_step(Keyword.GIVEN, r'the field team changed the camera of that entry .* to "CAM 23"')
    def _other_retyped(self, _: re.Match[str]) -> None:
        self.register.clock.advance(dt.timedelta(hours=1))
        self._team_retypes(typed_time(2025, 3, 28, 9, 0), "CAM 23")

    @_step(Keyword.THEN, r'PACHA shows "CAM 23" and "CAM 24" side by side .*')
    def _side_by_side(self, _: re.Match[str]) -> None:
        found = self.register.service.list_visit_answer_changes(COORDINATOR, self.request)
        camera = next(c for c in found if c.question == _CAMERA)
        assert (camera.epicollect_answer, camera.coordinator_answer) == ("CAM 23", "CAM 24")

    # V16: entries deleted in Epicollect.

    @_step(Keyword.GIVEN, r"two visits brought from Epicollect on 18 October 2026 .*")
    def _two_deleted(self, _: re.Match[str]) -> None:
        self._connect()
        day = functools.partial(typed_time, 2026, 10, 18)
        for camera, station, point in (("CAM 50", "ST03", _at(3)), ("CAM 51", "ST20", _at(20))):
            self.entries.add(
                VisitAction.PLACEMENT, typed_time(2026, 10, 1, 9, 0), camera, station, point
            )
        gone = [
            self.entries.add(VisitAction.REVISION, day(9, 50), "CAM 50", "ST03", _at(3)),
            self.entries.add(VisitAction.REVISION, day(10, 40), "CAM 51", "ST20", _at(20)),
        ]
        self.entries.add(VisitAction.REVISION, day(10, 5), "CAM 50", "ST03", _at(3))
        self._import_all(dt.datetime(2026, 10, 18, 22, 0, tzinfo=dt.UTC))
        for left in gone:
            del self.register.epicollect.entries[left.id]

    @_step(Keyword.GIVEN, r"another registered visit at .* as the visit of 09:50")
    def _repeated(self, _: re.Match[str]) -> None:
        repeating = self._visit_of("CAM 50", typed_time(2026, 10, 18, 10, 5))
        assert repeating.action is VisitAction.REVISION

    @_step(Keyword.GIVEN, r'the visit of 09:50 holds the card "(?P<card>[^"]+)"')
    def _holds_card(self, found: re.Match[str]) -> None:
        # The register keeps a card's identifier and no label (row QFR4-9 of the docs page).
        self.card = CardId(uuid.uuid5(uuid.NAMESPACE_URL, found["card"]))
        early = self._visit_of("CAM 50", typed_time(2026, 10, 18, 9, 50)).visit
        visit = one(self.register, VisitRow, Visit, VisitRow.id == str(early))
        writer = RecordWriter(self.register.outbox, self.register.clock, KEY, self.register.own)
        writer.append(COORDINATOR, dataclasses.replace(visit, card_taken_out=self.card))

    @_step(Keyword.WHEN, r"PACHA runs its daily check on 19 October 2026 at 07:40")
    def _daily_check(self, _: re.Match[str]) -> None:
        self._advance_to(dt.datetime(2026, 10, 19, 12, 40, tzinfo=dt.UTC))
        self.early = self._visit_of("CAM 50", typed_time(2026, 10, 18, 9, 50)).visit
        self.repeating = self._visit_of("CAM 50", typed_time(2026, 10, 18, 10, 5)).visit
        self.other = self._visit_of("CAM 51", typed_time(2026, 10, 18, 10, 40)).visit
        assert self.register.service.list_visits_deleted_in_epicollect(COORDINATOR)

    def _suggested(self, visit: VisitId) -> DeletedEntrySuggestion:
        found = self.register.service.list_visits_deleted_in_epicollect(COORDINATOR)
        return next(s for s in found if s.visit.visit == visit)

    @_step(Keyword.THEN, r'PACHA suggests deleting the visit of 09:50 at "ST03"')
    def _suggests_deleting(self, _: re.Match[str]) -> None:
        assert self._suggested(self.early).suggestion is DeletedEntryAction.DELETE_VISIT

    @_step(Keyword.THEN, r'PACHA suggests keeping the visit of 10:40 at "ST20", saying why')
    def _suggests_keeping(self, _: re.Match[str]) -> None:
        found = self._suggested(self.other)
        assert found.suggestion is DeletedEntryAction.KEEP_VISIT
        assert found.reason is SuggestionReason.NOT_REPEATED_BY_ANY_VISIT

    @_step(Keyword.THEN, r'PACHA shows the card "ST03_R5" and proposes to move it .*')
    def _proposes_move(self, _: re.Match[str]) -> None:
        found = self._suggested(self.early)
        assert (found.card_to_move, found.repeating_visit) == (str(self.card), self.repeating)

    @_step(Keyword.WHEN, r"the coordinator accepts both suggestions and agrees to the move")
    def _accepts_both(self, _: re.Match[str]) -> None:
        self.changes = _changes(
            visit_deletions=(
                VisitDeletion(visit=self.early, delete=True, move_card_to=self.repeating),
                VisitDeletion(visit=self.other, delete=False, move_card_to=None),
            )
        )

    @_step(Keyword.THEN, r'PACHA shows the deployment at "ST03" built again without .*')
    def _rebuilt_without(self, _: re.Match[str]) -> None:
        rebuild = self._rebuild_of("CAM 50")
        before, after = rebuild.before, rebuild.after
        assert (after.start, after.end, after.trap_nights) == (
            before.start,
            before.end,
            before.trap_nights,
        )

    @_step(Keyword.THEN, r'"ST03_R5" is recorded at the visit of 10:05')
    def _card_moved(self, _: re.Match[str]) -> None:
        shown = self._visit_of("CAM 50", typed_time(2026, 10, 18, 10, 5))
        assert shown.cards_out == frozenset({str(self.card)})

    @_step(Keyword.THEN, r'the history of "ST03" no longer shows the visit of 09:50')
    def _gone(self, _: re.Match[str]) -> None:
        (detail,) = self._details("CAM 50")
        assert self.early not in {v.visit for v in detail.visits}

    @_step(Keyword.THEN, r'the history of "ST20" says that its visit is no longer in Epicollect')
    def _marked_gone(self, _: re.Match[str]) -> None:
        shown = self._visit_of("CAM 51", typed_time(2026, 10, 18, 10, 40))
        assert shown.no_longer_in_epicollect

    @_step(Keyword.THEN, r"the check of 20 October 2026 does not offer the visit at .* again")
    def _not_offered(self, _: re.Match[str]) -> None:
        self._advance_to(dt.datetime(2026, 10, 20, 12, 40, tzinfo=dt.UTC))
        assert self.register.service.list_visits_deleted_in_epicollect(COORDINATOR) == []

    # E14: visits that cannot all be true.

    @_step(Keyword.GIVEN, r'eight cameras, "CAM 21" among them, were placed .*')
    def _eight_cameras(self, _: re.Match[str]) -> None:
        self._connect()
        add = self.entries.add
        for number, kilometres in enumerate((30, 33, 36, 39, 42, 45, 48, 54)):
            camera = f"CAM {21 if number == 0 else 60 + number}"
            first, point = typed_time(2025, 2, 24, 9, 0), _at(3 * number)
            add(VisitAction.PLACEMENT, first, camera, f"Loma {number}", point)
            again = typed_time(2025, 7, 22, 9, 0) + dt.timedelta(days=number * 27 // 7)
            away = _north(point, kilometres * 1_000)
            add(VisitAction.PLACEMENT, again, camera, f"Cumbre {number}", away)

    def _two_places(self, camera: str, station: int) -> None:
        """Place a camera twice, 190 km apart, with no retrieval between."""
        add = self.entries.add
        point = _at(station)
        first = typed_time(2025, 3, 19, 9, 0)
        add(VisitAction.PLACEMENT, first, camera, f"Rio {camera}", point)
        again = typed_time(2025, 7, 15, 9, 0)
        add(VisitAction.PLACEMENT, again, camera, f"Valle {camera}", _north(point, 190_000))

    @_step(Keyword.GIVEN, r'"CAM 118" was placed on 19 March 2025 .* at its first place')
    def _camera_118(self, _: re.Match[str]) -> None:
        self._two_places("CAM 118", 40)

    @_step(Keyword.GIVEN, r'"CAM 119" was placed on 19 March 2025 .* on 2 August 2025')
    def _camera_119(self, _: re.Match[str]) -> None:
        self._two_places("CAM 119", 50)
        self.entries.add(
            VisitAction.REVISION,
            typed_time(2025, 8, 2, 9, 0),
            "CAM 119",
            "Rio CAM 119",
            _at(50),
        )

    @_step(Keyword.GIVEN, r'"CAM 20" was placed and moved 251 m on 22 August 2025')
    def _camera_20_moved(self, _: re.Match[str]) -> None:
        start, later = typed_time(2025, 8, 22, 9, 0), typed_time(2025, 8, 22, 15, 0)
        self.entries.add(VisitAction.PLACEMENT, start, "CAM 20", "Paramo 20", _at(20))
        away = _north(_at(20), _MOVED_METRES)
        self.entries.add(VisitAction.RELOCATION, later, "CAM 20", "Paramo 20", away)

    @_step(Keyword.WHEN, r"the coordinator imports the register of 2025")
    def _imports_2025(self, _: re.Match[str]) -> None:
        self._advance_to(dt.datetime(2026, 10, 23, 15, 0, tzinfo=dt.UTC))
        year = Period(start=dt.date(2025, 1, 1), end=dt.date(2025, 12, 31))
        self.request = self.request.model_copy(update={"period": year})
        self.history = self._history()
        self.preview = self._preview()

    def _doubts_of(self, camera: str) -> dict[DoubtKind, ImportDoubt]:
        """Give the doubts of the first deployment that the import builds for a camera."""
        built = [d for d in self.preview.deployments if d.camera_label == camera]
        first = min(built, key=lambda d: d.start)
        return {d.kind: d for d in self._doubts() if d.built_deployment == first.built_deployment}

    @_step(Keyword.THEN, r'PACHA marks the first deployment of "CAM 21" as missing its retrieval')
    def _missing(self, _: re.Match[str]) -> None:
        assert DoubtKind.MISSING_RETRIEVAL in self._doubts_of("CAM 21")

    @_step(Keyword.THEN, r"PACHA proposes to end it at the last photo of its last card .*")
    def _proposes_end(self, _: re.Match[str]) -> None:
        fix = self._doubts_of("CAM 21")[DoubtKind.MISSING_RETRIEVAL].proposed_fix
        assert "última foto con hora confirmada" in fix

    @_step(Keyword.THEN, r'PACHA makes the same proposal for "CAM 118"')
    def _same_for_118(self, _: re.Match[str]) -> None:
        fix = self._doubts_of("CAM 118")[DoubtKind.MISSING_RETRIEVAL].proposed_fix
        assert "última foto con hora confirmada" in fix

    @_step(Keyword.THEN, r'PACHA offers "CAM 119" as two cameras .* with a missing retrieval')
    def _two_or_one(self, _: re.Match[str]) -> None:
        # The visit that shows the camera at its first place again lands in the second
        # deployment, so the offer stands there, beside the first one's missing retrieval.
        assert DoubtKind.MISSING_RETRIEVAL in self._doubts_of("CAM 119")
        built = {
            d.built_deployment for d in self.preview.deployments if d.camera_label == "CAM 119"
        }
        (offer,) = [
            d
            for d in self._doubts()
            if d.built_deployment in built and d.kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES
        ]
        assert "dos cámaras" in offer.proposed_fix
        assert "retiro que falta" in offer.proposed_fix

    @_step(Keyword.THEN, r'the move of "CAM 20" ends its deployment and starts a new one .*')
    def _moved(self, _: re.Match[str]) -> None:
        built = [d for d in self.preview.deployments if d.camera_label == "CAM 20"]
        old, new = sorted(built, key=lambda d: d.start)
        assert old.end == new.start
        kinds = {d.kind for d in self._doubts() if d.built_deployment == new.built_deployment}
        assert DoubtKind.MOVE_TO_NEW_STATION in kinds

    @_step(Keyword.THEN, r"the 18 nights of camera 31 stay out of the effort, .*")
    def _nights_out(self, _: re.Match[str]) -> None:
        assert self._doubts()
        fix = self._stretch().proposed_fix
        assert "fuera del esfuerzo" in fix
        assert "hora no recuperable" in fix

    @_step(Keyword.THEN, r"nothing changes until the coordinator confirms or changes each fix")
    def _nothing_yet(self, _: re.Match[str]) -> None:
        assert self._doubts()
        assert self._history() == self.history

    @_step(Keyword.WHEN, r"the coordinator confirms each fix")
    def _confirms_fixes(self, _: re.Match[str]) -> None:
        starts = {d.built_deployment: d.start for d in self.preview.deployments}
        # No card of these deployments was imported, so her date ends each one that misses its
        # retrieval, the day after its start. She names a second camera for the two places.
        second = self.register.camera("CAM 219")
        fixes = [
            DoubtResolution(
                doubt=d.doubt,
                accepted_fix=True,
                end_date=(
                    starts[d.built_deployment] + dt.timedelta(days=1)
                    if d.kind is DoubtKind.MISSING_RETRIEVAL and d.built_deployment is not None
                    else None
                ),
                camera=second if d.kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES else None,
            )
            for d in self._doubts()
        ]
        self._confirm(self.preview, *fixes)

    @_step(Keyword.THEN, r"PACHA records the deployments as confirmed")
    def _recorded_fixed(self, _: re.Match[str]) -> None:
        # Camera 31's deployment was recorded before the import, which only continues it.
        new = [d for d in self.preview.deployments if d.camera_label != "CAM 31"]
        assert self._listed() == len(self.history) + len(new)
        assert self._details("CAM 21")[0].end is not None
        (second,) = self._details("CAM 219")
        assert second.end is None

    # E15: a placement typed by hand that an entry already holds.

    @_step(Keyword.GIVEN, r"an Epicollect entry not yet registered holds the placement .*")
    def _entry_waits(self, _: re.Match[str]) -> None:
        self._connect()
        self._station_listed("Rio Claro", HERE)
        placed = typed_time(2025, 2, 27, 9, 0)
        self.new_entry = self.entries.add(
            VisitAction.PLACEMENT, placed, "CAM 22", "Rio Claro", HERE
        )
        camera = self.register.camera("CAM 22")
        station = self._station_id("Rio Claro")
        key = (camera, station, dt.date(2025, 2, 27), VisitAction.PLACEMENT)
        self.register.epicollect.found[key] = self.new_entry.id
        self.by_hand = new_deployment(camera, frozenset(), start=_instant(placed), station=station)

    def _existing(self) -> ExistingRegistration:
        assert self.by_hand.station is not None
        found = self.register.service.get_existing_registration(
            COORDINATOR,
            self.by_hand.camera,
            self.by_hand.station,
            dt.date(2025, 2, 27),
            VisitAction.PLACEMENT,
        )
        assert found is not None
        return found

    @_step(Keyword.WHEN, r"the coordinator records by hand a deployment .*")
    def _by_hand(self, _: re.Match[str]) -> None:
        self.existing = self._existing()

    @_step(Keyword.THEN, r"PACHA says, before saving, that an Epicollect entry .*")
    def _says_waiting(self, _: re.Match[str]) -> None:
        assert self._existing().registered_visit is None
        assert self._listed() == 1

    @_step(Keyword.THEN, r"PACHA offers to register the entry instead")
    def _offers(self, _: re.Match[str]) -> None:
        assert self.new_entry is not None
        assert self._existing().entry_not_registered == self.new_entry.id

    @_step(Keyword.WHEN, r"the coordinator registers the entry")
    def _registers(self, _: re.Match[str]) -> None:
        self._confirm(self._preview())

    @_step(Keyword.WHEN, r"the coordinator tries again to save the deployment typed by hand")
    def _saves_again(self, _: re.Match[str]) -> None:
        try:
            self._place(self.by_hand)
        except DeploymentAlreadyRegistered as refused:
            self.refusal = refused

    @_step(Keyword.THEN, r"PACHA says the placement is already registered")
    def _says_registered(self, _: re.Match[str]) -> None:
        assert isinstance(self.refusal, DeploymentAlreadyRegistered)
        assert self._existing().registered_visit is not None

    @_step(Keyword.THEN, r"PACHA saves nothing twice")
    def _nothing_twice(self, _: re.Match[str]) -> None:
        # The station's earlier deployment and the one that the entry gave.
        assert self._listed() == 2
