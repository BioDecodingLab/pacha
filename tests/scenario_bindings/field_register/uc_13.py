"""The scenario binding of UC-13, Manage deployments: the import's connection, files and lists.

Flows V8, V15, E9, E10 and E11 run against the register's own file and a fake Epicollect project.
E8 runs to the step that reads the connected form while the project cannot be reached, and
reports pending there (point QFR4-12 of docs/design/field-register.md). The flows that read
deployments, their checks and their restores run through uc_13_deployments.py. The flows that
import the register, V6, V9, V13, V14, V16, E14 and E15, run through uc_13_imports.py. The flows
of ``_WAITING`` report pending: main-retrieve waits for the nights marked «hora no recuperable».
The scenario rules report a flow pending before any step reaches this binding when it names a
skeleton operation, as V1, V5, V7 and V12 do with the effort report and the camera operation
matrix.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import contextlib
import dataclasses
import datetime as dt
import hashlib
import re
import zipfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.domain import Camera, Station
from pacha.field_register.errors import EntryAlreadyRegistered
from pacha.field_register.ports import EpicollectAccessError, EpicollectReadState
from pacha.field_register.records import RecordWriter
from pacha.field_register.tables import MappedQuestionRow, MemoryCardRow, VisitRow
from pacha.shared_kernel.dtos import (
    FormQuestion,
    ImportPreview,
    ImportRequest,
    QuestionMatch,
    RegisteredEntry,
)
from pacha.shared_kernel.enumerations import (
    ConnectionFailure,
    EpicollectConnectionState,
    RegisterFileProblem,
    VisitAction,
    VisitAnswerKind,
)
from tests.acceptance.steps.scenario import PENDING, Keyword, Step
from tests.contract_bindings.field_register.epicollect import (
    CLIENT,
    MAPPING,
    NEW_CLIENT,
    NOTES,
    PROJECT,
    confirm_all,
    request,
    season,
    visit_entry,
)
from tests.contract_bindings.field_register.import_queries import FORM
from tests.scenario_bindings.field_register.uc_13_card_dates import CardDatesFlow
from tests.scenario_bindings.field_register.uc_13_deployments import FLOWS, DeploymentFlows
from tests.scenario_bindings.field_register.uc_13_imports import BEFORE_THE_IMPORTS, ImportFlows
from tests.scenario_bindings.field_register.uc_13_imports import FLOWS as IMPORT_FLOWS
from tests.support.field_register import (
    COORDINATOR,
    KEY,
    ORGANISATION,
    RegisterWorld,
    typed_time,
)
from tests.support.media_world import MediaWorld

_WAITING: Final = {
    "main-retrieve": "the nights marked «hora no recuperable», which no merged task derives",
}
"""The flows that this binding leaves pending, each with what it waits for (FRQ3-10)."""
_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_OFFSET: Final = dt.timedelta(hours=-5)
_MATCHED: Final = frozenset(
    {
        *MAPPING,
        QuestionMatch(question="9_Propositos", meaning=VisitAnswerKind.PURPOSES),
        QuestionMatch(question="10_Carcasa", meaning=VisitAnswerKind.CARCASS),
    }
)
_SERIES: Final = (("CAM", 106), ("PTR", 59), ("CEN", 13))


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclasses.dataclass
# pylint: disable-next=too-many-public-methods,too-many-instance-attributes  # One handler per step, and one attribute per flow's state.
class ManageDeploymentsWorld:
    """One computer's register with its fake Epicollect project.

    Attributes:
        register: The register's world.
        refused: The error of the act that the last When step expected PACHA to refuse.
        preview: The preview that the last When step read.
        lists: The form lists that the last When step read, as cameras, stations, cards and
            other spellings.
        matrix: The spreadsheet that the coordinator gave.
        export: The export of the project that the coordinator gave.
        flows: The steps of the flows that read deployments, in uc_13_deployments.py.
        card_dates: The steps of flow E6, which join the register with Media, in
            uc_13_card_dates.py.
        imports: The steps of the flows that import the register, in uc_13_imports.py.
    """

    register: RegisterWorld
    flows: DeploymentFlows
    card_dates: CardDatesFlow
    imports: ImportFlows
    refused: Exception | None = None
    preview: ImportPreview | None = None
    lists: tuple[int, int, int, int] = (0, 0, 0, 0)
    matrix: str = ""
    export: str = ""

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def snapshot(self) -> bytes:
        """Digest the register's file and the records made, and Media's once flow E6 opened it."""
        made = self.register.snapshot() + self.card_dates.snapshot() + self.imports.snapshot()
        return hashlib.sha256(made).digest()

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.flow in FLOWS:
            self.flows.run(keyword, step)
            return
        if step.flow in IMPORT_FLOWS:
            self.imports.run(keyword, step)
            return
        if step.flow == "E6" and self.card_dates.run(keyword, step):
            return
        if step.flow in _WAITING:
            pytest.skip(
                f"{PENDING} UC-13 flow {step.flow} waits for {_WAITING[step.flow]} (uc_13.py)"
            )
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-13 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    def _connect(self) -> None:
        self.register.service.connect_epicollect_project(COORDINATOR, PROJECT, *CLIENT)

    def _file(self, name: str, text: bytes, *, entries: bool) -> str:
        """Write an invented register file in the test's folder and give its path."""
        path = self.register.folder / name
        path.write_bytes(text)
        if entries:
            found = season(self.register, 60, camera="CAM 203", station="ST23")
            self.register.epicollect.entries.clear()
            self.register.epicollect.files[str(path)] = (found, list(FORM))
        return str(path)

    @_step(Keyword.GIVEN, r"the coordinator is identified")
    def coordinator_identified(self, found: re.Match[str]) -> None:
        """The world's coordinator holds the role from the start."""
        del found
        assert self.register.is_coordinator(COORDINATOR)

    # V8: connect the project and save the form's mapping.
    @_step(
        Keyword.GIVEN,
        r'the organisation\'s Epicollect project has the form "Visitas a las estaciones"',
    )
    def project_has_form(self, found: re.Match[str]) -> None:
        """Give the form its questions, the purposes and the carcass among them."""
        del found
        self.register.epicollect.questions = [
            *FORM,
            FormQuestion(position=9, title="9_Propositos"),
            FormQuestion(position=10, title="10_Carcasa"),
        ]

    @_step(Keyword.GIVEN, r"a manager of the project created its client app on its details page")
    def client_app_created(self, found: re.Match[str]) -> None:
        """The fake project accepts every client app while it refuses none."""
        del found
        assert not self.register.epicollect.refusing

    @_step(
        Keyword.WHEN,
        r"the coordinator gives the project's name and the client ID and client secret of its "
        r"client app on 12 October 2026",
    )
    def connect(self, found: re.Match[str]) -> None:
        """Connect the project with the client app."""
        del found
        self._connect()

    @_step(Keyword.THEN, r"PACHA checks the access and shows the questions of the form as columns")
    def form_as_columns(self, found: re.Match[str]) -> None:
        """The project checked the client app, and the form's questions come in order."""
        del found
        assert self.register.epicollect.checked == [CLIENT[0]]
        shown = self.register.service.list_form_questions(COORDINATOR)
        assert [q.position for q in shown] == sorted(q.position for q in shown)
        assert len(shown) == len(FORM) + 2

    @_step(
        Keyword.THEN,
        r"PACHA keeps the client secret in the coordinators' folder and in the computer's secure "
        r"store",
    )
    def secret_kept(self, found: re.Match[str]) -> None:
        """Both places keep the secret, and the connection stands."""
        del found
        assert self.register.secrets.secret == CLIENT
        assert self.register.folder_secrets.secret == CLIENT
        view = self.register.service.get_epicollect_connection(COORDINATOR)
        assert (view.state, view.project_name) == (EpicollectConnectionState.CONNECTED, PROJECT)

    @_step(
        Keyword.WHEN,
        r"the coordinator matches the form's questions once, the purposes and the carcass "
        r"questions among them",
    )
    def match_questions(self, found: re.Match[str]) -> None:
        """Save the mapping of every question."""
        del found
        self.register.service.save_form_mapping(COORDINATOR, set(_MATCHED))

    @_step(Keyword.THEN, r"PACHA saves the mapping")
    def mapping_saved(self, found: re.Match[str]) -> None:
        """The register keeps one line per match, and every question of the form is matched."""
        del found
        lines = {(r.question, r.meaning) for r in self.register.rows(MappedQuestionRow)}
        assert lines == {(m.question, m.meaning.value) for m in _MATCHED}
        shown = self.register.service.list_form_questions(COORDINATOR)
        assert {q.title for q in shown} == {m.question for m in _MATCHED}

    @_step(
        Keyword.THEN,
        r"a later import from the same form, an exported file among them, uses it at once",
    )
    def mapping_used(self, found: re.Match[str]) -> None:
        """An import from the project and one from an exported file both read their entries."""
        del found
        season(self.register, 70)
        shown = self.register.service.get_import_preview(COORDINATOR, request(frozenset()))
        assert len(shown.deployments) == 1
        path = self.register.folder / "export.csv"
        path.write_text("ec5_uuid,3_Accion\n1,Colocación\n", encoding="utf-8")
        entries = list(self.register.epicollect.entries.values())
        self.register.epicollect.files[str(path)] = (entries, self.register.epicollect.questions)
        from_file = _from_file(str(path))
        assert (
            len(self.register.service.get_import_preview(COORDINATOR, from_file).deployments) == 1
        )

    # E9: a refused client app.
    @_step(
        Keyword.GIVEN,
        r"PACHA last read the Epicollect project's entries on 19 October 2026 at 17:40",
    )
    def last_read(self, found: re.Match[str]) -> None:
        """Connect the project, and note its last read at 17:40 at UTC minus five."""
        del found
        self._connect()
        read_at = dt.datetime(2026, 10, 19, 22, 40, tzinfo=dt.UTC)
        self.register.epicollect.state = EpicollectReadState(last_read_at=read_at, failure=None)

    @_step(Keyword.GIVEN, r"a manager of the project removed its client app")
    def client_app_removed(self, found: re.Match[str]) -> None:
        """The project refuses every client app from now on."""
        del found
        self.register.epicollect.refusing = True

    @_step(Keyword.WHEN, r"PACHA tries to read the project on 20 October 2026")
    def try_to_read(self, found: re.Match[str]) -> None:
        """Ask for the preview, which the project refuses."""
        del found
        with pytest.raises(EpicollectAccessError) as raised:
            self.register.service.get_import_preview(COORDINATOR, request(frozenset()))
        self.refused = raised.value

    @_step(Keyword.THEN, r"PACHA says that Epicollect refuses the client ID and secret")
    def says_refused(self, found: re.Match[str]) -> None:
        """The connection shows the refusal."""
        del found
        view = self.register.service.get_epicollect_connection(COORDINATOR)
        assert view.failure is ConnectionFailure.ACCESS_REFUSED

    @_step(Keyword.THEN, r"PACHA says that it last read entries on 19 October 2026 at 17:40")
    def says_last_read(self, found: re.Match[str]) -> None:
        """The connection shows the last read, at 17:40 at UTC minus five."""
        del found
        view = self.register.service.get_epicollect_connection(COORDINATOR)
        assert view.last_read_at == dt.datetime(2026, 10, 19, 22, 40, tzinfo=dt.UTC)

    @_step(Keyword.WHEN, r"the coordinator gives the client ID and secret of a new client app")
    def new_client_app(self, found: re.Match[str]) -> None:
        """The manager created a new client app, and the coordinator gives it to PACHA."""
        del found
        self.register.epicollect.refusing = False
        self.register.service.replace_epicollect_client_app(COORDINATOR, *NEW_CLIENT)

    @_step(
        Keyword.THEN,
        r"PACHA checks the access and shows the project connected with the new client app",
    )
    def connected_again(self, found: re.Match[str]) -> None:
        """The project checked the new client app, and the connection stands."""
        del found
        assert self.register.epicollect.checked[-1] == NEW_CLIENT[0]
        view = self.register.service.get_epicollect_connection(COORDINATOR)
        assert (view.state, view.project_name) == (EpicollectConnectionState.CONNECTED, PROJECT)

    # E10: a file that is no export.
    @_step(Keyword.WHEN, r'the coordinator gives PACHA the Excel matrix "(?P<name>[^"]+)"')
    def give_matrix(self, found: re.Match[str]) -> None:
        """Ask for the preview of an invented spreadsheet, which PACHA refuses (P3)."""
        path = self.register.folder / found["name"]
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("xl/workbook.xml", "<workbook/>")
        matrix = _from_file(str(path))
        with pytest.raises(ValueError, match="no export") as raised:
            self.register.service.get_import_preview(COORDINATOR, matrix)
        self.refused = raised.value
        self.matrix = str(path)

    @_step(
        Keyword.THEN,
        r"PACHA says it reads only an export of the Epicollect project, in CSV or JSON",
    )
    def says_export_only(self, found: re.Match[str]) -> None:
        """The file's problem names it as no export."""
        del found
        problem = self.register.service.get_register_file_problem(COORDINATOR, self.matrix)
        assert problem in set(RegisterFileProblem)
        assert self.refused is not None

    @_step(Keyword.THEN, r"PACHA says it does not read an Excel matrix in version 1")
    def says_no_matrix(self, found: re.Match[str]) -> None:
        """The file's problem is the Excel matrix (D-676)."""
        del found
        problem = self.register.service.get_register_file_problem(COORDINATOR, self.matrix)
        assert problem is RegisterFileProblem.EXCEL_MATRIX

    @_step(Keyword.THEN, r"PACHA reads nothing")
    def reads_nothing(self, found: re.Match[str]) -> None:
        """No visit exists, and the file still has its problem."""
        del found
        assert not self.register.rows(VisitRow)
        problem = self.register.service.get_register_file_problem(COORDINATOR, self.matrix)
        assert problem is RegisterFileProblem.EXCEL_MATRIX

    @_step(Keyword.WHEN, r"the coordinator gives an export of the project in CSV instead")
    def give_csv(self, found: re.Match[str]) -> None:
        """Ask for the preview of an invented export of the project."""
        del found
        path = self._file("visitas-2025.csv", b"ec5_uuid,3_Accion\n1,Colocacion\n", entries=True)
        export = _from_file(path)
        self.preview = self.register.service.get_import_preview(COORDINATOR, export)
        self.export = path

    @_step(Keyword.THEN, r"PACHA reads its entries")
    def reads_entries(self, found: re.Match[str]) -> None:
        """The export's season makes one deployment of CAM 203."""
        del found
        export = _from_file(self.export)
        shown = self.register.service.get_import_preview(COORDINATOR, export)
        assert [b.camera_label for b in shown.deployments] == ["CAM 203"]

    # E11: entries confirmed meanwhile on another computer.
    @_step(
        Keyword.GIVEN,
        r"PACHA shows the same four Epicollect entries on the coordinator's office computer and "
        r"field laptop on 19 October 2026",
    )
    def four_entries(self, found: re.Match[str]) -> None:
        """Put a placement, two revisions and a retrieval in the project."""
        del found
        season(self.register)
        self.register.epicollect.add(
            visit_entry(4, VisitAction.REVISION, typed_time(2026, 4, 1, 9, 0))
        )

    @_step(Keyword.GIVEN, r"the coordinator confirmed them on the field laptop at 09:10")
    def confirmed_on_laptop(self, found: re.Match[str]) -> None:
        """Confirm the four entries at 09:10 at UTC minus five."""
        del found
        self._at(dt.datetime(2026, 10, 20, 14, 10, tzinfo=dt.UTC))
        self.register.service.confirm_import(COORDINATOR, confirm_all(self.register, frozenset()))

    @_step(Keyword.WHEN, r"the coordinator confirms them on the office computer at 09:12")
    def confirm_again(self, found: re.Match[str]) -> None:
        """Confirm the same entries two minutes later, which PACHA refuses."""
        del found
        self._at(dt.datetime(2026, 10, 20, 14, 12, tzinfo=dt.UTC))
        with pytest.raises(EntryAlreadyRegistered) as raised:
            self.register.service.confirm_import(
                COORDINATOR, confirm_all(self.register, frozenset())
            )
        self.refused = raised.value

    @_step(
        Keyword.THEN,
        r"PACHA shows that the four were recorded at 09:10 from the field laptop, by the "
        r"coordinator",
    )
    def recorded_at_ten_past(self, found: re.Match[str]) -> None:
        """Each of the four entries was registered by the coordinator at 09:10."""
        del found
        shown = self.register.service.list_registered_entries(
            COORDINATOR, set(self.register.epicollect.entries)
        )
        at = dt.datetime(2026, 10, 20, 14, 10, tzinfo=dt.UTC)
        assert {(e.registered_by, e.registered_at) for e in shown} == {(COORDINATOR, at)}
        assert len(shown) == len(self.register.epicollect.entries)

    @_step(Keyword.THEN, r"PACHA records none of them twice")
    def none_twice(self, found: re.Match[str]) -> None:
        """The register holds one visit per entry."""
        del found
        shown = self.register.service.list_registered_entries(
            COORDINATOR, set(self.register.epicollect.entries)
        )
        assert all(isinstance(e, RegisteredEntry) for e in shown)
        assert len(self.register.rows(VisitRow)) == len(self.register.epicollect.entries)

    def _at(self, instant: dt.datetime) -> None:
        """Move the fake clock forward to an instant."""
        self.register.clock.advance(instant - self.register.clock.now())

    # V15: the lists for the form.
    @_step(
        Keyword.GIVEN,
        r"PACHA holds 145 cameras, 173 stations and 178 cards for the 2026 season",
    )
    def holds_lists(self, found: re.Match[str]) -> None:
        """Record 145 cameras and 173 stations; the cards come with the next step."""
        del found
        cameras = [Camera.create(f"CAM {n}", ORGANISATION) for n in range(1, 146)]
        stations = [Station.create(f"ST{n:03d}", ORGANISATION) for n in range(1, 174)]
        writer = RecordWriter(self.register.outbox, self.register.clock, KEY, self.register.own)
        writer.append(COORDINATOR, *cameras, *stations)

    @_step(
        Keyword.GIVEN,
        r"the 2025 register holds 481 card ids, which group into 106 cards of the series "
        r'"CAM", 59 of the series "PTR" and 13 of the series "CEN"',
    )
    def card_ids(self, found: re.Match[str]) -> None:
        """Keep each card's spelling, and a second spelling for 79 of the 178 cards."""
        del found
        spellings = [
            f"{series}{n:02d}_R1" for series, count in _SERIES for n in range(1, count + 1)
        ]
        spellings += [s.lower().replace("_", "-") for s in spellings[:79]]
        with self.register.own.bound():
            for number, spelling in enumerate(spellings):
                MemoryCardRow.create(
                    id=f"card-{number}", identifier=spelling, organisation=str(ORGANISATION)
                )

    @_step(
        Keyword.GIVEN,
        r'on 12 November 2026 the field team placed "CAM 23" at a station not yet listed and '
        r'typed "Loma Verde" in the box for a new station',
    )
    def placed_at_new_station(self, found: re.Match[str]) -> None:
        """Put the placement in the project."""
        del found
        self.register.epicollect.add(
            visit_entry(
                90,
                VisitAction.PLACEMENT,
                typed_time(2026, 11, 12, 9, 0),
                camera="CAM 23",
                station="Loma Verde",
            )
        )

    @_step(Keyword.WHEN, r"the coordinator asks for the lists for the form")
    def ask_lists(self, found: re.Match[str]) -> None:
        """Read the lists."""
        del found
        lists = self.register.service.get_form_lists(COORDINATOR)
        self.lists = (
            len(lists.cameras),
            len(lists.stations),
            len(lists.cards),
            len(lists.other_card_spellings),
        )

    @_step(
        Keyword.THEN,
        r"PACHA presents its cameras, its stations and its cards as three lists for the form's "
        r"search questions",
    )
    def three_lists(self, found: re.Match[str]) -> None:
        """The lists hold 145 cameras, 173 stations and 178 cards."""
        del found
        lists = self.register.service.get_form_lists(COORDINATOR)
        assert (len(lists.cameras), len(lists.stations), len(lists.cards)) == (145, 173, 178)
        assert self.lists[:3] == (145, 173, 178)

    @_step(Keyword.THEN, r"PACHA lists 79 other spellings of card ids for the coordinator to check")
    def other_spellings(self, found: re.Match[str]) -> None:
        """The other spellings number 79."""
        del found
        assert len(self.register.service.get_form_lists(COORDINATOR).other_card_spellings) == 79

    @_step(
        Keyword.THEN,
        r"PACHA proposes the two optional questions on the clock: whether the team found the "
        r"clock wrong, and the time the camera showed before the correction",
    )
    def clock_questions(self, found: re.Match[str]) -> None:
        """The lists propose both questions on the clock (D-1036)."""
        del found
        proposed = self.register.service.get_form_lists(COORDINATOR).proposed_questions
        assert proposed == (
            VisitAnswerKind.CLOCK_FOUND_WRONG,
            VisitAnswerKind.CAMERA_TIME_BEFORE_CORRECTION,
        )

    @_step(Keyword.WHEN, r"the coordinator imports the register")
    def import_register(self, found: re.Match[str]) -> None:
        """Read the preview of the project's entries."""
        del found
        self.preview = self.register.service.get_import_preview(COORDINATOR, request(frozenset()))

    @_step(Keyword.THEN, r'PACHA proposes "Loma Verde" as a new station')
    def new_station(self, found: re.Match[str]) -> None:
        """The preview proposes the typed station as new."""
        del found
        shown = self.register.service.get_import_preview(COORDINATOR, request(frozenset()))
        assert [(g.spellings, g.proposed_new) for g in shown.stations] == [
            (frozenset({"Loma Verde"}), True)
        ]

    @_step(Keyword.WHEN, r"the coordinator confirms it as a new station")
    def confirm_station(self, found: re.Match[str]) -> None:
        """Confirm the deployment, which creates the station."""
        del found
        self.register.service.confirm_import(COORDINATOR, confirm_all(self.register, frozenset()))

    @_step(
        Keyword.THEN,
        r'"Loma Verde" joins the list of stations for the next import into the form',
    )
    def station_listed(self, found: re.Match[str]) -> None:
        """The form's list of stations holds the new station."""
        del found
        assert "Loma Verde" in self.register.service.get_form_lists(COORDINATOR).stations

    # E8: a new question of an exported file.
    @_step(Keyword.GIVEN, r"PACHA cannot reach the Epicollect project on 21 October 2026")
    def unreachable(self, found: re.Match[str]) -> None:
        """Connect and map the project, which then refuses every read."""
        del found
        self._connect()
        self.register.service.save_form_mapping(COORDINATOR, set(MAPPING))
        self.register.epicollect.refusing = True

    @_step(
        Keyword.GIVEN,
        r'the export "(?P<name>[^"]+)" was made after someone added the question '
        r'"Observaciones" to the form',
    )
    def export_with_new_question(self, found: re.Match[str]) -> None:
        """Write an export whose columns add «14_Observaciones»."""
        path = self._file(found["name"], b"ec5_uuid,14_Observaciones\n1,Lluvia\n", entries=True)
        entries, questions = self.register.epicollect.files[path]
        self.register.epicollect.files[path] = (
            entries,
            [*questions, FormQuestion(position=14, title=NOTES)],
        )
        self.export = path

    @_step(Keyword.WHEN, r'the coordinator imports "(?P<name>[^"]+)"')
    def import_file(self, found: re.Match[str]) -> None:
        """Read the preview of the export."""
        export = _from_file(str(self.register.folder / found["name"]))
        self.preview = self.register.service.get_import_preview(COORDINATOR, export)

    @_step(
        Keyword.THEN,
        r'PACHA uses the saved mapping and names the new column "14_Observaciones", which '
        r"matches nothing",
    )
    def names_new_column(self, found: re.Match[str]) -> None:
        """The preview reads the export, and the changed questions name the new column."""
        del found
        assert self.preview is not None
        assert len(self.preview.deployments) == 1
        changed = self.register.service.list_changed_questions(COORDINATOR, self.export)
        assert [(c.question, c.change.value) for c in changed] == [(NOTES, "New")]

    @_step(Keyword.WHEN, r'the coordinator leaves "14_Observaciones" unmatched')
    def leave_unmatched(self, found: re.Match[str]) -> None:
        """Save the mapping again without the new column."""
        del found
        self.register.service.save_form_mapping(COORDINATOR, set(MAPPING))

    @_step(Keyword.THEN, r"PACHA saves the new mapping")
    def new_mapping_saved(self, found: re.Match[str]) -> None:
        """The step's row reads the connected form, which E8 cannot reach (QFR4-12)."""
        del found
        pytest.skip(
            f"{PENDING} UC-13 flow E8 reads the connected form through list_form_questions "
            "while the project cannot be reached; the planner decides the file's reading"
        )


def _from_file(path: str) -> ImportRequest:
    """Give the request of an import from an exported file, at UTC minus five."""
    return request(frozenset()).model_copy(update={"register_file": path})


@contextlib.contextmanager
def open_world(folder: Path) -> Iterator[ManageDeploymentsWorld]:
    """Open a fresh register in the scenario's folder, with Media's world opened on demand.

    Args:
        folder: A folder of the scenario's own.

    Yields:
        The world.
    """
    with contextlib.ExitStack() as stack, RegisterWorld.open(folder / "register") as register:
        yield ManageDeploymentsWorld(
            register,
            DeploymentFlows(register),
            CardDatesFlow(register, lambda: stack.enter_context(MediaWorld.open(folder / "media"))),
            ImportFlows(
                lambda: stack.enter_context(
                    RegisterWorld.open(folder / "imports", start=BEFORE_THE_IMPORTS)
                )
            ),
        )
