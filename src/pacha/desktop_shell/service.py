"""The operations of the Desktop shell, one method of DesktopShell each.

Each operation keeps the catalog's name and signature, and its docstring states its design contract:
the preconditions, the postconditions and the exceptions, each with the use-case steps and decisions
behind it. A body raises NotImplementedError until the task that builds the operation fills it
(D-1114).

The commands write the shell's own file and append no record, because the list of background work
and the notices belong to this computer (D-1059). A command keeps its change where a replay of the
records never clears it, and each command writes in one transaction, so a disk that refuses the
write leaves the task as it was (B1 of each contract; D-577).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.

import datetime as dt
from collections.abc import Callable
from typing import Final

from pacha.desktop_shell import domain, store
from pacha.desktop_shell.domain import ENDED, HardwareQueue, VersionRecord, next_thing_of
from pacha.desktop_shell.errors import ReleaseFolderUnreachableError, UpdateSignatureInvalid
from pacha.desktop_shell.ports import DiskLockPort, ShellReadings
from pacha.desktop_shell.releases import VERSION_DOWNLOAD, Releases, result_of
from pacha.shared_kernel import dtos
from pacha.shared_kernel.dtos import (
    CancelWarning,
    PendingWork,
    RoleWork,
    SearchMatch,
    UpdateOffer,
)
from pacha.shared_kernel.enumerations import NoticeFilter, Role, TaskKind, TaskState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import OwnFile
from pacha.shared_kernel.identifiers import NoticeId, PersonId, StorageAccountId, TaskId
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.views import PendingWorkView, PeopleView, SearchView

# A task that PACHA's stop caught running, or stopping at a safe point, is unfinished (UC-50 V3.1).
_UNFINISHED: Final = frozenset({TaskState.RUNNING, TaskState.STOPPING})


class DesktopShell:  # pylint: disable=too-many-instance-attributes  # One per view and port the shell reads.
    """Runs the 14 operations of the catalog that the Desktop shell owns.

    Each public method is one operation of the operations catalog, with the catalog's signature and
    the design contract in its docstring; the local API gives each operation an address of its own
    (S1 of D-1061). The private methods are the internal steps that the class diagram gives this
    class, and only this class calls them.
    """

    def __init__(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per part the shell reads.
        self,
        own: OwnFile,
        clock: TrustedClock,
        disk_lock: DiskLockPort,
        readings: ShellReadings,
        *,
        people: PeopleView,
        pending_work: PendingWorkView,
        search: SearchView,
        releases: Releases,
        goes_on_here: Callable[[TaskId], bool],
    ) -> None:
        """Wire the service to the shell's own file and to what it asks outside.

        Args:
            own: The shell's own file, open for writing.
            clock: PACHA's trusted time, which dates each change (D-371).
            disk_lock: The lock of the disk that holds PACHA's data (D-959).
            readings: What the other modules tell the shell about a task.
            people: The view of the roles that a person holds in force (D-1038).
            pending_work: The view of the work that waits for a person in each role (D-1038).
            search: The view of the names that a person's roles let her find (D-1038).
            releases: What the shell needs to offer and download a version of PACHA: the folder
                of releases, the release key, the outbox's view and the running version (D-592).
            goes_on_here: Tells whether a module started or resumed a task since PACHA opened, as
                ``ShellWork`` remembers it.
        """
        self._own = own
        self._clock = clock
        self._disk_lock = disk_lock
        self._readings = readings
        self._people = people
        self._pending_work = pending_work
        self._search = search
        self._releases = releases
        self._goes_on_here = goes_on_here
        # The record that the last look checked: a retry of its download needs it to start the
        # copy, and no network call belongs in a retry (UC-50 V2.2).
        self._offered: VersionRecord | None = None

    def cancel_task(
        self,
        member: PersonId,  # noqa: ARG002  # pylint: disable=unused-argument  # The catalog fixes the parameters; P2 names her task (S1 of D-1061).
        task: TaskId,
    ) -> None:
        """Cancels a task that is running or waiting.

        PACHA discards the task whole, except the units it finished.

        Use-case steps: UC-14 V10.1, UC-14 V15.1, UC-50 V1.1.

        Preconditions:
            P3: The task is running or waiting, and it is no synchronisation and no erasure (UC-50
                V1.1, UC-50 E2, UC-14 V10.1, UC-14 V15.1, D-576).

        Postconditions:
            Q1: The task is cancelled and discarded whole, or it shows Stopping until its next safe
                point and then Cancelled (UC-50 V1.2, E2.1; D-570).
            Q2: The task keeps only its whole finished units, such as the cards of an archive
                import, or the last checkpoint of a training run for seven days (UC-50 V1.2; D-816).

        Records:
            BackgroundTask row (D-1059).

        Args:
            member: A person with this identifier exists in the organisation (UC-50 pre).
            task: A task with this identifier is listed on this computer under her login, or waits
                behind her (UC-50 V1.1).
        """
        a_task = self._find_task(task)
        # A task inside a unit, such as a file half copied, stops at its next safe point, so
        # it shows Stopping until its module stops it (UC-50 E2.1; D-570).
        state = TaskState.CANCELLED if a_task.at_safe_point() else TaskState.STOPPING
        units = a_task.finished_units()
        a_task.set_state(state)
        a_task.set_kept(units)
        self._keep(a_task)
        # A download on its own thread hears the cancel only through its next report, so the
        # delivery that tells it comes now and not at the clock's next beat (UC-50 V1.2).
        self._releases.downloads.deliver()

    def dismiss_task(
        self,
        member: PersonId,  # noqa: ARG002  # pylint: disable=unused-argument  # The catalog fixes the parameters; P2 names her task (S1 of D-1061).
        task: TaskId,
    ) -> None:
        """Gives up the retry of a task that failed or was interrupted.

        PACHA treats the task as cancelled and keeps only the whole units it had finished.

        Use-case steps: UC-50 V4.1.

        Preconditions:
            P3: The task failed or was interrupted (UC-50 V4.1).

        Postconditions:
            Q1: The task counts as cancelled (UC-50 V4.2).
            Q2: The task keeps only the whole units it had finished (UC-50 V4.2).

        Records:
            BackgroundTask row (D-1059).

        Args:
            member: A person with this identifier exists in the organisation (UC-50 pre).
            task: A task with this identifier is listed on this computer under her login, or waits
                behind her (UC-50 V4.1).
        """
        a_task = self._find_task(task)
        units = a_task.finished_units()
        a_task.set_state(TaskState.CANCELLED)
        a_task.set_kept(units)
        self._keep(a_task)

    def download_new_version(self, member: PersonId) -> None:
        """Downloads a newer version of PACHA from the shared folder in the background.

        The download happens only when a newer version exists, and PACHA checks its signature.
        A record whose signature fails ends the call with nothing listed. A package that is not
        the signed one ends its task Failed, and a cloud store that does not answer ends the call
        with nothing listed (B1).

        Use-case steps: UC-10 V5.1, UC-10 E6.1.

        Postconditions:
            Q1: If offer->notEmpty(): a download task lists the new version as background work
                (UC-10 V5.2; QA-9).
            Q2: If offer->notEmpty(): the task runs.

        Effects outside PACHA's files:
            Downloads the new version from the shared folder in the background and checks its
            signature before it offers to install (UC-10 V5.2, D-592).

        Records:
            BackgroundTask row (D-1059).

        Args:
            member: A person with this identifier exists in the organisation (UC-10 pre).

        Raises:
            UpdateSignatureInvalid: The signature of the downloaded version fails PACHA's own check
                (D-592).
        """
        try:
            offer = self._releases.cloud.newer_version()
        except ReleaseFolderUnreachableError:
            # B1: the shell reads nothing and lists nothing; the look at the next opening and
            # the next day tries again (D-592).
            return
        if offer is None:
            return
        if not self._signature_is_valid(offer):
            message = f"the signature of version {offer.version} fails PACHA's own check"
            raise UpdateSignatureInvalid(message)
        self._offered = offer
        self._download(member, offer)

    def get_background_task(self, member: PersonId, task: TaskId) -> dtos.BackgroundTask:
        """Returns one background task with its progress and result.

        Use-case steps: UC-50 V1.2, UC-50 V2.2, UC-50 V4.2, UC-50 V5.2, UC-50 E2.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-50 pre).
            task: A task with this identifier is listed on this computer under her login, or waits
                behind her (UC-50 V1.2, UC-50 V2.2, UC-50 V4.2, UC-50 V5.2, UC-50 E2.1).

        Returns:
            Each field of the result and the data it comes from:
            task: t.task (the identifier of the task, S12).
            kind: t.kind: Import, Upload, Synchronisation, Inference, Training and the other kinds
                of QA-9.
            organisation: the name of the organisation of the task, shown only for her own tasks
                (D-936).
            state: t.state: Running, Queued, Finished, Failed, Interrupted, Cancelled and the
                others.
            units_done: the progress record of the task (S12): the units finished.
            units_total: the progress record: the units to do.
            time_left: the progress record: the time left at the speed so far (QA-9).
            speed: the progress record: the speed of a copy.
            days_left_at_limit: for an upload of media, the days left at the storage's daily limit.
            room_on_this_computer: for an upload, the room its photos take on this computer until
                they are up.
            result: t.result: what the task produced.
            failure: t.failure: why the task failed.
            kept: what a cancelled or dismissed task keeps: its whole finished units or its last
                checkpoint.
            listed_until: seven days after the task finished or was cancelled.
            daily_reminder: whether the daily reminder for a pending dismissal is on.
            waits_for_other_person: true for a queued task behind a task of another person, which
                shows no name, organisation or progress (D-936).
            restart_reason: the event since the stop that makes the retry start again from the
                beginning (UC-50 V2.2).
            offered: the actions the task allows: Cancel, Retry, Dismiss, StartAgain.

        Raises:
            LookupError: The list holds no task of hers with this identifier (P2).
        """
        a_task = self._find_task_of_her(member, task)
        return a_task.describe(member, self._readings, HardwareQueue(self._all_tasks()))

    def get_cancel_warning(self, member: PersonId, task: TaskId) -> CancelWarning | None:
        """Returns the hours of work that cancelling the task would throw away, if any.

        Use-case steps: UC-50 V1.1.

        Preconditions:
            P3: The task is running or waiting (UC-50 V1.1).

        Args:
            member: A person with this identifier exists in the organisation (UC-50 pre).
            task: A task with this identifier is listed on this computer under her login, or waits
                behind her (UC-50 V1.1).

        Returns:
            Each field of the result and the data it comes from:
            hours_thrown_away: the time of the finished runs that an evaluation would discard
                together with itself (UC-50 V1.1; UC-32 V2).

        Raises:
            LookupError: The list holds no task of hers with this identifier (P2).
        """
        hours = self._find_task_of_her(member, task).hours_of_finished_work(self._readings)
        # Only an evaluation throws finished runs away, so every other task cancels without a
        # warning (UC-50 V1.1).
        return CancelWarning(hours_thrown_away=hours) if hours > dt.timedelta(0) else None

    def get_pending_work(self, member: PersonId) -> PendingWork:
        """Returns the work waiting for the person in each of her roles.

        The result adds her week's figures and her notices.

        Use-case steps: UC-51 main.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-51 pre).

        Returns:
            Each field of the result and the data it comes from:
            roles: one RoleWork for each role in force of the person (A30, C21.role), read through
                the views of the modules that own each kind of pending item (UC-51 main.2).
            week_figures: her work of the week, such as the answers she gave (WeekMeasure), counted
                through the views of BC1.
            recent_activity: her recent activity lines, read through the views of the modules.
            notices: her unread notices (strike S13).
        """
        roles = sorted(self._people.roles_in_force(member), key=list(Role).index)
        work = []
        for role in roles:
            items = tuple(self._pending_work.pending_of(member, role))
            # The view promises no order, so the shell applies the rule of the use case: the
            # batch she holds, then the nearest time limit, then the longest wait (UC-51 main.2).
            work.append(RoleWork(role=role, next_thing=next_thing_of(items), items=items))
        unread = self._find_unread_notices(member)
        # No view offers her week's figures or her recent activity yet, so both stay empty
        # until the design names the view that counts them (get_pending_work, definition of
        # week_figures and recent_activity).
        return PendingWork(
            roles=tuple(work),
            week_figures=(),
            recent_activity=(),
            notices=tuple(notice.describe() for notice in unread),
        )

    def get_required_version(self, storage_account: StorageAccountId) -> str:
        """Returns the version of PACHA that the shared folder requires.

        A cloud store that does not answer stops the call with the port's own error, which the
        local API answers as 503 and no contract names.

        Use-case steps: UC-44 E1.1.

        Effects outside PACHA's files:
            Reads the version record of the shared folder (UC-44 E1.1, D-592).

        Args:
            storage_account: The storage account is one the storage confirmed for her (UC-44 E1.1).

        Returns:
            Each field of the result and the data it comes from:
            version: the version named by the version record of the shared folder (D-1097; D-592).
        """
        return self._releases.cloud.required_version(storage_account)

    def get_update_offer(
        self,
        member: PersonId,  # noqa: ARG002  # pylint: disable=unused-argument  # The catalog fixes the parameters (S1 of D-1061).
    ) -> UpdateOffer:
        """Returns the newer version of PACHA that the shared folder offers, if any.

        A cloud store that does not answer stops the call with the port's own error, which the
        local API answers as 503 and no contract names.

        Use-case steps: UC-10 V5.2, UC-10 E6.1.

        Effects outside PACHA's files:
            Reads the version records of the shared folder (UC-10 V5.2, D-592).

        Args:
            member: A person with this identifier exists in the organisation (UC-10 pre).

        Returns:
            Each field of the result and the data it comes from:
            is_latest: true when no version record names a newer version.
            new_version: the version of the newer version record.
            version_needed: the version that the record files of the cloud store need, when they are
                newer than this one (UC-10 E6.1).
            release_notes: what changed, from the version record.
            records_not_sent: the records in the outbox of BC2, which the restart warning names
                (UC-10 V5.2).
            background_work_running: the tasks running now, which the restart warning names.
        """
        offered = self._releases.cloud.newer_version()
        needed = None
        if offered is not None and offered.store_needs > self._releases.version:
            needed = str(offered.store_needs)
        return UpdateOffer(
            is_latest=offered is None,
            new_version=None if offered is None else str(offered.version),
            version_needed=needed,
            release_notes=None if offered is None else offered.release_notes,
            records_not_sent=self._releases.outbox.size(),
            background_work_running=self._count_running(),
        )

    def list_background_tasks(self, member: PersonId) -> list[dtos.BackgroundTask]:
        """Lists the background tasks of the person: imports, backups, transfers and runs.

        Use-case steps: UC-50 main.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-50 pre).

        Returns:
            Each field of the result and the data it comes from:
            task: t.task (the identifier of the task, S12).
            kind: t.kind: Import, Upload, Synchronisation, Inference, Training and the other kinds
                of QA-9.
            organisation: the name of the organisation of the task, shown only for her own tasks
                (D-936).
            state: t.state: Running, Queued, Finished, Failed, Interrupted, Cancelled and the
                others.
            units_done: the progress record of the task (S12): the units finished.
            units_total: the progress record: the units to do.
            time_left: the progress record: the time left at the speed so far (QA-9).
            speed: the progress record: the speed of a copy.
            days_left_at_limit: for an upload of media, the days left at the storage's daily limit.
            room_on_this_computer: for an upload, the room its photos take on this computer until
                they are up.
            result: t.result: what the task produced.
            failure: t.failure: why the task failed.
            kept: what a cancelled or dismissed task keeps: its whole finished units or its last
                checkpoint.
            listed_until: seven days after the task finished or was cancelled.
            daily_reminder: whether the daily reminder for a pending dismissal is on.
            waits_for_other_person: true for a queued task behind a task of another person, which
                shows no name, organisation or progress (D-936).
            restart_reason: the event since the stop that makes the retry start again from the
                beginning (UC-50 V2.2).
            offered: the actions the task allows: Cancel, Retry, Dismiss, StartAgain.
        """
        now = self._clock.now()
        queue = HardwareQueue(self._all_tasks())
        # A task that left the list after its seven days is no longer shown (UC-50 main.2).
        mine = [
            a_task
            for a_task in sorted(
                self._find_tasks_of(member), key=lambda a_task: (a_task.started_at, a_task.task)
            )
            if (leaves := a_task.listed_until()) is None or leaves > now
        ]
        return [a_task.describe(member, self._readings, queue) for a_task in mine]

    def list_matches(self, member: PersonId, name_part: str) -> list[SearchMatch]:
        """Lists the items her roles let her see whose names contain the typed part.

        Use-case steps: UC-51 V3.1.

        Args:
            member: A person with this identifier exists in the organisation (UC-51 pre).
            name_part: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            kind: Sequence, Batch, Camera, Deployment, Survey or Person.
            name: the name of the item: a sequence, batch, camera, deployment, survey or person
                name.
            item: the identifier of the item, read through the view of the module that owns it
                (UC-51 V3.2).
        """
        roles = self._people.roles_in_force(member)
        return self._search.names_containing(name_part, roles)

    def list_notices(
        self,
        member: PersonId,
        filter: NoticeFilter | None,  # noqa: A002  # pylint: disable=redefined-builtin  # The catalog fixes this operation's parameters (S1 of D-1061).
    ) -> list[dtos.Notice]:
        """Lists the notices for the person, newest first.

        The filter, when she gives one, narrows the list.

        Use-case steps: UC-10 V6.1, UC-10 V7.5, UC-10 E3.2, UC-10 E4.1, UC-10 E5.1, UC-10 E7.1,
        UC-10 E9.1, UC-10 E10.1, UC-10 E10.2, UC-10 E11.4, UC-10 E12.3, UC-10 E13.1, UC-10 E14.1,
        UC-10 E15.1, UC-10 E15.2, UC-10 E16.1, UC-10 E17.2, UC-10 E17.3, UC-10 E18.1, UC-10 E19.2,
        UC-10 E20.1, UC-10 E21.2, UC-10 E22.1, UC-10 E23.1, UC-10 E24.1, UC-10 E25.1, UC-10 E27.1,
        UC-10 E28.1, UC-10 E29.2, UC-16 E7.1, UC-16 E8.1, UC-18 E6.1, UC-19 E5.1, UC-19 E7.1, UC-19
        E8.2, UC-19 E10.1, UC-36 V4.2, UC-37 V3.2, UC-37 E3.1, UC-45 V1.1, UC-47 V1.2, UC-47 E2.1,
        UC-48 E2.1, UC-48 E9.1, UC-48 E10.1, UC-48 E3.1, UC-51 V2.2.

        Args:
            member: A person with this identifier exists in the organisation (UC-10 pre).
            filter: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            kind: n.kind: one of the NoticeKind values (strike S13).
            reason: the reason of a closure: Replaced, Cancelled or HandedBackElsewhere.
            assignment: the assignment the notice names, empty when none.
            field: the field of a sequence the notice names, empty when none.
            notice: the identifier of the notice.
            text: the text the notice shows.
            read: whether the person marked it read.
            raised_at: when the notice was raised.
        """
        # Without a filter, the list shows every notice, as the filter All does (UC-51 V2).
        chosen = NoticeFilter.ALL if filter is None else filter
        return [notice.describe() for notice in self._find_notices_of(member, chosen)]

    def mark_notices_read(self, member: PersonId, notices: set[NoticeId]) -> None:
        """Marks the notices as read.

        Use-case steps: UC-51 V2.1.

        Postconditions:
            Q1: Each notice is read; under all notices it stays listed, shown as read (UC-51 V2.2).

        Records:
            Notice row (D-1059).

        Args:
            member: A person with this identifier exists in the organisation (UC-51 pre).
            notices: Each notice with these identifiers exists and is addressed to her (UC-51 V2.1).
        """
        chosen = self._find_notices_among(member, notices)
        for notice in chosen:
            notice.set_read(read=True)
        with self._own.transaction() as connection:
            store.keep_read(connection, chosen)

    def recover_background_work(self, member: PersonId) -> None:
        """Rebuilds from the outbox each record file half written or half uploaded.

        The operation then runs the missed synchronisation, continues the network tasks that her
        access still allows and marks every other unfinished task interrupted.

        PACHA runs the operation when it starts again. Use-case steps: UC-50 V3.1.

        Postconditions:
            Q1: The uploads and downloads of photos, the Epicollect fetches and the notary stamps
                that were under way continue by themselves while her access still allows them (UC-50
                V3.1; D-571, D-572).
            Q2: Every other task that was running shows Interrupted, because PACHA was quit, the
                computer shut down or the power failed, and waits for her retry. A queued task keeps
                its place, so the next one starts by itself (UC-50 V3.1; D-577, D-1022, D-1060).

        Effects outside PACHA's files:
            Checks the disk lock when PACHA opens, before she asks anything (UC-50 V3.1, D-959).

        Records:
            BackgroundTask row (D-1059).

        Args:
            member: A person with this identifier exists in the organisation (UC-50 pre).
        """
        # The disk lock is checked when PACHA opens, before she asks anything (UC-50 V3.1,
        # D-959); the port acts on what it finds, and the tasks below do not depend on it.
        self._disk_lock.check_lock()
        # Work that a module began since PACHA opened, such as the run that waited first in the
        # line, goes on whenever the window calls the recovery (UC-50 V3.1, D-1022, D-1114).
        unfinished = {
            a_task
            for a_task in self._find_unfinished_tasks()
            if not self._goes_on_here(a_task.task)
        }
        for a_task in unfinished:
            goes_on = a_task.is_network_task() and a_task.access_still_allows(
                member, self._readings
            )
            a_task.set_state(TaskState.RUNNING if goes_on else TaskState.INTERRUPTED)
        at = self._clock.now()
        with self._own.transaction() as connection:
            for a_task in unfinished:
                store.keep_change(connection, a_task, at)

    def retry_task(
        self,
        member: PersonId,  # noqa: ARG002  # pylint: disable=unused-argument  # The catalog fixes the parameters; P2 names her task (S1 of D-1061).
        task: TaskId,
    ) -> None:
        """Continues a task that failed or was interrupted.

        The task resumes where it stopped, or from the beginning when an event since the stop
        requires it.

        Use-case steps: UC-50 V2.1.

        Preconditions:
            P3: The task failed or was interrupted (UC-50 V2.1).

        Postconditions:
            Q1: The task runs again, or waits behind the tasks that hold the hardware (UC-50 V2.2;
                UC-29 V5, D-1022).
            Q2: If eventSinceStop(a_task)->notEmpty(): the task says why it starts again from the
                beginning: an anonymisation, an access change, a blanked answer, an erased file or
                message, a change of the media choice or a mark not public (UC-50 V2.2).

        Records:
            BackgroundTask row (D-1059).

        Args:
            member: A person with this identifier exists in the organisation (UC-50 pre).
            task: A task with this identifier is listed on this computer under her login, or waits
                behind her (UC-50 V2.1).
        """
        a_task = self._find_task(task)
        heavy = a_task.is_heavy()
        held = HardwareQueue(self._all_tasks()).is_held()
        a_task.set_state(TaskState.QUEUED if held and heavy else TaskState.RUNNING)
        reason = a_task.event_since_stop(self._readings)
        if reason is None:
            # Q2 is silent on a retry that finds no event. The reason belongs to one retry, so
            # this task goes on from where it stopped and drops an earlier retry's reason (UC-50
            # V2.2).
            a_task.restart_reason = None
        else:
            a_task.set_restart_reason(reason)
        with self._own.transaction() as connection:
            store.keep_change(connection, a_task, self._clock.now())
            if reason is not None:
                # The task starts again from its first unit, so its count goes back to 0 in
                # the same transaction as its state (UC-50 V2.2; B1 of the contract).
                store.keep_progress(connection, a_task)
        self._run_retried_download(a_task)

    def _find_task(self, task: TaskId) -> domain.BackgroundTask:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: cancel_task 2, dismiss_task 2, retry_task 2, get_background_task 2 and
        get_cancel_warning 2. The end of a download's copy reaches the file first (see
        ``_deliver_downloads``).
        """
        self._deliver_downloads()
        found = store.find_task(self._own.connection, task)
        if found is None:
            # P2 makes the caller name a listed task, so a missing one is a caller's fault.
            message = f"the list of background work holds no task {task}"
            raise UnknownIdentifierError(message)
        return found

    def _find_task_of_her(self, member: PersonId, task: TaskId) -> domain.BackgroundTask:
        found = self._find_task(task)
        if found.person != member:
            # P2 makes the caller name a task of hers, and a person never reads what another
            # person runs on a shared computer (UC-50 main.2; D-936).
            message = f"the list of background work holds no task {task} of this person"
            raise UnknownIdentifierError(message)
        return found

    def _find_unfinished_tasks(self) -> set[domain.BackgroundTask]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: recover_background_work 3.
        """
        return {task for task in self._all_tasks() if task.state in _UNFINISHED}

    def _signature_is_valid(self, offer: VersionRecord) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: download_new_version 3.
        """
        return self._releases.key.signature_holds(offer.signed_text(), offer.signature)

    def _find_notices_among(self, member: PersonId, notices: set[NoticeId]) -> set[domain.Notice]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: mark_notices_read 2.
        """
        return set(store.notices_among(self._own.connection, member, notices))

    def _find_tasks_of(self, member: PersonId) -> set[domain.BackgroundTask]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_background_tasks 2.
        """
        # Each person sees only the tasks started under her login, a task of hers that waits
        # behind another person's included (UC-50 main.2; D-361, D-355, D-936).
        return {a_task for a_task in self._all_tasks() if a_task.person == member}

    def _find_unread_notices(self, member: PersonId) -> list[domain.Notice]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: get_pending_work 4.
        """
        return self._find_notices_of(member, NoticeFilter.UNREAD)

    def _count_running(self) -> int:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_update_offer 4.
        """
        return sum(1 for a_task in self._all_tasks() if a_task.state is TaskState.RUNNING)

    def _find_notices_of(
        self,
        member: PersonId,
        filter: NoticeFilter,  # noqa: A002  # pylint: disable=redefined-builtin  # The class diagram fixes this method's parameters.
    ) -> list[domain.Notice]:
        """Basic query: returns stored data and changes nothing.

        Steps that call it: list_notices 2.
        """
        notices = store.notices_of(self._own.connection, member)
        return [notice for notice in notices if filter is NoticeFilter.ALL or not notice.read]

    def _all_tasks(self) -> list[domain.BackgroundTask]:
        self._deliver_downloads()
        return store.all_tasks(self._own.connection)

    def _deliver_downloads(self) -> None:
        """Write how the ended downloads of a version ended into the file, on the core's thread.

        A download copies on a thread of its own, which never touches the file, since a connection
        of Python's sqlite3 serves only the thread that opened it (D-1057). Every read of a task
        therefore delivers the ends first, so the person who looks sees an ended task as ended.
        The bytes of a running copy wait for the clock's beat: a write here would name the list
        that the window is reading, and it would read the list again without end (QA-9, D-1059).
        """
        self._releases.downloads.deliver_ends()

    def _download(self, member: PersonId, offer: VersionRecord) -> None:
        """Start the download of an offered version, or run again the task that lists it.

        One task lists the computer's download of a version (``VERSION_DOWNLOAD``), so the list
        never holds two tasks for one download. The task is new, or it shows Running with no copy
        behind it, as after a retry or a power cut, or it ended and starts again from its first
        unit. A task whose copy still runs, or that finished the offered version, needs nothing
        (UC-10 V5.1, E6.1; UC-50 V2.1, V3.1; D-1059).

        Steps that call it: download_new_version 4.
        """
        self._deliver_downloads()
        listed = store.find_task(self._own.connection, VERSION_DOWNLOAD)
        if listed is not None and listed.result == result_of(offer.version):
            # The daily look finds the version that an earlier look kept, and a second download
            # would list the same one again (UC-10 V5.1: «every day»).
            return
        if self._releases.downloads.serves(VERSION_DOWNLOAD):
            # A look that comes while the copy runs would start a second copy into the same
            # partial file and the same task, even for a newer version.
            return
        if listed is None:
            a_task = domain.BackgroundTask.create(
                TaskKind.DOWNLOAD, member, at=self._clock.now(), task=VERSION_DOWNLOAD
            )
            a_task.set_state(TaskState.RUNNING)
            self._list(a_task)
        elif listed.state in ENDED:
            # A download that failed, was cancelled or kept an older version leaves the version to
            # the next look, which starts the same task again.
            with self._own.transaction() as connection:
                store.restart_task(connection, VERSION_DOWNLOAD, member, self._clock.now())
        self._releases.cloud.fetch_version(offer, self._find_task(VERSION_DOWNLOAD))

    def _run_retried_download(self, a_task: domain.BackgroundTask) -> None:
        """Start the copy of a version's download that its person retried, as the retry promises.

        The retry only sets the task Running, and only the shell's folder of releases copies a
        package, so the shell starts the copy now for the version that the last look offered.
        A retry before the first look of this start starts nothing here: the next look finds the
        task Running with no copy and resumes it (UC-50 V2.2).
        """
        offer = self._offered
        if offer is not None and a_task.task == VERSION_DOWNLOAD:
            self._download(a_task.person, offer)

    def _list(self, a_task: domain.BackgroundTask) -> None:
        """List a task that this call created, as one that the shell started itself (D-1059)."""
        with self._own.transaction() as connection:
            store.list_task(
                connection,
                a_task.task,
                a_task.kind,
                a_task.person,
                state=a_task.state,
                hardware=a_task.hardware,
                source=domain.TaskSource.START,
                at=a_task.started_at,
                units_total=a_task.progress.units_total,
            )

    def _keep(self, a_task: domain.BackgroundTask) -> None:
        with self._own.transaction() as connection:
            store.keep_change(connection, a_task, self._clock.now())
