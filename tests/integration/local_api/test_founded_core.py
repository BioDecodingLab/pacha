"""A test that reads a founded core's files reads what a call of the window would read.

An act's answer comes in the middle of its exchange, and the exchange goes on to write the files of
the modules. ``FoundedCore.rows`` therefore waits for the end of the exchange, and
``FoundedCore.waiting`` counts the outbox as the answer left it (rule 18 of docs/testing.md).
"""

import threading
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.records import RowHandler
from pacha.local_api.core_thread import CoreThread
from pacha.local_api.operations import Operation, OperationInput
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import ArrivalKey
from tests.support.founded_core import MINUTE, camera_change, founded_core

_COMMENT: Final = "Sin rayas"
# Only a fault of the test takes this long, since each wait ends at an event of the other thread.
_PATIENCE_S: Final = 60


def test_a_read_of_rows_waits_for_the_rest_of_the_exchange_and_a_count_of_the_outbox_does_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    midway, go_on = threading.Event(), threading.Event()
    handings: list[Record] = []
    handle, run = RowHandler.handle, CoreThread.run

    def stop_at_the_second_handing(
        self: RowHandler, record: Record, arrival: ArrivalKey | None
    ) -> None:
        # The act hands her change once. The exchange hands the camera's creation again and then
        # the change, so at this point the file holds the camera without her comment.
        if record.body.get("comment") == _COMMENT:
            handings.append(record)
            if len(handings) == 2:
                midway.set()
                go_on.wait(_PATIENCE_S)
        handle(self, record, arrival)

    async def let_the_exchange_go_on(
        self: CoreThread, operation: Operation, checked: OperationInput
    ) -> object:
        # A call made now runs only once the exchange has ended, so the exchange may go on.
        if midway.is_set():
            go_on.set()
        return await run(self, operation, checked)

    monkeypatch.setattr(RowHandler, "handle", stop_at_the_second_handing)
    monkeypatch.setattr(CoreThread, "run", let_the_exchange_go_on)
    with founded_core(tmp_path, monkeypatch) as founded:
        change = camera_change(founded)
        founded.core.tick()
        # Two acts of one instant have no order but that of their random identifiers.
        founded.world.clock.advance(MINUTE)
        answer = change(founded, _COMMENT)
        stopped = midway.wait(_PATIENCE_S)

        founded.waiting()
        counted_midway = not go_on.is_set()
        shown = founded.rows(Module.FIELD_REGISTER, "SELECT comment FROM camera")
        go_on.set()

    assert answer.status_code == 204, answer.text
    assert stopped is True
    assert counted_midway is True
    assert shown == [(_COMMENT,)]
