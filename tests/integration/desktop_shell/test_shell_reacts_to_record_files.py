"""The shell's subscriber over its real file, fed with records read back from a record file.

A refused record becomes one notice for its author, and a replay after a late record keeps every
change that a person's command made: a notice read, a task cancelled (D-370; the planner's ruling
of 18 November 2026 under D-1114).
"""

from pathlib import Path

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import NoticeKind, TaskState
from pacha.shared_kernel.record_files import write_record_file
from pacha.shared_kernel.records import Record, Verdict, decode_record, encode_record
from tests.support.bus import History, Waiting, arrival
from tests.support.desktop_shell import shell_in
from tests.support.record_check import first_line_for
from tests.support.records import sample_record, signer_for_test


def _through_a_record_file(records: list[Record]) -> list[Record]:
    """Write the records into a signed record file and read each line back."""
    signer = signer_for_test()
    written = write_record_file(
        first_line_for(signer, 1, None), [encode_record(record) for record in records], signer
    )
    lines = written.content.splitlines()[1:-1]
    return [decode_record(line) for line in lines]


def test_a_replay_rebuilds_the_notices_and_keeps_what_people_changed(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        mine = [
            sample_record(record_type=kind, number=number).model_copy(
                update={"author": shell.member}
            )
            for number, kind in enumerate(("Answer", "Card", "Sequence", "Unknown"))
        ]
        answer, card, sequence, unknown = _through_a_record_file(mine)
        history = History()
        history.land(
            arrival(answer, 2, Verdict.NOT_COUNTED),
            arrival(sequence, 6),
            arrival(unknown, 7, Verdict.NOT_COUNTED),
        )
        bus = RecordBus(history, Waiting(history, [card]))
        bus.subscribe(DesktopShellSubscriber(shell.own).subscriber)
        bus.catch_up()
        bus.catch_up()
        notices = shell.own.connection.execute(
            "SELECT notice, kind FROM notice ORDER BY raised_at"
        ).fetchall()
        # A record of a type that no version writes tells its author too (UC-10 E23.1).
        assert [kind for _, kind in notices] == [NoticeKind.RECORD_NOT_COUNTED.value] * 2
        progress = shell.start(units=10)
        shell.later()
        shell.service.cancel_task(shell.member, progress.task)
        shell.service.mark_notices_read(shell.member, {notices[0][0]})

        history.land(arrival(card, 4, Verdict.NOT_COUNTED))
        bus.catch_up()

        rows = shell.own.connection.execute("SELECT notice FROM notice ORDER BY raised_at")
        rebuilt = [notice for (notice,) in rows]
        read = shell.own.connection.execute("SELECT notice FROM notice_read").fetchall()
        assert len(rebuilt) == 3
        assert rebuilt[0] == notices[0][0]
        assert read == [(notices[0][0],)]
        assert shell.task(progress.task).state is TaskState.STOPPING
