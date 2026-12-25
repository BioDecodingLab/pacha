"""Compose the service of the Desktop shell, with its readings of the other modules' views.

The shell's composition keeps a file of its own, as every module's does (C13 of D-1066; the
arbiter's ruling of 17 December 2026 under D-1114). A task changes this file alone when it wires
the shell or adds a reading to ``RESTARTING_ACTS`` or ``FACTS_OF_TASKS``, so ``core.py`` stays
under Pylint's limit of 1,000 lines. ``ViewReadings`` and its tables live beside the builder,
since no builder may import ``core.py``, which imports them all.
"""

import datetime as dt
import functools
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Final

from pacha.desktop_shell.domain import OutsideFacts
from pacha.desktop_shell.runs import RunParts
from pacha.desktop_shell.service import DesktopShell
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.local_api.composed_module import ComposedModule
from pacha.local_api.notice_audience import open_audience
from pacha.local_api.pending_work import PendingWorkOfOwners
from pacha.local_api.publication_parts import STAGING_FOLDER
from pacha.local_api.shell_disk_lock import ShellDiskLock
from pacha.local_api.stand_ins import SearchNotBuilt, not_built
from pacha.publication.facts import DataFolderFacts
from pacha.publication.kept import KeptExports
from pacha.shared_kernel.enumerations import RestartReason, TaskKind
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import PersonId, TaskId
from pacha.shared_kernel.services import KeyMemory
from pacha.shared_kernel.views import OrganisationView, OwnerFile, PeopleView, RefusedActView
from pacha.synchronisation.adapters.disk_lock import OsDiskLock

if TYPE_CHECKING:
    from pacha.desktop_shell.ports import DiskLockPort as ShellDiskLockPort
    from pacha.desktop_shell.ports import ShellReadings

type ActFinder = Callable[[TaskId, dt.datetime], RestartReason | None]

RESTARTING_ACTS: Final[Mapping[TaskKind, ActFinder]] = MappingProxyType({})
"""For each kind of task, the reading that finds an act since the task stopped that makes its
retry start from the beginning.

Such an act anonymises, blanks, erases or marks the task's data (UC-50 V2.2). No module records
one in the table yet; the export's own reading, which needs the data folder, joins it in
``desktop_shell_wiring`` (C13 of D-1066)."""


def export_restart_finder(folder: Path, people: PeopleView) -> ActFinder:
    """Make the reading that tells why a retried export starts again (UC-11 E6.2, UC-50 V2.2).

    The export compares what stands now with what it kept, so the instant of the stop plays no
    part.

    Args:
        folder: PACHA's data folder.
        people: Synchronisation and membership's view of who holds which role in force.

    Returns:
        The reading.
    """
    kept = KeptExports(folder / STAGING_FOLDER)
    choice = OrganisationView(OwnerFile.of(folder, Module.SYNCHRONISATION))
    facts = DataFolderFacts(folder, people, choice)

    def find(task: TaskId, since: dt.datetime) -> RestartReason | None:
        del since  # The kept facts date the comparison, not the stop.
        export = kept.load(task)
        return None if export is None else facts.read().reason_since(export.job.facts)

    return find


type FactsFinder = Callable[[TaskId], OutsideFacts]

NO_OUTSIDE_FACTS: Final = OutsideFacts(None, None, None)
"""The facts of a task that no module holds, as the shell's port gives them."""

FACTS_OF_TASKS: Final[Mapping[TaskKind, FactsFinder]] = MappingProxyType({})
"""For each kind of task, the reading that gives what its module knows about a task of that kind.

These facts are the organisation's name and, for an upload, the days left at the storage's daily
limit and the room its photos take on this computer (UC-50 main.2). No module serves them through
a view yet, so the table is empty and every task shows none. The task that builds a kind's facts
adds its view's reading here as one line, such as the reading of an upload's days and room
(C13 of D-1066)."""


class ViewReadings:
    """Serves the Desktop shell's readings from the other modules' read-only views (D-1038).

    Until a module serves a reading, the planner's ruling of 18 November 2026 under D-1114 gives
    it an answer. A task gets the facts that no module holds, so the list of background work keeps
    answering, since the main journey follows its import there (UC-50). An evaluation's finished
    runs raise NotImplementedError, so only an evaluation's cancel warning answers 501.
    """

    def __init__(
        self, people: PeopleView, own_acts: Mapping[TaskKind, ActFinder] | None = None
    ) -> None:
        """Read through Synchronisation's people view.

        Args:
            people: The view of each person's roles in force.
            own_acts: The readings that need the data folder, which join ``RESTARTING_ACTS``.
        """
        self._people = people
        self._own_acts: Mapping[TaskKind, ActFinder] = own_acts or {}

    def access_in_force(self, person: PersonId) -> bool:
        """Tell whether a person still holds access, that is a role in force (UC-50 V3.1).

        Args:
            person: The person.

        Returns:
            True while she holds a role in force.
        """
        return bool(self._people.roles_in_force(person))

    def event_since(self, task: TaskId, kind: TaskKind, since: dt.datetime) -> RestartReason | None:
        """Find an act since a task stopped that makes its retry start from the beginning.

        Args:
            task: The task.
            kind: What the task does, which picks the reading of ``RESTARTING_ACTS``.
            since: When the task stopped, by PACHA's trusted time (D-371).

        Returns:
            The act's reason, or None when no reading covers the kind or none finds an act.
        """
        find = {**RESTARTING_ACTS, **self._own_acts}.get(kind)
        return None if find is None else find(task, since)

    def facts_of(self, task: TaskId, kind: TaskKind) -> OutsideFacts:
        """Give what the module that runs a task knows about it and the shell does not keep.

        Args:
            task: The task.
            kind: What the task does, which picks the reading of ``FACTS_OF_TASKS``.

        Returns:
            The facts that the kind's reading gives, or ``NO_OUTSIDE_FACTS`` when no reading
            covers the kind.
        """
        find = FACTS_OF_TASKS.get(kind)
        return NO_OUTSIDE_FACTS if find is None else find(task)

    def time_of_finished_runs(self, evaluation: TaskId) -> dt.timedelta:
        """Refuse to give an evaluation's finished runs, since Models and datasets serves no view.

        The runs come from Models and datasets once its task builds evaluations (UC-32).

        Args:
            evaluation: The evaluation's task.

        Raises:
            NotImplementedError: Always.
        """
        del evaluation  # No view reads the runs.
        not_built("the finished runs of an evaluation")


@contextmanager
def shell_subscriber(
    folder: Path, people: PeopleView, keys: KeyMemory
) -> Iterator[Callable[[OwnFile], DesktopShellSubscriber]]:
    """Give the maker of the shell's subscriber, which asks the other modules' views.

    The subscriber hears whom each notice goes to, which refused acts a coordinator may count
    (UC-10 E9.1) and which records this computer made. The training pack has no source until task
    REL-PACK, so a run that needs the pack lists no download (D-1096).

    Args:
        folder: PACHA's data folder, whose modules' files exist.
        people: The view of Synchronisation and membership's people.
        keys: The outbox, which remembers each key that this computer made a record under.

    Yields:
        The maker, which takes the shell's own file, as the core makes every subscriber. The
        subscriber asks its questions until the block ends.
    """
    with open_audience(folder, people) as audience:
        yield functools.partial(
            DesktopShellSubscriber,
            audience=audience,
            runs=RunParts(this_computer=keys),
            kept=RefusedActView(OwnerFile.of(folder, Module.SYNCHRONISATION)),
        )


def desktop_shell_wiring(parts: ComposedModule) -> DesktopShell:
    """Make the service of the Desktop shell from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service, which reads the other modules through ``ViewReadings``.
    """
    disk_lock: ShellDiskLockPort = ShellDiskLock(OsDiskLock(parts.folder))
    export_acts = {TaskKind.EXPORT: export_restart_finder(parts.folder, parts.people)}
    readings: ShellReadings = ViewReadings(parts.people, export_acts)
    return DesktopShell(
        parts.own,
        parts.clock,
        disk_lock,
        readings,
        people=parts.people,
        pending_work=PendingWorkOfOwners(parts.folder, parts.people, parts.clock),
        search=SearchNotBuilt(parts.folder),
        releases=parts.releases,
        goes_on_here=parts.work.goes_on_here,
    )
