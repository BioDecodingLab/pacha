"""The steps of flow V6 of UC-51: the yearly line on the field register's notes and audio.

The Field register's real service writes its file in the data folder that the home reads, so the
line, the answer and the bin run over one set of rows. Two steps look ahead in time, after 30
days and after a year. A Then step changes nothing, so each runs on a copy of the data folder.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import datetime as dt
import re
import uuid
from collections.abc import Callable
from contextlib import ExitStack, closing
from pathlib import Path
from typing import Final

from pacha.field_register.records import NOTES_ANSWER
from pacha.field_register.recycle_bin import RecycleBin
from pacha.field_register.tables import KeptAnswerRow, VisitRow, open_own_file
from pacha.shared_kernel.dtos import RegisterErasurePreview
from pacha.shared_kernel.enumerations import (
    FileState,
    PendingItemKind,
    RegisterNotesAnswer,
    Role,
)
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import PersonId, VisitId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Fingerprint
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.clock import FakeClock
from tests.support.field_register import FakeOrganisations, RegisterWorld
from tests.support.module_files import ModuleFiles
from tests.support.waiting_membership import WaitingMembership
from tests.support.waiting_work import WaitingWork, home_opened_on

_ANSWERED_ON: Final = dt.datetime(2026, 11, 4, 15, 0, tzinfo=dt.UTC)
"""The morning of 4 November 2026 on which Valeria Montes answers."""
_RECORDINGS: Final = 14
_TYPED_NOTES: Final = 3
_BIN_DAYS: Final = dt.timedelta(days=30)

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


class RegisterLineFlow:
    """The steps of one scenario of flow V6."""

    # The step that answers «no» fills this, and a later step compares with it.
    preview: RegisterErasurePreview

    def __init__(self, folder: Path, stack: ExitStack) -> None:
        """Keep the data folder and the stack that closes what a step opens.

        Args:
            folder: The data folder, which holds the shell's file and gets the other files.
            stack: Closes the register's file with the scenario.
        """
        self.folder = folder
        self.stack = stack
        self._register: RegisterWorld | None = None
        self.coordinators: dict[str, PersonId] = {}
        self.visits: list[tuple[object, ...]] = []

    @property
    def register(self) -> RegisterWorld:
        """The register of the scenario, which the first Given step opens."""
        assert self._register is not None, "a Given step opens the register before it is read"
        return self._register

    def snapshot(self) -> bytes:
        """Digest the register's file and records; empty before a step opens it."""
        return b"" if self._register is None else self._register.snapshot()

    def run(self, keyword: Keyword, step: Step) -> None:
        """Perform a step of the flow; a step without a handler fails the scenario."""
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-51 flow V6 has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    def _advance_to(self, moment: dt.datetime) -> None:
        """Move the scenario's clock, which the register and each home read."""
        self.register.clock.advance(moment - self.register.clock.now())

    def _line_of(self, member: PersonId, folder: Path) -> list[int]:
        """Give the count of the yearly line on a coordinator's home; empty without the line."""
        shown = home_opened_on(folder, self.register.clock, member)
        return [
            item.count
            for role in shown.roles
            for item in role.items
            if item.kind is PendingItemKind.REGISTER_NOTES_YEARLY_LINE
        ]

    def _kept(self) -> list[KeptAnswerRow]:
        return list(self.register.rows(KeptAnswerRow))

    def _visit_rows(self) -> list[tuple[object, ...]]:
        """Give every visit with its standard answers, as the register holds them."""
        with self.register.own.bound():
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            return sorted((tuple(row) for row in VisitRow.select().tuples().iterator()), key=str)

    @_step(Keyword.GIVEN, r"the field register holds typed notes and 14 audio recordings .*")
    def _notes(self, _: re.Match[str]) -> None:
        # The home reads the file of every module, so each one exists before the register's.
        WaitingWork(ModuleFiles(self.folder))
        self._register = self.stack.enter_context(RegisterWorld.open(self.folder))
        survey = self.register.survey("Monitoring 2026")
        self.register.deployment(self.register.camera("CAM 207"), frozenset({survey}))
        (row,) = self.register.rows(VisitRow)
        visit = VisitId(uuid.UUID(row.id))
        for number in range(_TYPED_NOTES):
            self.register.kept_answer(visit, f"An invented note {number}")
        for number in range(_RECORDINGS):
            recording = Fingerprint(f"{number:064x}")
            self.register.kept_answer(visit, "", recording=recording)
        self.visits = self._visit_rows()

    @_step(Keyword.GIVEN, r"Teresa Ortega is also a coordinator")
    def _second_coordinator(self, _: re.Match[str]) -> None:
        work = WaitingWork(ModuleFiles(self.folder))
        for name in ("Valeria Montes", "Teresa Ortega"):
            self.coordinators[name] = work.person(name, Role.COORDINATOR)

    @_step(Keyword.WHEN, r"Valeria Montes, a coordinator, answers «no» on 4 November 2026 .*")
    def _answers_no(self, _: re.Match[str]) -> None:
        self._advance_to(_ANSWERED_ON)
        # The line shows on both homes before the answer, so the later step sees it leave.
        for member in self.coordinators.values():
            assert self._line_of(member, self.folder) == [_TYPED_NOTES + _RECORDINGS]
        valeria = self.coordinators["Valeria Montes"]
        self.preview = self.register.service.get_register_erasure_preview(valeria)

    @_step(Keyword.THEN, r"PACHA first shows what would go: .*")
    def _shows_what_goes(self, _: re.Match[str]) -> None:
        valeria = self.coordinators["Valeria Montes"]
        shown = self.register.service.get_register_erasure_preview(valeria)
        assert (shown.typed_notes, shown.recordings) == (_TYPED_NOTES, _RECORDINGS)
        assert shown == self.preview

    @_step(Keyword.WHEN, r"Valeria Montes confirms")
    def _confirms(self, _: re.Match[str]) -> None:
        valeria = self.coordinators["Valeria Montes"]
        self.register.service.answer_register_notes_line(valeria, RegisterNotesAnswer.ERASE)
        self._put_in_outbox(self.folder)

    @_step(Keyword.THEN, r"PACHA records the answer, signed by Valeria Montes")
    def _signed(self, _: re.Match[str]) -> None:
        assert self._answer().author == self.coordinators["Valeria Montes"]

    @_step(Keyword.THEN, r"PACHA sends the typed notes and the 14 audio recordings to .*")
    def _binned(self, _: re.Match[str]) -> None:
        kept = self._kept()
        assert len(kept) == _TYPED_NOTES + _RECORDINGS
        assert {row.file_state for row in kept} == {FileState.IN_THE_RECYCLE_BIN.value}

    def _answer(self) -> Record:
        (answer,) = [r for r in self.register.outbox.waiting.made if r.type == NOTES_ANSWER]
        return answer

    def _put_in_outbox(self, folder: Path) -> None:
        """Put the answer in the outbox, from which the home dates the last answer."""
        # The register's fake outbox keeps its records in memory, and the home reads the file.
        WaitingMembership(WaitingWork(ModuleFiles(folder))).append(self._answer())

    def _copy(self, name: str) -> Path:
        """Copy the register's and the members' files, so a step can look ahead and change none."""
        copy = self.folder / name
        for module in (Module.FIELD_REGISTER, Module.SYNCHRONISATION):
            source = own_file_path(self.folder, module)
            target = own_file_path(copy, module)
            target.parent.mkdir(parents=True, exist_ok=True)
            with closing(open_file(source)) as old, closing(open_file(target)) as new:
                old.backup(new)
        # The home reads the other modules' files too, which this creates empty.
        self._put_in_outbox(copy)
        return copy

    @_step(Keyword.THEN, r"after the 30 days PACHA erases them .*")
    def _erased(self, _: re.Match[str]) -> None:
        copy = self._copy("after-thirty-days")
        with open_own_file(copy) as own:
            for days, erased in ((_BIN_DAYS - dt.timedelta(seconds=1), 0), (_BIN_DAYS, 17)):
                clock = FakeClock(_ANSWERED_ON + days)
                assert RecycleBin(own, clock, FakeOrganisations()).erase_due() == erased
            with own.bound():
                rows = list(KeptAnswerRow.select())
        assert {(row.file_state, row.text) for row in rows} == {(FileState.ERASED.value, None)}
        assert len(rows) == _TYPED_NOTES + _RECORDINGS

    @_step(Keyword.THEN, r"the visits keep their standard answers, .*")
    def _visits_kept(self, _: re.Match[str]) -> None:
        assert self._visit_rows() == self.visits

    @_step(Keyword.THEN, r"the line leaves the first screen of every coordinator, .*")
    def _line_leaves(self, _: re.Match[str]) -> None:
        for member in self.coordinators.values():
            assert self._line_of(member, self.folder) == []

    @_step(Keyword.THEN, r"PACHA asks again on 4 November 2027")
    def _asks_again(self, _: re.Match[str]) -> None:
        # The «no» leaves no note in use, so the line has something to ask about only once a
        # later visit brings a note.
        copy = self._copy("a-year-later")
        ModuleFiles(copy).arrange(
            Module.FIELD_REGISTER,
            "kept_answer",
            {"text": "A note of a later visit", "file_state": FileState.AVAILABLE},
        )
        valeria = self.coordinators["Valeria Montes"]
        for day, line in ((3, []), (4, [1])):
            self._advance_to(_ANSWERED_ON.replace(year=2027, day=day))
            assert self._line_of(valeria, copy) == line
