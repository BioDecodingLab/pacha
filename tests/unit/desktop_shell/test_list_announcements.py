"""Each committed write of a list of the Desktop shell names that list (D-1059).

The window reads a list again only when the core names it, so these tests cover the writers of
the shell's file: the tasks' reports, the commands of UC-50 and UC-51, the notices of the store
and the tables that the subscriber fills. A read of the list names nothing while a download runs,
since a window that reads on each announcement would otherwise never stop.
"""

import queue
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from pacha.desktop_shell.announcements import announce_written_lists
from pacha.desktop_shell.changes import ShellList
from pacha.desktop_shell.downloads import Ended, Report
from pacha.desktop_shell.notice_board import NoticeBoard
from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.desktop_shell.tables import open_own_file
from pacha.shared_kernel.enumerations import NoticeFilter, NoticeKind, TaskKind, TaskState
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record, new_record_id
from pacha.shared_kernel.values import ArrivalKey
from pacha.shared_kernel.work import TaskProgress
from tests.support.desktop_shell import ShellSetup

_TASK_LISTS = [ShellList.BACKGROUND_TASKS, ShellList.HARDWARE_QUEUE]


@dataclass
class _Heard:
    """The lists that the core named, in order."""

    lists: list[ShellList] = field(default_factory=list)

    def announce(self, changed: ShellList) -> None:
        self.lists.append(changed)


@pytest.fixture
def announced(tmp_path: Path) -> Iterator[tuple[ShellSetup, _Heard]]:
    heard = _Heard()
    with open_own_file(tmp_path) as own:
        announce_written_lists(own, heard)
        yield ShellSetup(own), heard


def _start(shell: ShellSetup) -> TaskProgress:
    return shell.work.start(TaskKind.EXPORT, shell.member, 4)


# A report of progress writes only the progress of a task, so the queue of heavy work keeps
# its order; every other write may move a task in the queue.
@pytest.mark.parametrize(
    ("write", "named"),
    [
        pytest.param(
            lambda _shell, task: task.advance(1), [ShellList.BACKGROUND_TASKS], id="advance"
        ),
        pytest.param(
            lambda _shell, task: task.set_total(9), [ShellList.BACKGROUND_TASKS], id="set_total"
        ),
        pytest.param(lambda _shell, task: task.finish("4 files"), _TASK_LISTS, id="finish"),
        pytest.param(lambda _shell, task: task.fail("no room"), _TASK_LISTS, id="fail"),
        pytest.param(lambda _shell, task: task.stopped(), _TASK_LISTS, id="stopped"),
        pytest.param(lambda shell, task: shell.work.resume(task.task), _TASK_LISTS, id="resume"),
        pytest.param(
            lambda shell, task: shell.service.cancel_task(shell.member, task.task),
            _TASK_LISTS,
            id="cancel",
        ),
    ],
)
def test_each_write_of_a_task_names_the_lists_that_read_it(
    announced: tuple[ShellSetup, _Heard],
    write: Callable[[ShellSetup, TaskProgress], object],
    named: list[ShellList],
) -> None:
    shell, heard = announced
    task = _start(shell)
    heard.lists.clear()

    write(shell, task)

    assert heard.lists == named


def test_a_task_is_named_once_another_connection_can_read_its_row(tmp_path: Path) -> None:
    rows: list[int] = []
    path = own_file_path(tmp_path, Module.DESKTOP_SHELL)

    class _Reading:
        def announce(self, changed: ShellList) -> None:
            # ListChanges fixes the parameter, and this double asks only when it is named.
            del changed
            # A second connection sees only what was committed.
            with closing(open_file(path, read_only=True)) as other:
                rows.append(other.execute("SELECT count(*) FROM background_task").fetchone()[0])

    with open_own_file(tmp_path) as own:
        announce_written_lists(own, _Reading())
        shell = ShellSetup(own)

        _start(shell)

    assert rows == [1, 1]


def _delete_on_a_full_disk(shell: ShellSetup, task: TaskProgress) -> None:
    with shell.own.transaction() as connection:
        connection.execute("DELETE FROM background_task WHERE id = ?", (str(task.task),))
        message = "the disk filled"
        raise RuntimeError(message)


def test_a_write_that_is_undone_names_no_list(announced: tuple[ShellSetup, _Heard]) -> None:
    shell, heard = announced
    task = _start(shell)
    heard.lists.clear()

    with pytest.raises(RuntimeError):
        _delete_on_a_full_disk(shell, task)
    with shell.own.transaction():
        pass

    assert heard.lists == []


def test_a_notice_of_the_store_and_its_end_name_the_notices(
    announced: tuple[ShellSetup, _Heard],
) -> None:
    shell, heard = announced
    notices = ShellStoreNotices(shell.own, shell.clock)

    notices.tell(shell.member, NoticeKind.NO_COORDINATOR_SYNCHRONISED, None, "since Monday")
    told = list(heard.lists)
    notices.end(shell.member, NoticeKind.NO_COORDINATOR_SYNCHRONISED, spared="since Tuesday")

    assert told == [ShellList.NOTICES]
    assert heard.lists == [ShellList.NOTICES, ShellList.NOTICES]


def test_marking_a_notice_read_names_the_notices(announced: tuple[ShellSetup, _Heard]) -> None:
    shell, heard = announced
    ShellStoreNotices(shell.own, shell.clock).tell(
        shell.member, NoticeKind.CLOCK_OFF, None, "since Monday"
    )
    (notice,) = shell.service.list_notices(shell.member, NoticeFilter.UNREAD)
    heard.lists.clear()

    assert notice.notice is not None

    shell.service.mark_notices_read(shell.member, {notice.notice})

    assert heard.lists == [ShellList.NOTICES]


def test_a_timing_that_a_record_gives_names_the_measurement_log(
    announced: tuple[ShellSetup, _Heard],
) -> None:
    shell, heard = announced

    with shell.own.transaction() as connection:
        connection.execute(
            "INSERT INTO measurement_event (id, kind, record, measured_at) VALUES (?, ?, ?, ?)",
            ("a", "ModelTiming", "b", "2026-12-25T10:00:00+00:00"),
        )

    assert heard.lists == [ShellList.MEASUREMENT_EVENTS]


def test_a_notice_listed_and_told_again_in_one_transaction_names_the_notices_once(
    announced: tuple[ShellSetup, _Heard],
) -> None:
    shell, heard = announced
    now = shell.clock.now()
    record = Record(
        identifier=new_record_id(now),
        type="Invented",
        version=1,
        author=shell.member,
        key=ComputerKeyId("ab" * 32),
        time=now,
        superseded_record=None,
        body={},
    )
    arrival = ArrivalKey(now, record.identifier)

    # The second telling takes the upsert's other branch, whose conflict clause the trigger of
    # the notice takes over, so a note that leans on a clause of its own would fail here.
    with shell.own.transaction():
        for text in ("1 act", "2 acts"):
            NoticeBoard(shell.own).tell(
                record, arrival, shell.member, NoticeKind.CLOCK_OFF, text=text
            )

    assert heard.lists == [ShellList.NOTICES]


class _ByteByByte:
    """A copy that reports one more byte each time the test lets it, until the test ends it."""

    def __init__(self) -> None:
        self._moves: queue.Queue[bool] = queue.Queue()
        self._reported: queue.Queue[int] = queue.Queue()

    def __call__(self, report: Report) -> Ended:
        done = 0
        while self._moves.get(timeout=30):
            done += 1
            report(done)
            self._reported.put(done)
        return Ended(TaskState.FINISHED, "PACHA 1.1")

    def move(self) -> None:
        """Let the copy report one more byte, and wait until it has."""
        self._moves.put(item=True)
        self._reported.get(timeout=30)

    def end(self) -> None:
        """Let the copy end."""
        self._moves.put(item=False)


def test_two_reads_of_the_list_while_a_download_moves_name_no_list(
    announced: tuple[ShellSetup, _Heard],
) -> None:
    shell, heard = announced
    copy = _ByteByByte()
    parts = shell.releases.parts()
    shell.use_releases(parts)
    downloads = parts.downloads
    downloads.start(shell.work.start(TaskKind.DOWNLOAD, shell.member, 100), copy, "NotDownloaded")
    heard.lists.clear()

    copy.move()
    shell.service.list_background_tasks(shell.member)
    copy.move()
    (listed,) = shell.service.list_background_tasks(shell.member)
    named_by_the_reads = list(heard.lists)
    downloads.deliver()
    copy.end()
    assert downloads.wait(30), "the copy did not end in time"

    # The two bytes wait for the clock's beat, which alone writes them and so names the list.
    assert (named_by_the_reads, listed.units_done) == ([], 0)
    assert heard.lists == [ShellList.BACKGROUND_TASKS]
