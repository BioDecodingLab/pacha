"""The scenario binding of UC-50, Follow background work: its flows on five invented computers.

Each person works on a computer of her own, a file of the shell and a clock of its own, except
the shared office computer that two people use. A module's part is played through the kernel's
way to start a task and report it: the world starts each task, advances it, finishes, fails or
stops it, as the module that runs the task would (QA-9; D-1059). The steps whose whole claim
belongs to another module check the shell's side where one exists. Where no merged code makes the
claim, the step skips the scenario with «pending:» and names what it waits for, so a scenario
never passes on a claim that nobody checked.

A Then step may not change the state it reads, so a module's reaction to a cancel, the safe
point that ends Stopping, runs in the When step that cancels, and the Then steps read what
that step recorded and what the list shows afterwards (UC-50 E2).

The following steps wait for other modules, and the scenarios of UC-50 V1, V3 and E1 report
pending at them:

- V1: the list of backups not yet cleaned, which Media serves through ``backups_not_cleaned`` and
  ``list_backups_not_cleaned``, still skeletons (D-958). The shell's own list of background work is
  another list. The unit tests of the shell carry the later steps of V1, the cancelled run 19 and
  the warning of evaluation 14.
- V3: the order of the start after a power cut. The scenario plays the start on a computer whose
  Synchronisation and membership runs for real, as ``uc_50_restart`` describes, and checks every
  other claim of it. The step that says the network tasks continue «only then» waits for the
  reaction that runs the missed synchronisation first, which no merged code makes. That step
  notes its reason, and the scenario's last step skips with «pending:» and the reason, so the
  steps between them run and none of their claims goes unread.
- E1: the retries of a download after 1, 2 and 4 minutes, which the module that runs photo
  downloads owns (UC-50 E1.1, D-571). The steps of the failed upload come after that one, and
  this world holds the shell alone, so they wait for a binding over Synchronisation's upload.
  The scenario of UC-10 E29 plays the same upload and its notice for real (D-971).

The reason a task waits for the daily limit has no call in the kernel's way to report a task, so
the world arranges that state as a row (UC-50 main.2; D-936).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-public-methods  # One handler for each step of the use case.
# pylint: disable=too-many-lines  # One handler for each step of the use case's flows.

import datetime as dt
import re
import tempfile
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell import store
from pacha.desktop_shell.domain import (
    CANCELLED_RUN_REASON,
    LISTED_FOR,
    HardwareQueue,
    OutsideFacts,
)
from pacha.desktop_shell.work import ShellTaskProgress
from pacha.shared_kernel.dtos import BackgroundTask, CancelWarning, SignedInPerson
from pacha.shared_kernel.enumerations import (
    DiskLockState,
    RestartReason,
    SynchronisationScope,
    TaskAction,
    TaskKind,
    TaskState,
)
from pacha.shared_kernel.identifiers import PersonId, TaskId
from pacha.shared_kernel.work import HardwareUse
from pacha.synchronisation.schedule import ExchangePolicy
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.desktop_shell.uc_50_restart import RestartingSynchronisation
from tests.support.desktop_shell import FakeDiskLock, ShellSetup, person_named, shell_in
from tests.support.export_fakes import ScriptedWork
from tests.support.publication import PublicationWorld

_COMPUTERS: Final = ("valeria", "martin", "office", "ivan", "lorena")
_ORGANISATION: Final = "Aurora Foundation"
_GROUP: Final = "Boreal University Group"
_MONDAY: Final = dt.datetime(2030, 1, 7, tzinfo=dt.UTC)
_SEVEN_DAYS: Final = LISTED_FOR
_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    """Register a method as the handler of the steps whose text matches the pattern in full."""

    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclass
class _Task:
    """A task that the world started: where it runs, whose it is and its report."""

    computer: str
    person: PersonId
    handle: ShellTaskProgress


_WAITING: Final = {
    "V5": (
        "restart_photo_transfer has its body, but this world holds the shell alone, so no transfer"
        " skips its complete photos: Synchronisation goes on with a restarted upload, and Media's"
        " AssignmentMedia starts the download of a restarted one (MA17 in docs/design/media.md)"
    )
}
"""The flows whose steps this binding does not perform yet, and what each one waits for."""


@dataclass
class FollowWorkWorld:  # pylint: disable=too-many-instance-attributes  # The steps share it.
    """The computers of one scenario and the tasks that the steps start on them.

    Attributes:
        computers: Each computer's shell setup, by name; a power cut replaces one.
        stack: Closes every file that the scenario opens, a cut computer's included.
        folder: The folder that holds one data folder for each computer.
        tasks: Each started task, by the label the steps give it.
        shown: The list that the last When step asked for.
        log: The operations that a When step called, in order.
        people: The person of each name whose computer runs Synchronisation and membership for
            real, since that module gives her an identifier.
        restart: Synchronisation and membership on the computer that loses power (UC-50 V3).
        signed_in: The person that the start found on that computer.
        waiting_in_outbox: The records that waited in her outbox when the power went off.
        states_at_lock_check: The state of every listed task at each check of the disk lock after
            the cut, so a step reads the states that each check saw.
        waiting_for: Why the scenario waits for another module, noted by the step that cannot
            check its claim and read by the scenario's last step.
    """

    computers: dict[str, ShellSetup]
    stack: ExitStack
    folder: Path
    tasks: dict[str, _Task] = field(default_factory=dict)
    shown: list[BackgroundTask] = field(default_factory=list)
    log: list[str] = field(default_factory=list)
    warning: CancelWarning | None = None
    during_stop: BackgroundTask | None = None
    told_to_stop: bool | None = None
    people: dict[str, PersonId] = field(default_factory=dict)
    restart: RestartingSynchronisation | None = None
    signed_in: SignedInPerson | None = None
    waiting_in_outbox: list[str] = field(default_factory=list)
    states_at_lock_check: list[dict[TaskId, TaskState]] = field(default_factory=list)
    waiting_for: list[str] = field(default_factory=list)

    # The protocol of a scenario world -------------------------------------------------------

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
        """Digest the file of every computer and what its fakes kept."""
        digests = [shell.snapshot() for shell in self.computers.values()]
        if self.restart is not None:
            digests.append(self.restart.snapshot())
        return b"|".join(digests)

    def _run(self, keyword: Keyword, step: Step) -> None:
        if step.flow in _WAITING:
            pytest.skip(f"pending: UC-50 flow {step.flow}: {_WAITING[step.flow]}")
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-50 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # What the steps share -------------------------------------------------------------------

    def _at(self, computer: str, hour: int, minute: int, day: int = 0) -> None:
        target = _MONDAY + dt.timedelta(days=day, hours=hour, minutes=minute)
        self.computers[computer].advance_to(target)

    def _person(self, name: str) -> PersonId:
        """Give a person's identifier: the one that her computer's module made, or her own."""
        return self.people.get(name) or person_named(name)

    def _start(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per fact of a task.
        self,
        label: str,
        computer: str,
        person: str,
        kind: TaskKind,
        units: int | None,
        *,
        hardware: HardwareUse = HardwareUse.NONE,
        facts: OutsideFacts | None = None,
    ) -> ShellTaskProgress:
        shell = self.computers[computer]
        owner = self._person(person)
        handle = shell.work.start(kind, owner, units, hardware)
        if facts is not None:
            shell.readings.facts[handle.task] = facts
        self.tasks[label] = _Task(computer, owner, handle)
        return handle

    def _shown(self, label: str) -> BackgroundTask:
        task = self.tasks[label]
        service = self.computers[task.computer].service
        return service.get_background_task(task.person, task.handle.task)

    def _listing(self, computer: str, person: str) -> list[BackgroundTask]:
        return self.computers[computer].service.list_background_tasks(self._person(person))

    def _labelled(self, computer: str, person: str) -> dict[str, BackgroundTask]:
        listing = self._listing(computer, person)
        by_id = {task.task: task for task in listing}
        return {
            label: by_id[task.handle.task]
            for label, task in self.tasks.items()
            if task.handle.task in by_id
        }

    def _now(self, label: str) -> dt.datetime:
        return self.computers[self.tasks[label].computer].clock.now()

    def _cancel(self, label: str) -> bool:
        """Cancel a task as its person does, and tell what the module hears at its next report."""
        task = self.tasks[label]
        shell = self.computers[task.computer]
        shell.service.cancel_task(task.person, task.handle.task)
        self.log.append("cancel_task")
        return shell.service.get_background_task(task.person, task.handle.task).state is not (
            TaskState.CANCELLED
        )

    def _stop_at_safe_point(self, label: str, units: int) -> bool:
        """Play the module: it reports its units, hears «stop» and stops."""
        handle = self.tasks[label].handle
        goes_on = handle.advance(units)
        handle.stopped()
        return goes_on

    def _retry(self, label: str) -> None:
        task = self.tasks[label]
        shell = self.computers[task.computer]
        shell.service.retry_task(task.person, task.handle.task)
        # A module learns of a retry when it reads the list, and it resumes the task then.
        task.handle = shell.work.resume(task.handle.task)

    def _restart(self) -> RestartingSynchronisation:
        assert self.restart is not None, "the scenario's first step founds the organisation"
        return self.restart

    def _signed_in(self) -> SignedInPerson:
        assert self.signed_in is not None, "the start found nobody, or has not run"
        return self.signed_in

    def _reopen_shell(self, computer: str) -> ShellSetup:
        """Open the shell's file again over the same clock, as a restart does, and keep it.

        The old setup stays open, since a process that lost its power closes nothing. The new one
        gets a locked disk, as the founded computer has, and a hook that notes the state of every
        listed task at each check of the lock (UC-50 V3.1, D-959).
        """
        old = self.computers[computer]
        lock = FakeDiskLock(
            found=DiskLockState.LOCKED,
            on_check=lambda: self.states_at_lock_check.append(self._task_states(computer)),
        )
        shell = self.stack.enter_context(
            shell_in(self.folder / computer, clock=old.clock, disk_lock=lock)
        )
        shell.readings.allowed |= old.readings.allowed
        self.computers[computer] = shell
        return shell

    def _task_states(self, computer: str) -> dict[TaskId, TaskState]:
        """Read the state of every listed task from the computer's file as it stands now."""
        shell = self.computers[computer]
        return {task.task: task.state for task in store.all_tasks(shell.own.connection)}

    # UC-50 main -----------------------------------------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"Valeria Montes, a coordinator, imported card EST03_R3 with six photos .*10:52",
    )
    def valeria_imported_a_card(self, found: re.Match[str]) -> None:
        """Arrange the morning of the first computer in the order that the clock runs."""
        del found  # The step's times are the ones this arrangement keeps.
        facts = OutsideFacts(_ORGANISATION, None, None)
        self._at("valeria", 10, 0)
        imported = self._start(
            "import", "valeria", "Valeria Montes", TaskKind.IMPORT, 6, facts=facts
        )
        self._at("valeria", 10, 30)
        sync = self._start(
            "sync", "valeria", "Valeria Montes", TaskKind.SYNCHRONISATION, None, facts=facts
        )
        self._at("valeria", 10, 40)
        sync.finish("1 record file")
        self._at("valeria", 10, 52)
        imported.advance(6)
        imported.finish("6 photos")
        self._at("valeria", 10, 53)
        run = self._start("run", "valeria", "Valeria Montes", TaskKind.INFERENCE, 6, facts=facts)
        self.computers["valeria"].elapse(4)
        run.advance(4)
        self._at("valeria", 10, 54)
        # 55 MB at 0.5 Mbit/s: the upload counts bytes, 625,000 of them in its first 10 seconds.
        photos = 55_000_000
        upload = self._start(
            "upload",
            "valeria",
            "Valeria Montes",
            TaskKind.UPLOAD,
            photos,
            facts=OutsideFacts(_ORGANISATION, photos / 750_000_000_000, photos),
        )
        self.computers["valeria"].elapse(10)
        upload.advance(625_000)
        self._at("valeria", 10, 55)

    @_step(Keyword.GIVEN, r"the last synchronisation finished at 10:40")
    def the_synchronisation_finished(self, found: re.Match[str]) -> None:
        """Check that the arranged synchronisation finished at 10:40."""
        del found
        sync = self._shown("sync")
        assert sync.state is TaskState.FINISHED
        assert sync.listed_until == _MONDAY + dt.timedelta(hours=10, minutes=40) + _SEVEN_DAYS

    @_step(Keyword.WHEN, r"Valeria Montes asks what PACHA is doing")
    def valeria_asks(self, found: re.Match[str]) -> None:
        """Ask for the list on the first computer."""
        del found
        self.shown = self._listing("valeria", "Valeria Montes")

    @_step(
        Keyword.THEN, r"PACHA shows the import of EST03_R3, finished at 10:52 with its six photos"
    )
    def the_import_shows(self, found: re.Match[str]) -> None:
        """Read the finished import with its six photos and the instant it finished."""
        del found
        imported = self._labelled("valeria", "Valeria Montes")["import"]
        assert imported.state is TaskState.FINISHED
        assert (imported.units_done, imported.result) == (6, "6 photos")
        assert imported.listed_until is not None
        assert imported.listed_until - _SEVEN_DAYS == _MONDAY + dt.timedelta(hours=10, minutes=52)

    @_step(Keyword.THEN, r"PACHA shows the model's run over the card, started after the import, .*")
    def the_run_shows(self, found: re.Match[str]) -> None:
        """Read the run: 4 of 6 photos done, 2 seconds left, listed after the import."""
        del found
        order = [task.task for task in self._listing("valeria", "Valeria Montes")]
        run = self._labelled("valeria", "Valeria Montes")["run"]
        assert (run.units_done, run.units_total) == (4, 6)
        assert run.time_left == dt.timedelta(seconds=2)
        assert order.index(self.tasks["import"].handle.task) < order.index(run.task)

    @_step(
        Keyword.THEN, r"PACHA shows the upload of the six photos to Drive: 55 MB at 0\.5 Mbit/s.*"
    )
    def the_upload_shows(self, found: re.Match[str]) -> None:
        """Read the upload's speed, its time left and its days at the daily limit."""
        del found
        upload = self._labelled("valeria", "Valeria Montes")["upload"]
        assert upload.units_total == 55_000_000
        assert upload.speed is not None
        assert upload.speed * 8 / 1_000_000 == 0.5
        assert upload.time_left is not None
        assert dt.timedelta(minutes=14) < upload.time_left <= dt.timedelta(minutes=15)
        assert upload.days_left_at_limit is not None
        assert upload.days_left_at_limit < 1

    @_step(Keyword.THEN, r"the upload shows the 55 MB that the photos take on the computer .*")
    def the_upload_room_shows(self, found: re.Match[str]) -> None:
        """Read the room that the photos take on this computer."""
        del found
        upload = self._labelled("valeria", "Valeria Montes")["upload"]
        assert upload.room_on_this_computer == 55_000_000

    @_step(Keyword.THEN, r"PACHA shows the last synchronisation, finished at 10:40")
    def the_synchronisation_shows(self, found: re.Match[str]) -> None:
        """Read the synchronisation that finished at 10:40."""
        del found
        sync = self._labelled("valeria", "Valeria Montes")["sync"]
        assert sync.state is TaskState.FINISHED
        assert sync.listed_until == _MONDAY + dt.timedelta(hours=10, minutes=40) + _SEVEN_DAYS

    @_step(Keyword.THEN, r"asking changes no task and no record")
    def asking_changes_nothing(self, found: re.Match[str]) -> None:
        """Ask again; the harness compares the state around every Then step."""
        del found
        assert self._listing("valeria", "Valeria Montes")

    @_step(Keyword.GIVEN, r"Martín, an annotator, has tasks on the laptop of Martín")
    def martin_has_tasks(self, found: re.Match[str]) -> None:
        """Start an import and a detector run for Martín on his laptop."""
        del found
        self._start("martin import", "martin", "Martín", TaskKind.IMPORT, 10)
        self._start("martin run", "martin", "Martín", TaskKind.INFERENCE, 20)

    @_step(Keyword.WHEN, r"Martín asks what PACHA is doing")
    def martin_asks(self, found: re.Match[str]) -> None:
        """Ask for the list on his laptop."""
        del found
        self.shown = self._listing("martin", "Martín")

    @_step(Keyword.THEN, r"PACHA shows Martín only the tasks of Martín")
    def martin_sees_his_tasks(self, found: re.Match[str]) -> None:
        """Read that the list holds his two tasks and no other."""
        del found
        listed = {task.task for task in self._listing("martin", "Martín")}
        assert listed == {
            self.tasks["martin import"].handle.task,
            self.tasks["martin run"].handle.task,
        }

    @_step(
        Keyword.GIVEN,
        r"on the organisation's shared office computer, a detector run of Lorena Castillo, .*",
    )
    def lorena_waits_behind_valeria(self, found: re.Match[str]) -> None:
        """Start Valeria's inference run, which holds the hardware, and Lorena's detector run."""
        del found
        self._start(
            "office inference",
            "office",
            "Valeria Montes",
            TaskKind.INFERENCE,
            50,
            hardware=HardwareUse.LONG_RUN,
            facts=OutsideFacts(_ORGANISATION, None, None),
        )
        self._start(
            "detector run",
            "office",
            "Lorena Castillo",
            TaskKind.INFERENCE,
            900,
            hardware=HardwareUse.LONG_RUN,
            facts=OutsideFacts(_ORGANISATION, None, None),
        )

    @_step(Keyword.WHEN, r"Lorena Castillo asks what PACHA is doing on that computer")
    def lorena_asks_on_the_office_computer(self, found: re.Match[str]) -> None:
        """Ask for the list on the shared computer."""
        del found
        self.shown = self._listing("office", "Lorena Castillo")

    @_step(
        Keyword.THEN,
        r"PACHA shows Lorena Castillo only the tasks started under the login of Lorena Castillo",
    )
    def lorena_sees_her_login(self, found: re.Match[str]) -> None:
        """Read that Valeria's run is not in Lorena's list."""
        del found
        listed = {task.task for task in self._listing("office", "Lorena Castillo")}
        assert listed == {self.tasks["detector run"].handle.task}

    @_step(
        Keyword.THEN,
        r"the detector run shows only that it waits for a task of another person .*",
    )
    def the_detector_run_shows_only_that_it_waits(self, found: re.Match[str]) -> None:
        """Read that the waiting run hides its organisation, its progress and its result."""
        del found
        (detector,) = self._listing("office", "Lorena Castillo")
        assert (detector.state, detector.waits_for_other_person) == (TaskState.QUEUED, True)
        assert detector.organisation is None
        assert (detector.units_done, detector.units_total, detector.time_left) == (None, None, None)
        assert (detector.result, detector.failure, detector.kept) == (None, None, None)

    @_step(
        Keyword.GIVEN,
        r"Iván Robles is an ML practitioner of the organisation and of a university group",
    )
    def ivan_works_for_two_organisations(self, found: re.Match[str]) -> None:
        """Arrange the workstation of Iván Robles in the order that the clock runs.

        Run 18 of the group starts and is cancelled, with the dataset generation of the
        organisation, two days before run 19 and evaluation 14 are listed.
        """
        del found
        ivan = "ivan"
        self._at(ivan, 10, 0)
        group = OutsideFacts(_GROUP, None, None)
        organisation = OutsideFacts(_ORGANISATION, None, None)
        run_18 = self._start(
            "run 18",
            ivan,
            "Iván Robles",
            TaskKind.TRAINING,
            20,
            hardware=HardwareUse.LONG_RUN,
            facts=group,
        )
        generation = self._start(
            "dataset generation",
            ivan,
            "Iván Robles",
            TaskKind.DATASET_GENERATION,
            5,
            facts=organisation,
        )
        self.computers[ivan].elapse(3600)
        run_18.advance(6)
        self._at(ivan, 12, 0)
        # The epoch 7 is under way when Iván cancels; Models and datasets ends the run Failed.
        for label in ("run 18", "dataset generation"):
            self._cancel(label)
        assert run_18.advance(6) is False
        run_18.fail(CANCELLED_RUN_REASON)
        assert generation.advance(0) is False
        generation.stopped()
        cancelled_at = self.computers[ivan].clock.now()
        self.computers[ivan].advance_to(cancelled_at + dt.timedelta(days=2, hours=-1))
        run_19 = self._start(
            "run 19",
            ivan,
            "Iván Robles",
            TaskKind.TRAINING,
            30,
            hardware=HardwareUse.LONG_RUN,
            facts=group,
        )
        run_19.advance(0)
        # The list orders tasks by their start, so evaluation 14 starts a minute later.
        self.computers[ivan].elapse(60)
        self._start(
            "evaluation 14",
            ivan,
            "Iván Robles",
            TaskKind.EVALUATION,
            10,
            hardware=HardwareUse.LONG_RUN,
            facts=organisation,
        )
        self.computers[ivan].advance_to(cancelled_at + dt.timedelta(days=2))

    @_step(Keyword.GIVEN, r"run 19 of the group runs on the workstation of Iván Robles, .*")
    def run_19_runs_and_evaluation_14_waits(self, found: re.Match[str]) -> None:
        """Check that run 19 runs and evaluation 14 waits behind it."""
        del found
        assert self._shown("run 19").state is TaskState.RUNNING
        assert self._shown("evaluation 14").state is TaskState.QUEUED

    @_step(Keyword.GIVEN, r"Iván Robles cancelled run 18 of the group two days ago .*")
    def run_18_was_cancelled(self, found: re.Match[str]) -> None:
        """Check that Models and datasets ended run 18 Failed, with the epochs it finished."""
        del found
        run_18 = self._shown("run 18")
        assert (run_18.state, run_18.failure, run_18.units_done) == (
            TaskState.FAILED,
            "cancelada",
            6,
        )

    @_step(
        Keyword.GIVEN,
        r"Iván Robles cancelled a dataset generation of the organisation the same day",
    )
    def the_generation_was_cancelled(self, found: re.Match[str]) -> None:
        """Check that the dataset generation stopped Cancelled."""
        del found
        assert self._shown("dataset generation").state is TaskState.CANCELLED

    @_step(Keyword.WHEN, r"Iván Robles asks what PACHA is doing")
    def ivan_asks(self, found: re.Match[str]) -> None:
        """Ask for the list on his workstation."""
        del found
        self.shown = self._listing("ivan", "Iván Robles")

    @_step(Keyword.THEN, r"PACHA shows run 19 and evaluation 14 «En cola» behind it, .*")
    def run_19_and_evaluation_14_show(self, found: re.Match[str]) -> None:
        """Read run 19 running and evaluation 14 queued behind it, each with its organisation."""
        del found
        listing = self._listing("ivan", "Iván Robles")
        shown = self._labelled("ivan", "Iván Robles")
        order = [task.task for task in listing]
        assert shown["run 19"].state is TaskState.RUNNING
        assert shown["run 19"].organisation == _GROUP
        assert shown["evaluation 14"].state is TaskState.QUEUED
        assert shown["evaluation 14"].organisation == _ORGANISATION
        assert not shown["evaluation 14"].waits_for_other_person
        assert order.index(shown["run 19"].task) < order.index(shown["evaluation 14"].task)

    @_step(
        Keyword.THEN,
        r"run 18 shows Failed with the reason «cancelada» and its checkpoint of epoch 6, .*",
    )
    def run_18_shows(self, found: re.Match[str]) -> None:
        """Read run 18 with its checkpoint, listed five more days."""
        del found
        run_18 = self._labelled("ivan", "Iván Robles")["run 18"]
        assert (run_18.state, run_18.failure, run_18.kept) == (TaskState.FAILED, "cancelada", "6")
        assert run_18.listed_until == self._now("run 18") + dt.timedelta(days=5)
        assert run_18.offered == frozenset()

    @_step(
        Keyword.THEN,
        r"the dataset generation shows cancelled, discarded whole, listed five more days",
    )
    def the_generation_shows(self, found: re.Match[str]) -> None:
        """Read the generation cancelled with nothing kept, listed five more days."""
        del found
        generation = self._labelled("ivan", "Iván Robles")["dataset generation"]
        assert (generation.state, generation.kept) == (TaskState.CANCELLED, "0")
        assert generation.listed_until == self._now("dataset generation") + dt.timedelta(days=5)

    @_step(Keyword.GIVEN, r"in a second case run 19 stops interrupted")
    def run_19_stops_interrupted(self, found: re.Match[str]) -> None:
        """Interrupt the run the way a stop of PACHA does, at its next start."""
        del found
        self.computers["ivan"].service.recover_background_work(person_named("Iván Robles"))
        assert self._shown("run 19").state is TaskState.INTERRUPTED

    @_step(Keyword.WHEN, r"the hardware becomes free")
    def the_hardware_becomes_free(self, found: re.Match[str]) -> None:
        """Play Models and datasets: it reads the queue's order and starts the next job."""
        del found
        shell = self.computers["ivan"]
        queue = HardwareQueue(store.all_tasks(shell.own.connection))
        assert not queue.is_held()
        (first, *_) = queue.order()
        assert first.task == self.tasks["evaluation 14"].handle.task
        self.tasks["evaluation 14"].handle = shell.work.resume(first.task)

    @_step(Keyword.THEN, r"evaluation 14 starts by itself")
    def evaluation_14_runs(self, found: re.Match[str]) -> None:
        """Read evaluation 14 running."""
        del found
        assert self._labelled("ivan", "Iván Robles")["evaluation 14"].state is TaskState.RUNNING

    @_step(Keyword.WHEN, r"Iván Robles retries run 19")
    def ivan_retries_run_19(self, found: re.Match[str]) -> None:
        """Retry run 19 of the workstation, which a module resumes at its next read."""
        del found
        task = self.tasks["run 19"]
        self.computers["ivan"].service.retry_task(task.person, task.handle.task)

    @_step(Keyword.THEN, r"run 19 queues behind evaluation 14")
    def run_19_queues(self, found: re.Match[str]) -> None:
        """Read run 19 queued, behind a task of her own."""
        del found
        run_19 = self._shown("run 19")
        assert (run_19.state, run_19.waits_for_other_person) == (TaskState.QUEUED, False)

    @_step(Keyword.GIVEN, r"a week later Valeria Montes starts the upload of a season's 4 TB")
    def valeria_starts_the_season_upload(self, found: re.Match[str]) -> None:
        """Start the upload of 4 TB, which Drive's 750 GB a day takes 5.3 days to take."""
        del found
        shell = self.computers["valeria"]
        shell.advance_to(shell.clock.now() + dt.timedelta(days=7))
        season = 4_000_000_000_000
        self._start(
            "season upload",
            "valeria",
            "Valeria Montes",
            TaskKind.UPLOAD,
            season,
            facts=OutsideFacts(_ORGANISATION, season / 750_000_000_000, season),
        )

    @_step(Keyword.THEN, r"the upload shows 5\.3 days at best")
    def the_season_upload_shows_5_3_days(self, found: re.Match[str]) -> None:
        """Read the days left at the daily limit."""
        del found
        season = self._labelled("valeria", "Valeria Montes")["season upload"]
        assert season.days_left_at_limit is not None
        assert round(season.days_left_at_limit, 1) == 5.3

    @_step(
        Keyword.WHEN, r"the upload reaches Drive's 750 GB on its first day and Drive refuses more"
    )
    def the_upload_waits_for_the_limit(self, found: re.Match[str]) -> None:
        """Report the first day's bytes, and set the waiting state that no kernel call reports."""
        del found
        self.tasks["season upload"].handle.advance(750_000_000_000)
        self._set_state("season upload", TaskState.WAITING_FOR_DAILY_LIMIT)

    @_step(Keyword.THEN, r"the list shows the upload waiting for the daily limit")
    def the_upload_shows_waiting(self, found: re.Match[str]) -> None:
        """Read the upload waiting, with the bytes it sent."""
        del found
        season = self._labelled("valeria", "Valeria Montes")["season upload"]
        assert season.state is TaskState.WAITING_FOR_DAILY_LIMIT
        assert season.units_done == 750_000_000_000
        assert season.offered == {TaskAction.CANCEL}

    @_step(Keyword.WHEN, r"the daily limit refreshes")
    def the_limit_refreshes(self, found: re.Match[str]) -> None:
        """Set the state back to running, as the module that reports the limit would."""
        del found
        self._set_state("season upload", TaskState.RUNNING)

    @_step(Keyword.THEN, r"the upload continues by itself, with no act of Valeria Montes")
    def the_upload_continues(self, found: re.Match[str]) -> None:
        """Read the upload running again, and no command of hers kept a change to it."""
        del found
        season = self._labelled("valeria", "Valeria Montes")["season upload"]
        assert season.state is TaskState.RUNNING
        shell = self.computers["valeria"]
        changes = shell.own.connection.execute("SELECT count(*) FROM task_change").fetchone()
        assert changes[0] == 0

    def _set_state(self, label: str, state: TaskState) -> None:
        task = self.tasks[label]
        shell = self.computers[task.computer]
        with shell.own.transaction() as connection:
            connection.execute(
                "UPDATE background_task SET state = ?, changed_at = ? WHERE id = ?",
                (state.value, shell.clock.now().isoformat(), str(task.handle.task)),
            )

    # UC-50 V1 -------------------------------------------------------------------------------

    @_step(Keyword.GIVEN, r"Valeria Montes, a coordinator, uploads the six photos of card EST03_R3")
    def valeria_uploads_six_photos(self, found: re.Match[str]) -> None:
        """Start the upload of six photos, two of them complete."""
        del found
        upload = self._start("upload", "valeria", "Valeria Montes", TaskKind.UPLOAD, 6)
        self.computers["valeria"].elapse(60)
        upload.advance(2)

    @_step(Keyword.WHEN, r"Valeria Montes cancels the upload")
    def valeria_cancels_the_upload(self, found: re.Match[str]) -> None:
        """Cancel the upload; the module stops at its next report."""
        del found
        self._cancel("upload")
        assert self._stop_at_safe_point("upload", 2) is False

    @_step(Keyword.THEN, r"PACHA shows the upload cancelled")
    def the_upload_shows_cancelled(self, found: re.Match[str]) -> None:
        """Read the upload Cancelled."""
        del found
        assert self._shown("upload").state is TaskState.CANCELLED

    @_step(
        Keyword.THEN,
        r"the photos stay on the computer and go up only when Valeria Montes starts .*",
    )
    def the_photos_wait_for_a_restart(self, found: re.Match[str]) -> None:
        """Read that the upload stays listed, with its reminder, and offers to start again."""
        del found
        upload = self._shown("upload")
        assert upload.offered == {TaskAction.START_AGAIN}
        assert (upload.listed_until, upload.daily_reminder) == (None, True)

    @_step(
        Keyword.THEN,
        r"the restart skips any photo already complete, while the records keep synchronising",
    )
    def the_restart_skips_the_complete_photos(self, found: re.Match[str]) -> None:
        """Read the two complete photos that the restart skips."""
        del found
        upload = self._shown("upload")
        assert (upload.units_done, upload.kept) == (2, "2")

    @_step(Keyword.GIVEN, r"Valeria Montes runs an archive import of 40 cards")
    def valeria_runs_an_archive_import(self, found: re.Match[str]) -> None:
        """Start an archive import and report 30 whole cards."""
        del found
        archive = self._start("archive", "valeria", "Valeria Montes", TaskKind.ARCHIVE_IMPORT, 40)
        self.computers["valeria"].elapse(600)
        archive.advance(30)

    @_step(Keyword.WHEN, r"Valeria Montes cancels the archive import at card 31")
    def valeria_cancels_the_archive_import(self, found: re.Match[str]) -> None:
        """Cancel the import while card 31 copies."""
        del found
        self._cancel("archive")
        assert self._stop_at_safe_point("archive", 30) is False

    @_step(Keyword.THEN, r"the 30 cards finished stay imported and card 31 is discarded")
    def thirty_cards_stay(self, found: re.Match[str]) -> None:
        """Read the 30 whole cards that the cancelled import keeps."""
        del found
        archive = self._shown("archive")
        assert (archive.state, archive.units_done, archive.kept) == (TaskState.CANCELLED, 30, "30")

    @_step(
        Keyword.GIVEN,
        r"Valeria Montes started the emptying of «Papelera» for a technician's personal card",
    )
    def valeria_started_the_emptying(self, found: re.Match[str]) -> None:
        """Start the emptying of the recycle bin."""
        del found
        self._start("emptying", "valeria", "Valeria Montes", TaskKind.RECYCLE_BIN_EMPTYING, 1)

    @_step(Keyword.WHEN, r"Valeria Montes views the emptying in the list of background work")
    def valeria_views_the_emptying(self, found: re.Match[str]) -> None:
        """Ask for the list."""
        del found
        self.shown = self._listing("valeria", "Valeria Montes")

    @_step(Keyword.THEN, r"PACHA offers no way to cancel the emptying")
    def the_emptying_offers_no_cancel(self, found: re.Match[str]) -> None:
        """Read the emptying without the action Cancel."""
        del found
        emptying = self._labelled("valeria", "Valeria Montes")["emptying"]
        assert TaskAction.CANCEL not in emptying.offered

    @_step(
        Keyword.GIVEN,
        r"a backup run of Valeria Montes has already dropped 3 of the 5 files .*",
    )
    def a_backup_dropped_three_files(self, found: re.Match[str]) -> None:
        """Start a backup of 5 files and report 3."""
        del found
        backup = self._start("backup", "valeria", "Valeria Montes", TaskKind.BACKUP, 5)
        self.computers["valeria"].elapse(60)
        backup.advance(3)

    @_step(Keyword.WHEN, r"Valeria Montes cancels the backup run")
    def valeria_cancels_the_backup(self, found: re.Match[str]) -> None:
        """Cancel the backup."""
        del found
        self._cancel("backup")
        assert self._stop_at_safe_point("backup", 3) is False

    @_step(Keyword.THEN, r"the 3 files stay out of that backup")
    def three_files_stay_out(self, found: re.Match[str]) -> None:
        """Read the 3 files that the cancelled backup keeps dropped."""
        del found
        backup = self._shown("backup")
        assert (backup.state, backup.kept) == (TaskState.CANCELLED, "3")

    # UC-50 V3 -------------------------------------------------------------------------------

    @_step(Keyword.GIVEN, r"Valeria Montes, a coordinator, imports a card, with 211 of .*")
    def a_card_import_runs_beside_four_tasks(self, found: re.Match[str]) -> None:
        """Found her organisation on her computer, and start the import with 211 of 400 files.

        Synchronisation and membership runs for real on this computer, so its two operations of
        a start, ``get_signed_in_person`` and ``get_disk_lock_advice``, answer from a founded
        organisation (UC-50 V3.1). The shell's own ``recover_background_work`` runs on the shell's
        service, and Media runs the import, so the world plays its report, as it does in every
        other flow.
        """
        del found
        valeria = self.computers["valeria"]
        self.restart = RestartingSynchronisation.founded(
            self.stack, self.folder / "valeria", valeria.clock
        )
        self.people["Valeria Montes"] = self.restart.founder
        valeria.readings.allowed.add(self.restart.founder)
        self._at("valeria", 10, 0)
        imported = self._start("import", "valeria", "Valeria Montes", TaskKind.IMPORT, 400)
        valeria.elapse(1200)
        imported.advance(211)

    @_step(
        Keyword.GIVEN,
        r"at the same moment Valeria Montes uploads photos, fetches the Epicollect register, .*",
    )
    def four_tasks_run_beside_the_import(self, found: re.Match[str]) -> None:
        """Start the upload, the fetch, the backup and the synchronisation, which the timer begins.

        The synchronisation is the exchange that the core's timer starts at 10:30. The stand-in
        service sends nothing, so this binding reads the outbox alone, which still holds every
        record that the exchange would send, since a record leaves it only once its file is in
        the store. The scenario of UC-10 E2 plays the half upload and the whole resend.
        """
        del found
        self._at("valeria", 10, 25)
        self._start("upload", "valeria", "Valeria Montes", TaskKind.UPLOAD, 400).advance(90)
        self._start("fetch", "valeria", "Valeria Montes", TaskKind.EPICOLLECT_FETCH, 5).advance(2)
        self._start("backup", "valeria", "Valeria Montes", TaskKind.BACKUP, 400).advance(150)
        self._at("valeria", 10, 30)
        self._start("sync", "valeria", "Valeria Montes", TaskKind.SYNCHRONISATION, None)
        started = self._restart().tick()
        self.waiting_in_outbox = self._restart().waiting()
        assert started, "the timer starts the exchange at its first tick"
        assert self.waiting_in_outbox, "the founding's records wait in the outbox"

    @_step(Keyword.WHEN, r"the power goes off and PACHA opens again")
    def the_power_goes_off_and_pacha_opens(self, found: re.Match[str]) -> None:
        """Cut the power, open the computer again and make the calls of a start, in their order.

        The cut drops every service without closing it and opens new ones over the same files
        (QA-4). The calls then follow the order that task W-OPEN gives the window's start: whom
        PACHA acts for, the disk's lock, the shell's recovery. No window takes part here, so the
        window's own tests must check the window's order. The core's timer makes its first beat
        one interval later, and its exchange runs for the person whose key this computer holds
        (UC-50 V3.1).
        """
        del found
        restart = self._restart()
        self._at("valeria", 10, 32)
        shell = self._reopen_shell("valeria")
        restart.power_cut()
        signed_in = restart.service.get_signed_in_person()
        assert signed_in is not None, "the founder is signed in on her own computer"
        self.signed_in = signed_in
        restart.advice(signed_in)
        shell.service.recover_background_work(signed_in.person)
        shell.elapse(60)
        started = restart.tick()
        assert started, "a timer that started no exchange yet starts one at its first beat"

    @_step(
        Keyword.THEN, r"PACHA checks that the disk is locked before Valeria Montes asks anything"
    )
    def the_disk_lock_is_checked_first(self, found: re.Match[str]) -> None:
        """Read that the lock was checked once, before the start marked any task."""
        del found
        signed_in = self._signed_in()
        # The disk is locked, so the advice is none and the window shows no warning (D-959).
        assert self._restart().advice(signed_in) is None
        assert self.computers["valeria"].disk_lock.checks == 1
        (at_the_check,) = self.states_at_lock_check
        # Every task still ran as at the cut, so no task was marked before the check.
        assert set(at_the_check.values()) == {TaskState.RUNNING}
        assert len(at_the_check) == len(self.tasks)

    @_step(Keyword.THEN, r"PACHA rebuilds the half-uploaded record file from the outbox")
    def the_outbox_still_holds_the_file(self, found: re.Match[str]) -> None:
        """Read that the reopened outbox holds the same records in the same order.

        The exchange packs its file again from these records and sends it whole. The scenario of
        UC-10 E2 checks that resend, which UC-50 V3 shares with it.
        """
        del found
        assert self._restart().waiting() == self.waiting_in_outbox

    @_step(Keyword.THEN, r"PACHA runs the missed synchronisation at once")
    def the_missed_synchronisation_runs_at_once(self, found: re.Match[str]) -> None:
        """Read that the core's new timer ran the exchange, without the five minutes of the old.

        A timer that had survived the cut would wait until 10:35, five minutes after the exchange
        of 10:30 (D-583). The new timer has started none, so its first beat runs one at 10:33.
        """
        del found
        runs = self._restart().exchanges.runs
        assert len(runs) == 2, "one exchange before the cut and one after it"
        before, after = runs
        assert after.member == self._person("Valeria Montes")
        assert after.scope is SynchronisationScope.RECORDS_AND_MEDIA
        assert after.at - before.at < ExchangePolicy().receive_every

    @_step(
        Keyword.THEN,
        r"only then do the photo upload and the Epicollect fetch continue by themselves",
    )
    def the_network_tasks_continue(self, found: re.Match[str]) -> None:
        """Read that both tasks run on without her retry, and note that «only then» waits.

        The shell marks both Running, as the contract of ``recover_background_work`` says, with
        the units that each had done. The shell does that at its call, one beat before the
        timer's exchange runs, and it reads her access as it stood then. Synchronisation and
        membership has no reaction that runs the missed synchronisation first (contract of
        ``recover_background_work``, subscriber BC2, relation L6), so «only then» has no code
        to check yet.
        """
        del found
        upload, fetch = self._shown("upload"), self._shown("fetch")
        assert (upload.state, upload.units_done) == (TaskState.RUNNING, 90)
        assert (fetch.state, fetch.units_done) == (TaskState.RUNNING, 2)
        assert TaskAction.RETRY not in upload.offered | fetch.offered
        self.waiting_for.append(
            "UC-50 V3 waits for the reaction of Synchronisation and membership that runs the"
            " missed synchronisation before the shell continues the network tasks: the contract"
            " of recover_background_work names it (subscriber BC2, relation L6), but"
            " recover_background_work marks the tasks Running and reads her access at its own"
            " call, and the core's first exchange comes one beat later"
        )

    @_step(Keyword.THEN, r"the import shows interrupted because the computer went off")
    def the_import_shows_interrupted(self, found: re.Match[str]) -> None:
        """Read the import Interrupted, with a retry offered and no reason to start again."""
        del found
        imported = self._labelled("valeria", "Valeria Montes")["import"]
        assert imported.state is TaskState.INTERRUPTED
        assert TaskAction.RETRY in imported.offered
        assert imported.restart_reason is None

    @_step(
        Keyword.THEN,
        r"the 211 finished files stay imported, and nothing of file 212 is applied",
    )
    def the_finished_files_stay(self, found: re.Match[str]) -> None:
        """Read the 211 whole files that the shell lists; Media holds the files themselves."""
        del found
        imported = self._labelled("valeria", "Valeria Montes")["import"]
        assert (imported.units_done, imported.units_total) == (211, 400)

    @_step(Keyword.THEN, r"the backup shows interrupted and waits for a retry")
    def the_backup_shows_interrupted(self, found: re.Match[str]) -> None:
        """Read the backup Interrupted, with a retry offered."""
        del found
        backup = self._labelled("valeria", "Valeria Montes")["backup"]
        assert backup.state is TaskState.INTERRUPTED
        assert TaskAction.RETRY in backup.offered

    @_step(Keyword.WHEN, r"Valeria Montes retries the import")
    def valeria_retries_the_import(self, found: re.Match[str]) -> None:
        """Retry the import, which Media resumes when it reads the list."""
        del found
        self._retry("import")

    @_step(Keyword.THEN, r"the import continues with file 212")
    def the_import_continues_with_file_212(self, found: re.Match[str]) -> None:
        """Read the import running with its 211 files kept; the scenario's last step."""
        del found
        imported = self._shown("import")
        assert (imported.state, imported.units_done, imported.restart_reason) == (
            TaskState.RUNNING,
            211,
            None,
        )
        # Every claim above was read first, so a wait for another module hides none of them.
        if self.waiting_for:
            pytest.skip(f"pending: {'; '.join(self.waiting_for)}")

    @_step(Keyword.THEN, r"the backup stays on the list of backups not yet cleaned")
    def the_backup_stays_listed(self, found: re.Match[str]) -> None:
        """Skip the scenario: Media's list of backups not yet cleaned is still a skeleton."""
        del found
        pytest.skip(
            "pending: UC-50 V1 waits for Media's list of backups not yet cleaned, read from its"
            " view of backup places through backups_not_cleaned and list_backups_not_cleaned,"
            " still skeletons (D-958); the shell's list of background work is another list"
        )

    @_step(
        Keyword.GIVEN,
        r"Iván Robles, an ML practitioner, trains run 19, at epoch 10, .*",
    )
    def ivan_trains_run_19(self, found: re.Match[str]) -> None:
        """Start run 19 and report 9 whole epochs."""
        del found
        run = self._start(
            "run 19", "ivan", "Iván Robles", TaskKind.TRAINING, 30, hardware=HardwareUse.LONG_RUN
        )
        self.computers["ivan"].elapse(9 * 3600)
        run.advance(9)

    @_step(Keyword.WHEN, r"Iván Robles cancels run 19")
    def ivan_cancels_run_19(self, found: re.Match[str]) -> None:
        """Cancel the run; Models and datasets ends it Failed with the reason «cancelada»."""
        del found
        self._cancel("run 19")
        handle = self.tasks["run 19"].handle
        assert handle.advance(9) is False
        handle.fail(CANCELLED_RUN_REASON)

    @_step(
        Keyword.THEN,
        r"run 19 ends Failed with the reason «cancelada» and keeps its checkpoint of epoch 9 .*",
    )
    def run_19_ends_failed(self, found: re.Match[str]) -> None:
        """Read the run with its checkpoint, listed for seven days."""
        del found
        run = self._shown("run 19")
        assert (run.state, run.failure, run.kept) == (TaskState.FAILED, "cancelada", "9")
        assert run.listed_until == self._now("run 19") + _SEVEN_DAYS

    @_step(
        Keyword.THEN,
        r"during those seven days «Retomar desde el punto de control» .*",
    )
    def the_checkpoint_stays(self, found: re.Match[str]) -> None:
        """Read the checkpoint that stays, with no retry offered, since a new run starts from it."""
        del found
        run = self._shown("run 19")
        assert (run.kept, run.offered) == ("9", frozenset())

    @_step(Keyword.THEN, r"on the eighth day PACHA deletes the checkpoint")
    def the_checkpoint_goes_on_the_eighth_day(self, found: re.Match[str]) -> None:
        """Read that the run leaves the list exactly seven days after its end."""
        del found
        assert self._shown("run 19").listed_until == self._now("run 19") + _SEVEN_DAYS

    @_step(Keyword.GIVEN, r"6 of the 10 runs of evaluation 14 have finished")
    def six_runs_finished(self, found: re.Match[str]) -> None:
        """Start the evaluation and report six runs in six hours."""
        del found
        evaluation = self._start(
            "evaluation 14",
            "ivan",
            "Iván Robles",
            TaskKind.EVALUATION,
            10,
            hardware=HardwareUse.LONG_RUN,
        )
        self.computers["ivan"].elapse(6 * 3600)
        evaluation.advance(6)
        # Models and datasets knows the six runs took the six hours, since none is in progress.
        self.computers["ivan"].readings.finished_runs[evaluation.task] = dt.timedelta(hours=6)

    @_step(Keyword.WHEN, r"Iván Robles cancels evaluation 14")
    def ivan_cancels_evaluation_14(self, found: re.Match[str]) -> None:
        """Ask for the warning first, then cancel; the module stops at its next report."""
        del found
        task = self.tasks["evaluation 14"]
        service = self.computers["ivan"].service
        self.log.clear()
        self.warning = service.get_cancel_warning(task.person, task.handle.task)
        self.log.append("get_cancel_warning")
        self._cancel("evaluation 14")
        assert self._stop_at_safe_point("evaluation 14", 6) is False

    @_step(Keyword.THEN, r"PACHA first warns how many hours those 6 runs took")
    def the_warning_came_first(self, found: re.Match[str]) -> None:
        """Read the six hours of the warning, which came before the cancel."""
        del found
        assert self.warning == CancelWarning(hours_thrown_away=dt.timedelta(hours=6))
        assert self.log == ["get_cancel_warning", "cancel_task"]

    @_step(
        Keyword.THEN,
        r"PACHA then discards the evaluation whole, the checkpoints of its runs included",
    )
    def the_evaluation_is_cancelled(self, found: re.Match[str]) -> None:
        """Read the evaluation Cancelled; its runs are discarded by Models and datasets."""
        del found
        assert self._shown("evaluation 14").state is TaskState.CANCELLED

    # UC-50 V2 -------------------------------------------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"the detector run on batch EST26-0625-a71f stopped with 412 of its 900 files .*",
    )
    def the_detector_run_stopped(self, found: re.Match[str]) -> None:
        """Start the run, report 412 files and stop it by a power cut."""
        del found
        run = self._start("detector run", "martin", "Martín", TaskKind.INFERENCE, 900)
        self.computers["martin"].elapse(600)
        run.advance(412)
        self.computers["martin"].service.recover_background_work(person_named("Martín"))
        assert self._shown("detector run").state is TaskState.INTERRUPTED

    @_step(Keyword.WHEN, r"Martín retries the detector run")
    def martin_retries_the_run(self, found: re.Match[str]) -> None:
        """Retry the run."""
        del found
        self._retry("detector run")

    @_step(Keyword.THEN, r"the detector run continues from file 413")
    def the_run_continues_from_413(self, found: re.Match[str]) -> None:
        """Read the run running with its 412 files kept and no reason to start again."""
        del found
        run = self._shown("detector run")
        assert (run.state, run.units_done, run.restart_reason) == (TaskState.RUNNING, 412, None)

    @_step(
        Keyword.GIVEN,
        r"run 19 on the workstation of Iván Robles, an ML practitioner, stopped during epoch 10 .*",
    )
    def run_19_stopped_in_epoch_10(self, found: re.Match[str]) -> None:
        """Start the run, report 9 epochs and fail it with the crash of the driver."""
        del found
        run = self._start(
            "run 19", "ivan", "Iván Robles", TaskKind.TRAINING, 30, hardware=HardwareUse.LONG_RUN
        )
        self.computers["ivan"].elapse(9 * 3600)
        run.advance(9)
        run.fail("the graphics card's driver crashed")

    @_step(Keyword.WHEN, r"Iván Robles retries run 19 ?")
    def ivan_retries_a_stopped_run_19(self, found: re.Match[str]) -> None:
        """Retry run 19 and let the module resume it."""
        del found
        self._retry("run 19")

    @_step(Keyword.THEN, r"run 19 continues from its checkpoint of epoch 9 \(UC-29 E3\)")
    def run_19_continues_from_epoch_9(self, found: re.Match[str]) -> None:
        """Read the run running with its 9 epochs."""
        del found
        run = self._shown("run 19")
        assert (run.state, run.units_done) == (TaskState.RUNNING, 9)

    @_step(
        Keyword.GIVEN,
        r"the export of «Muestreo 2025» by Valeria Montes, a coordinator, stopped on Friday .*",
    )
    def two_exports_stopped_on_friday(self, found: re.Match[str]) -> None:
        """Stop both exports of the Friday by a power cut; the second step checks the second."""
        del found
        self._at("valeria", 17, 0, day=4)
        first = self._start("export 2025", "valeria", "Valeria Montes", TaskKind.EXPORT, 1282)
        second = self._start("export 2024", "valeria", "Valeria Montes", TaskKind.EXPORT, 1000)
        self.computers["valeria"].elapse(3600)
        first.advance(600)
        second.advance(300)
        self.computers["valeria"].service.recover_background_work(person_named("Valeria Montes"))

    @_step(
        Keyword.GIVEN, r"on Monday the rule is at version 8 and 300 more record files have arrived"
    )
    def monday_comes(self, found: re.Match[str]) -> None:
        """Move the clock of the computer to Monday."""
        del found
        self._at("valeria", 9, 0, day=7)

    @_step(Keyword.WHEN, r"Valeria Montes retries the export of «Muestreo 2025» on Monday")
    def valeria_retries_export_2025(self, found: re.Match[str]) -> None:
        """Retry the first export."""
        del found
        self._retry("export 2025")

    @_step(Keyword.THEN, r"the export continues with version 7 and the 1,282 record files, .*")
    def export_2025_continues(self, found: re.Match[str]) -> None:
        """Read the export running from its 600 files; the version is Publication's to keep."""
        del found
        export = self._shown("export 2025")
        assert (export.state, export.units_done, export.restart_reason) == (
            TaskState.RUNNING,
            600,
            None,
        )

    @_step(
        Keyword.GIVEN, r"the export of «Muestreo 2024» by Valeria Montes stopped the same Friday"
    )
    def export_2024_stopped(self, found: re.Match[str]) -> None:
        """Check that the second export stopped with the first."""
        del found
        assert self._shown("export 2024").state is TaskState.INTERRUPTED

    @_step(
        Keyword.GIVEN,
        r"Samuel, a former annotator, was anonymised on Saturday at the request of Samuel",
    )
    def samuel_was_anonymised(self, found: re.Match[str]) -> None:
        """Tell the shell, through the readings, that an anonymisation touched the export."""
        del found
        task = self.tasks["export 2024"].handle.task
        self.computers["valeria"].readings.events[task] = RestartReason.ANONYMISATION

    @_step(Keyword.WHEN, r"Valeria Montes retries the export of «Muestreo 2024» on Monday")
    def valeria_retries_export_2024(self, found: re.Match[str]) -> None:
        """Retry the second export."""
        del found
        self._retry("export 2024")

    @_step(Keyword.THEN, r"PACHA says that a contributor was anonymised since the stop")
    def the_export_says_anonymisation(self, found: re.Match[str]) -> None:
        """Read the reason to start again."""
        del found
        assert self._shown("export 2024").restart_reason is RestartReason.ANONYMISATION

    @_step(Keyword.THEN, r"the export starts again from the beginning")
    def the_export_starts_again(self, found: re.Match[str]) -> None:
        """Read the export with no unit done."""
        del found
        assert self._shown("export 2024").units_done == 0

    @_step(
        Keyword.GIVEN,
        r"a download that Martín started on Thursday stopped when the laptop of Martín went off",
    )
    def martin_download_stopped(self, found: re.Match[str]) -> None:
        """Start the download, report 30 photos and fail it, as the module does at the stop."""
        del found
        download = self._start("download", "martin", "Martín", TaskKind.DOWNLOAD, 120)
        self.computers["martin"].elapse(600)
        download.advance(30)
        download.fail("the computer went off")

    @_step(
        Keyword.GIVEN,
        r"on Friday Valeria Montes made Martín an expert, which changes the access of Martín",
    )
    def martin_access_changed(self, found: re.Match[str]) -> None:
        """Tell the shell, through the readings, that Martín's access changed."""
        del found
        task = self.tasks["download"].handle.task
        self.computers["martin"].readings.events[task] = RestartReason.ACCESS_CHANGED

    @_step(Keyword.WHEN, r"Martín retries the download")
    def martin_retries_the_download(self, found: re.Match[str]) -> None:
        """Retry the download."""
        del found
        self._retry("download")

    @_step(Keyword.THEN, r"PACHA says that the access changed since the stop")
    def the_download_says_access_changed(self, found: re.Match[str]) -> None:
        """Read the reason to start again."""
        del found
        assert self._shown("download").restart_reason is RestartReason.ACCESS_CHANGED

    @_step(Keyword.THEN, r"the download starts again from the beginning")
    def the_download_starts_again(self, found: re.Match[str]) -> None:
        """Read the download with no unit done."""
        del found
        assert self._shown("download").units_done == 0

    # UC-50 V4 -------------------------------------------------------------------------------

    @_step(
        Keyword.GIVEN,
        r"a power cut left the import of a card on the computer of Valeria Montes, .*",
    )
    def a_power_cut_interrupted_the_import(self, found: re.Match[str]) -> None:
        """Start the import, report 211 of 400 files and interrupt it by a stop of PACHA."""
        del found
        imported = self._start("import", "valeria", "Valeria Montes", TaskKind.IMPORT, 400)
        self.computers["valeria"].elapse(600)
        imported.advance(211)
        self.computers["valeria"].service.recover_background_work(person_named("Valeria Montes"))
        assert self._shown("import").state is TaskState.INTERRUPTED

    @_step(Keyword.WHEN, r"Valeria Montes dismisses the import")
    def valeria_dismisses_the_import(self, found: re.Match[str]) -> None:
        """Dismiss the import."""
        del found
        task = self.tasks["import"]
        self.computers["valeria"].service.dismiss_task(task.person, task.handle.task)

    @_step(Keyword.THEN, r"PACHA treats the import as cancelled and discards the 211 files")
    def the_import_is_cancelled(self, found: re.Match[str]) -> None:
        """Read the import Cancelled, with the 211 files it had finished."""
        del found
        imported = self._shown("import")
        assert (imported.state, imported.units_done) == (TaskState.CANCELLED, 211)

    @_step(Keyword.THEN, r"PACHA lists the import seven days, marked cancelled")
    def the_import_is_listed_seven_days(self, found: re.Match[str]) -> None:
        """Read the import listed seven days from the dismissal."""
        del found
        imported = self._shown("import")
        assert imported.listed_until == self._now("import") + _SEVEN_DAYS

    @_step(Keyword.THEN, r"importing the card starts again from file 1")
    def the_import_offers_no_retry(self, found: re.Match[str]) -> None:
        """Read that no retry is offered, so a new import starts from file 1."""
        del found
        assert self._shown("import").offered == frozenset()

    @_step(
        Keyword.GIVEN,
        r"a crash of the graphics card's driver interrupted run 20 of Iván Robles, .*",
    )
    def run_20_was_interrupted(self, found: re.Match[str]) -> None:
        """Start run 20, report 4 epochs and interrupt it."""
        del found
        run = self._start(
            "run 20", "ivan", "Iván Robles", TaskKind.TRAINING, 30, hardware=HardwareUse.LONG_RUN
        )
        self.computers["ivan"].elapse(4 * 3600)
        run.advance(4)
        self.computers["ivan"].service.recover_background_work(person_named("Iván Robles"))
        assert self._shown("run 20").state is TaskState.INTERRUPTED

    @_step(Keyword.WHEN, r"Iván Robles dismisses run 20")
    def ivan_dismisses_run_20(self, found: re.Match[str]) -> None:
        """Dismiss the run; Models and datasets ends it Failed with the reason «cancelada»."""
        del found
        task = self.tasks["run 20"]
        self.computers["ivan"].service.dismiss_task(task.person, task.handle.task)
        task.handle.fail(CANCELLED_RUN_REASON)

    @_step(
        Keyword.THEN,
        r"run 20 ends Failed with the reason «cancelada» and keeps the checkpoint of epoch 4 .*",
    )
    def run_20_ends_failed(self, found: re.Match[str]) -> None:
        """Read the run with its checkpoint, listed for seven days."""
        del found
        run = self._shown("run 20")
        assert (run.state, run.failure, run.kept) == (TaskState.FAILED, "cancelada", "4")
        assert run.listed_until == self._now("run 20") + _SEVEN_DAYS

    @_step(Keyword.THEN, r"neither task offers «Reintentar» afterwards")
    def neither_task_offers_a_retry(self, found: re.Match[str]) -> None:
        """Read both tasks without the action Retry."""
        del found
        for label in ("import", "run 20"):
            assert TaskAction.RETRY not in self._shown(label).offered

    # UC-50 E1 -------------------------------------------------------------------------------

    @_step(Keyword.GIVEN, r"Lorena Castillo, an annotator, downloads the 120 photos of a batch")
    def lorena_downloads_120_photos(self, found: re.Match[str]) -> None:
        """Start the download of 120 photos."""
        del found
        self._start("download", "lorena", "Lorena Castillo", TaskKind.DOWNLOAD, 120)

    @_step(Keyword.WHEN, r"the connection drops and the download fails with 40 photos received")
    def the_connection_drops(self, found: re.Match[str]) -> None:
        """Report 40 photos and fail the download, after the module's three retries."""
        del found
        download = self.tasks["download"].handle
        self.computers["lorena"].elapse(600)
        download.advance(40)
        download.fail("the connection dropped")

    @_step(Keyword.THEN, r"PACHA retries the download by itself after 1, 2 and 4 minutes")
    def the_download_retries_by_itself(self, found: re.Match[str]) -> None:
        """Skip the scenario: no merged code retries a download after 1, 2 and 4 minutes."""
        del found
        pytest.skip(
            "pending: UC-50 E1 waits for the retries of a download after 1, 2 and 4 minutes,"
            " which the module that runs photo downloads owns (D-571) and no merged task builds"
        )

    @_step(
        Keyword.THEN,
        r"PACHA then shows the download failed, with the reason and the 40 photos already received",
    )
    def the_download_shows_failed(self, found: re.Match[str]) -> None:
        """Read the failed download with its reason and its 40 photos."""
        del found
        download = self._labelled("lorena", "Lorena Castillo")["download"]
        assert (download.state, download.failure, download.units_done) == (
            TaskState.FAILED,
            "the connection dropped",
            40,
        )
        assert download.offered == {TaskAction.RETRY, TaskAction.DISMISS}

    @_step(Keyword.WHEN, r"Lorena Castillo retries the download later")
    def lorena_retries_the_download(self, found: re.Match[str]) -> None:
        """Retry the download."""
        del found
        self._retry("download")

    @_step(Keyword.THEN, r"the download continues with the other 80 photos")
    def the_download_continues(self, found: re.Match[str]) -> None:
        """Read the download running with 40 of 120 photos done."""
        del found
        download = self._shown("download")
        assert (download.state, download.units_done, download.units_total) == (
            TaskState.RUNNING,
            40,
            120,
        )

    @_step(Keyword.GIVEN, r"Valeria Montes, a coordinator, uploads photos")
    def valeria_uploads_photos(self, found: re.Match[str]) -> None:
        """Start an upload of three photos that take 4 MB on the computer."""
        del found
        self._start(
            "upload",
            "valeria",
            "Valeria Montes",
            TaskKind.UPLOAD,
            3,
            facts=OutsideFacts(_ORGANISATION, None, 4_000_000),
        )

    @_step(Keyword.WHEN, r"one photo fails its fingerprint check right after upload three times")
    def a_photo_fails_three_times(self, found: re.Match[str]) -> None:
        """Fail the upload after the module's three tries."""
        del found
        self.tasks["upload"].handle.fail("a photo failed its fingerprint check three times")

    @_step(
        Keyword.THEN,
        r"PACHA uploads the photo again from the local copy of Valeria Montes after each failure",
    )
    def the_photo_goes_up_again(self, found: re.Match[str]) -> None:
        """Skip the scenario: this world holds the shell alone, so no upload runs in it."""
        del found
        pytest.skip(
            "pending: UC-50 E1 waits for a binding over Synchronisation's upload, which sends a"
            " photo again after a failed fingerprint check, as UC-10 E29 shows (D-971)"
        )

    @_step(
        Keyword.THEN,
        r"after the third failure PACHA stops that upload and keeps the photo on the computer",
    )
    def the_upload_stops(self, found: re.Match[str]) -> None:
        """Read the upload failed, with the photo still on the computer."""
        del found
        upload = self._labelled("valeria", "Valeria Montes")["upload"]
        assert upload.state is TaskState.FAILED
        assert upload.failure is not None
        assert "fingerprint" in upload.failure
        assert upload.room_on_this_computer == 4_000_000

    @_step(Keyword.THEN, r"PACHA tells Valeria Montes and every other coordinator")
    def the_coordinators_are_told(self, found: re.Match[str]) -> None:
        """Skip the scenario: no upload of this world writes the record behind the notice."""
        del found
        pytest.skip(
            "pending: UC-50 E1 waits for a binding over Synchronisation's upload, whose record"
            " UploadFailure raises the notice for every coordinator, as UC-10 E29 shows (D-971)"
        )

    # UC-50 E2 -------------------------------------------------------------------------------

    @_step(Keyword.GIVEN, r"an export of Valeria Montes, a coordinator, is writing its last file")
    def an_export_writes_its_last_file(self, found: re.Match[str]) -> None:
        """Start an export of 8 files and report 7, the eighth being written."""
        del found
        export = self._start("export", "valeria", "Valeria Montes", TaskKind.EXPORT, 8)
        self.computers["valeria"].elapse(60)
        export.advance(7)

    @_step(Keyword.WHEN, r"Valeria Montes cancels the export")
    def valeria_cancels_the_export(self, found: re.Match[str]) -> None:
        """Cancel the export, read what it shows now, then play the module's safe point."""
        del found
        self._cancel("export")
        self.during_stop = self._shown("export")
        # The module finishes the file it writes, reports the eighth unit and hears «stop».
        self.told_to_stop = not self._stop_at_safe_point("export", 8)

    @_step(Keyword.THEN, r"PACHA shows the export stopping at its next safe point")
    def the_export_shows_stopping(self, found: re.Match[str]) -> None:
        """Read what the export showed right after the cancel, and that it has stopped since."""
        del found
        assert self.during_stop is not None
        assert (self.during_stop.state, self.during_stop.offered) == (
            TaskState.STOPPING,
            frozenset(),
        )
        assert self._shown("export").state is TaskState.CANCELLED

    @_step(
        Keyword.THEN,
        r"the export finishes that file and then stops, so no half-written file is left",
    )
    def the_export_finishes_its_file(self, found: re.Match[str]) -> None:
        """Read that the module was told to stop and reported the eighth unit first."""
        del found
        assert self.told_to_stop is True
        assert self._shown("export").units_done == 8

    @_step(Keyword.THEN, r"PACHA shows the export cancelled and discarded whole")
    def the_export_shows_cancelled(self, found: re.Match[str]) -> None:
        """Read the export Cancelled and no longer offered a cancel."""
        del found
        export = self._shown("export")
        assert (export.state, export.offered) == (TaskState.CANCELLED, frozenset())

    @_step(Keyword.THEN, r"none of its files remain")
    def none_of_its_files_remain(self, found: re.Match[str]) -> None:
        """Cancel a real export of an invented season and read that it leaves no file.

        The shell's own list plays the module in the steps above. This step runs the command
        itself, in a folder of its own, because the claim is about the files that the export
        writes: it stops at its next safe point, reports it, and leaves nothing at the destination
        or in the staging folder (``export_package``; UC-11 E6).
        """
        del found
        work = ScriptedWork(stop_after=1)
        with (
            tempfile.TemporaryDirectory() as name,
            PublicationWorld.open(Path(name) / "data", work=lambda _: work) as world,
        ):
            world.season()
            world.arrange_export()

            world.service.export_package(world.coordinator, world.request())

            staging = world.files.folder / "export-staging"
            assert not world.out.exists() or not any(world.out.iterdir())
            assert not staging.exists() or not any(staging.iterdir())
            (report,) = work.reports
            assert report.state == "stopped"


@contextmanager
def open_world(folder: Path) -> Iterator[FollowWorkWorld]:
    """Open one shell for each computer of the scenario, in a folder of its own."""
    with ExitStack() as stack:
        computers: dict[str, ShellSetup] = {}
        for name in _COMPUTERS:
            (folder / name).mkdir()
            computers[name] = stack.enter_context(shell_in(folder / name))
        yield FollowWorkWorld(computers, stack, folder)
