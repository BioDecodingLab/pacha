"""How a blanking reaches every computer while the store keeps only its reserve (rule BL10; D-891).

The reserve takes a whole act of privacy: the records that blank, the records that they need to
count on another computer, and the notaries' stamps of their files (UC-10 E3.1, UC-43 E8.3).
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import FieldReaders
from pacha.synchronisation.records import FILE_STAMPS
from tests.support.blanked_records import (
    FIELD,
    FieldModule,
    FieldWorld,
    StationWorld,
    erasure_of,
    exchange,
    held_texts,
    save,
    texts_in,
)
from tests.support.bundles import ReadingStore
from tests.support.exchange_world import Computer, RoomWatchParts, World, world_in
from tests.support.store_room import RESERVE_LEFT, ROOMY, FakeRoom, KeptNotices

_DEN: Final = "a den under the bridge"
_PLAIN: Final = "an answer that takes no text"


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path, ReadingStore()) as world:
        yield world


def _kinds_waiting(computer: Computer) -> list[str]:
    return [record.type for record in computer.waiting()]


def test_a_restriction_takes_the_text_from_a_members_computer_and_from_the_shared_folder(
    world: World,
) -> None:
    fields, module, room = FieldWorld(world), FieldModule(), FakeRoom(ROOMY)
    watch = RoomWatchParts(room, KeptNotices())
    nadia = fields.computer("nadia", rows=module.rows, room=watch)
    module.join(world, nadia)
    greta = fields.computer("greta", coordinator=True, room=watch)
    answer = fields.answer(nadia, _DEN)
    exchange(world, nadia, greta)
    room.reading = RESERVE_LEFT
    setting = greta.record("FieldConsensusSetting", field=answer.body["field"])
    fields.restrict(greta, setting, fields.blanking(greta, answer))
    save(greta, greta.record("Answer", value=_PLAIN))

    exchange(world, *[greta, nadia] * 5)

    assert (texts_in(world, _DEN)[1:], held_texts(nadia, _DEN)) == ([], 0)
    assert module.rows.readers[FIELD] is FieldReaders.COORDINATORS_ONLY
    # The answer that takes no text waits for room, and the setting went up with the restriction.
    assert _kinds_waiting(greta) == ["Answer"]


@pytest.mark.parametrize(
    ("silent", "takes_a_text"),
    [(2, True), (1, True), (2, False)],
    ids=["an erasure without stamps", "an erasure with one stamp", "an answer without stamps"],
)
def test_the_stamps_of_a_file_use_the_reserve_only_when_the_file_does(
    world: World, *, silent: int, takes_a_text: bool
) -> None:
    room = FakeRoom(ROOMY)
    greta = world.computer("greta", room=RoomWatchParts(room))
    message = greta.record("Message", text=_DEN)
    act = erasure_of(greta, message) if takes_a_text else greta.record("Answer", value=1)
    save(greta, act)
    for notary in world.notaries[:silent]:
        notary.silent = True
    exchange(world, greta)
    room.reading = RESERVE_LEFT
    world.silence_notaries(silent=False)
    exchange(world, greta)
    # The file that carries the stamps goes up without its own, so a second one carries those.
    world.silence_notaries()
    exchange(world, greta)
    world.silence_notaries(silent=False)

    exchange(world, *[greta] * 4)

    assert (FILE_STAMPS in _kinds_waiting(greta)) is not takes_a_text
    assert bool(texts_in(world, FILE_STAMPS)) is takes_a_text


def test_the_new_position_of_a_protected_station_goes_up_with_the_act_that_blanks_the_old_one(
    world: World,
) -> None:
    room = FakeRoom(ROOMY)
    watch = RoomWatchParts(room, KeptNotices())
    with StationWorld.open(world) as stations:
        nadia = stations.computer("nadia", room=watch)
        greta = stations.computer("greta", coordinator=True, room=watch)
        save(nadia, *stations.placed())
        exchange(world, nadia, greta)
        save(nadia, stations.sighting())
        exchange(world, nadia)
        room.reading = RESERVE_LEFT

        exchange(world, *[greta, nadia] * 4)

        assert texts_in(world, stations.fine_position()) == []
        position, protected = stations.position_on(nadia)
        assert (position == stations.fine_position(), protected) == (False, True)
