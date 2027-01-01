"""The exchange log tells Annotation which exchange brought a record (UC-10 main.2, D-1114).

Each test runs whole exchanges over a fake cloud store and real SQLite files, then asks the
kernel's read-only view, as Annotation does when it notes the fields that an exchange changed
(D-1057). Nadia is an annotator, and Greta and Lena are coordinators; all three are invented.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.records import Record, encode_record
from pacha.shared_kernel.views import ExchangeLog, ExchangeLogView, OwnerFile
from pacha.synchronisation.exchange_reports import ExchangeReads
from pacha.synchronisation.exchange_store import FileState, ReadRecord
from tests.support.blanked_records import FieldWorld, copy_record_of, exchange, files_in, save
from tests.support.exchange_world import Computer, World, world_in


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path) as world:
        yield world


def _that_brought(record: Record, *, to: Computer) -> ExchangeLog | None:
    view = ExchangeLogView(OwnerFile.of(to.folder, Module.SYNCHRONISATION))
    return view.that_brought(record.identifier)


def _last_exchange(computer: Computer) -> ExchangeLog:
    last = ExchangeReads(computer.own.connection).last_completed()
    assert last is not None
    return ExchangeLog(identifier=last.identifier, started_at=last.started_at)


def test_a_record_names_the_exchange_that_brought_it_to_each_computer(world: World) -> None:
    fields = FieldWorld(world)
    nadia, lena = fields.computer("nadia"), fields.computer("lena", coordinator=True)
    exchange(world, nadia, lena)
    answer = fields.answer(nadia, "Bebe")
    unsent = fields.answer(lena, "Come")

    exchange(world, nadia)
    sent_in = _last_exchange(nadia)
    exchange(world, nadia)
    before_it_came = _that_brought(answer, to=lena)
    exchange(world, lena)
    received_in = _last_exchange(lena)
    exchange(world, lena)

    # Each computer ran a later exchange, which brought nothing and takes no record over.
    assert _that_brought(answer, to=nadia) == sent_in
    assert before_it_came is None
    assert _that_brought(answer, to=lena) == received_in
    assert _that_brought(unsent, to=nadia) is None


def test_an_answer_that_a_copy_brought_keeps_the_exchange_of_the_copy(world: World) -> None:
    fields = FieldWorld(world)
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    answer = fields.answer(nadia, "Bebe")
    save(greta, copy_record_of(greta, answer))

    exchange(world, greta, lena)
    copied_in = _last_exchange(lena)
    by_the_copy = _that_brought(answer, to=lena)
    exchange(world, nadia, lena)

    # The answer counts from the copy, so its own file changes no field when it comes (UC-43 V7.4).
    assert len(files_in(lena, FileState.ACCEPTED)) == 2
    assert by_the_copy == copied_in
    assert _that_brought(answer, to=lena) == copied_in


def test_a_file_accepted_again_stays_with_the_exchange_that_brought_it_first(
    world: World,
) -> None:
    fields = FieldWorld(world)
    nadia, lena = fields.computer("nadia"), fields.computer("lena", coordinator=True)
    answer = fields.answer(nadia, "Bebe")
    exchange(world, nadia, lena)
    brought_in = _last_exchange(lena)
    exchange(world, lena)

    # A copy of the file that stood at another path takes the first one's place (D-601).
    (file,) = lena.store.files_in(FileState.ACCEPTED)
    assert file.arrived_at is not None
    lena.store.settle(file, [ReadRecord.read(encode_record(answer))], file.arrived_at)

    assert _last_exchange(lena) != brought_in
    assert _that_brought(answer, to=lena) == brought_in
