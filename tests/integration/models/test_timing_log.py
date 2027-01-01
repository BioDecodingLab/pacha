"""The comparison's times, read from the Desktop shell's real file through its view (D-1059).

The shell's own handler writes the rows from ModelTiming records, and the models' adapter reads
them back, as the running core does (UC-26 E4).
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, cast

from pacha.desktop_shell.reactions import ModelTimingLog
from pacha.desktop_shell.tables import open_own_file
from pacha.models.timing_log import ShellTimingLog
from pacha.shared_kernel.identifiers import ComputerKeyId, ModelId, PersonId
from pacha.shared_kernel.records import make_record
from tests.support.bus import arrival
from tests.support.clock import FakeClock

if TYPE_CHECKING:
    from pacha.desktop_shell.audience import NoticeAudience

_HERE = ComputerKeyId("a" * 64)
_ELSEWHERE = ComputerKeyId("b" * 64)
_EXPERT = PersonId(uuid.uuid4())


def test_only_this_computers_latest_timing_of_each_model_is_read(tmp_path: Path) -> None:
    clock = FakeClock()
    fast, slow, unasked = (ModelId(uuid.uuid4()) for _ in range(3))
    with open_own_file(tmp_path) as own:
        log = ModelTimingLog(own, cast("NoticeAudience", None))  # The log tells no one.
        timings = [
            (fast, _HERE, 30.0),
            (fast, _HERE, 32.0),
            (slow, _ELSEWHERE, 47.0),
            (unasked, _HERE, 61.0),
        ]
        for number, (model, computer, minutes) in enumerate(timings):
            clock.advance(dt.timedelta(minutes=1))
            record = make_record(
                clock,
                record_type="ModelTiming",
                version=1,
                author=_EXPERT,
                key=computer,
                body={"model": str(model), "minutes_per_1000_media": minutes},
            )
            arrived = arrival(record, number)
            with own.transaction():
                log.handle(arrived.record, arrived.key)

        read = ShellTimingLog.in_folder(tmp_path, _HERE).minutes_per_1000({fast, slow})

    assert read == {fast: dt.timedelta(minutes=32)}


def test_a_folder_without_the_shells_file_has_no_timing(tmp_path: Path) -> None:
    log = ShellTimingLog.in_folder(tmp_path, _HERE)

    assert log.minutes_per_1000({ModelId(uuid.uuid4())}) == {}
