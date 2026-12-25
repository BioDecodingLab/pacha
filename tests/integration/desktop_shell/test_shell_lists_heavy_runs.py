"""The shell's subscriber over its real file lists the runs of Models and datasets through the bus.

Records read back from a signed record file reach the shell through the bus of the shared kernel.
A run shows while its record waits, a restart resumes from the checkpoint and lists nothing twice,
and a replay after a late record keeps the epochs that Models and datasets reported, the person's
dismissal and the pack's download (C52 of D-1079, D-1091; D-1059, D-1096).
"""

from pathlib import Path

from pacha.desktop_shell import store
from pacha.desktop_shell.runs import PACK_DOWNLOAD, RunParts, task_of_run
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.files import OwnFile, database_digest
from pacha.shared_kernel.record_files import write_record_file
from pacha.shared_kernel.records import Record, decode_record, encode_record
from tests.support.bus import History, Waiting, arrival
from tests.support.desktop_shell import shell_in
from tests.support.heavy_runs import HERE, RUN, RUN_TWO, FakePack, run_record
from tests.support.record_check import first_line_for
from tests.support.records import OneKey, signer_for_test


def _through_a_record_file(records: list[Record]) -> list[Record]:
    """Write the records into a signed record file and read each line back."""
    signer = signer_for_test()
    written = write_record_file(
        first_line_for(signer, 1, None), [encode_record(record) for record in records], signer
    )
    return [decode_record(line) for line in written.content.splitlines()[1:-1]]


def _subscribe(bus: RecordBus, own: OwnFile, pack: FakePack) -> DesktopShellSubscriber:
    subscriber = DesktopShellSubscriber(
        own, runs=RunParts(this_computer=OneKey(HERE), training_pack=pack)
    )
    bus.subscribe(subscriber.subscriber)
    return subscriber


def test_a_run_shows_while_it_waits_and_a_restart_lists_nothing_twice(tmp_path: Path) -> None:
    started, finished = _through_a_record_file(
        [
            run_record("TrainingRun", "Queued", 1, units_total=40),
            run_record("TrainingRun", "Finished", 30),
        ]
    )
    pack = FakePack(tmp_path)
    history = History()
    waiting = Waiting(history, [started])
    with shell_in(tmp_path) as shell:
        bus = RecordBus(history, waiting)
        _subscribe(bus, shell.own, pack)
        bus.hand_on_waiting([started])
        waited = store.find_task(shell.own.connection, task_of_run(RUN))
        history.land(arrival(started, 2))
        bus.catch_up()
        before = database_digest(shell.own.connection)

    with shell_in(tmp_path) as shell:
        bus = RecordBus(history, waiting)
        resumed = _subscribe(bus, shell.own, pack)
        bus.catch_up()
        unchanged = database_digest(shell.own.connection)
        history.land(arrival(finished, 31))
        bus.catch_up()

        assert waited is not None
        assert waited.state is TaskState.QUEUED
        assert unchanged == before
        assert resumed.checkpoint == arrival(finished, 31).key
        assert shell.task(task_of_run(RUN)).state is TaskState.FINISHED
        assert shell.task(PACK_DOWNLOAD).state is TaskState.RUNNING


def test_a_replay_keeps_the_reported_epochs_the_dismissal_and_the_download(
    tmp_path: Path,
) -> None:
    pack = FakePack(tmp_path)
    history = History()
    with shell_in(tmp_path) as shell:
        member = shell.member
        running, stopped, late = _through_a_record_file(
            [
                run_record("TrainingRun", "Running", 1, author=member, units_total=40),
                run_record("TrainingRun", "Interrupted", 20, author=member, stop_reason="crash"),
                run_record("Evaluation", "Running", 0, run=RUN_TWO, author=member),
            ]
        )
        bus = RecordBus(history, Waiting(history))
        _subscribe(bus, shell.own, pack)
        history.land(arrival(running, 5))
        bus.catch_up()
        shell.work.resume(task_of_run(RUN)).advance(9)
        history.land(arrival(stopped, 25))
        bus.catch_up()
        shell.later(30)
        shell.service.dismiss_task(member, task_of_run(RUN))

        history.land(arrival(late, 3))
        bus.catch_up()

        run = shell.task(task_of_run(RUN))
        assert (run.state, run.progress.units_done) == (TaskState.CANCELLED, 9)
        assert shell.task(task_of_run(RUN_TWO)).state is TaskState.RUNNING
        assert shell.task(PACK_DOWNLOAD).state is TaskState.RUNNING
