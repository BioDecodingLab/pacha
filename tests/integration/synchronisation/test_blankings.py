"""The blanking of records through the exchange, the bus and the real SQLite files.

Every computer runs its whole exchange over one store. The tests of the stations run the real
Field register, and the tests of the answers run the real folder rule and answer copies.
"""

import datetime as dt
import io
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest

from pacha.field_register.rules import generalise_protected
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.files import from_column, to_column
from pacha.shared_kernel.records import RANDOM_VALUE, Record, Verdict
from pacha.synchronisation.blanked_lines import blank_records
from pacha.synchronisation.exchange_store import ArrivalHistory, FileState
from pacha.synchronisation.records import BUNDLE, MISPLACED_COPY_REMOVAL, RECORD_BLANKING
from tests.support.blanked_records import (
    FieldWorld,
    RefusesSome,
    StationWorld,
    copy_of,
    erasure_of,
    exchange,
    held_texts,
    member_in,
    save,
    texts_in,
)
from tests.support.bundles import ReadingStore
from tests.support.exchange_world import (
    SHARED,
    Computer,
    World,
    world_in,
)
from tests.support.plain_copies import contents_in_the_clear

if TYPE_CHECKING:
    from pydantic import JsonValue

_PHONE: Final = "the owner's phone is 555 0101"
_DAY: Final = 24 * 60


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path, ReadingStore()) as world:
        yield world


def _message_sent(world: World, *computers: Computer) -> Record:
    """Send a message beside an answer in one file, and bring it to every computer."""
    writer = computers[0]
    message = writer.record("Message", text=_PHONE)
    save(writer, message, writer.record("Answer", value="Bebe"))
    exchange(world, *computers, writer)
    return message


def _answers_heard(computer: Computer) -> int:
    """Count the times that the computer's modules received an answer."""
    return sum(record.type == "Answer" for record, _ in computer.collector.handled)


def test_an_erased_message_loses_its_text_on_every_computer_and_in_the_store_after_its_act(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    (path,) = texts_in(world, _PHONE)

    writes: list[tuple[str, bytes]] = []
    write = world.store.write_file

    def noted(written: str, content: bytes) -> None:
        writes.append((written, content))
        write(written, content)

    monkeypatch.setattr(world.store, "write_file", noted)

    heard = _answers_heard(nadia)
    history, last = ArrivalHistory(nadia.own), nadia.arrived()[-1].key
    counted = history.count_through(last)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, nadia)

    acts = [number for number, (_, data) in enumerate(writes) if b"MessageErasure" in data]
    copies = [number for number, (written, _) in enumerate(writes) if written == path]
    assert (len(copies), acts[0] < copies[0]) == (1, True)
    assert texts_in(world, _PHONE) == []
    assert [held_texts(each, _PHONE) for each in (nadia, greta)] == [0, 0]
    assert b"Bebe" in world.store.files[path]
    assert [file.state for file in nadia.store.files_in(FileState.REJECTED)] == []
    assert message.identifier not in {item.record.identifier for item in nadia.arrived()}
    # Every module replays the history without the message, so the answer beside it comes again.
    assert _answers_heard(nadia) == heard + 1
    # The count rises at the old checkpoint too, so no record that lands before it hides the change.
    assert history.count_through(last) > counted


def test_a_second_exchange_and_a_restart_blank_nothing_more(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, nadia)
    files, heard = dict(world.store.files), len(nadia.collector.handled)

    exchange(world, nadia, greta)
    nadia.bus.catch_up()

    assert {path: world.store.files[path] for path in files} == files
    assert len(nadia.collector.handled) == heard


def test_a_new_computer_takes_the_blanked_file_and_the_act_whatever_comes_first(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta)

    olga = member_in(world, "olga")
    exchange(world, olga)
    world.advance(2 * _DAY)
    olga.synchronise()

    assert olga.store.files_in(FileState.REJECTED) == []
    assert {item.record.type for item in olga.arrived()} == {"Answer", "MessageErasure"}


def test_a_copy_blanked_without_an_act_waits_a_day_and_is_then_an_edited_one(world: World) -> None:
    nadia = member_in(world, "nadia")
    _message_sent(world, nadia)
    (path,) = texts_in(world, _PHONE)
    world.store.files[path] = blank_records(
        world.store.files[path], lambda record: record.type == "Message"
    )

    exchange(world, nadia)
    olga = member_in(world, "olga")
    exchange(world, olga)
    world.advance(_DAY - 15)
    exchange(world, nadia, olga)
    # No record of the file counts while it waits, and Nadia's computer uploads no original.
    waits = (texts_in(world, _PHONE), olga.arrived(), olga.store.files_in(FileState.REJECTED))
    waiting = [file.path for file in olga.store.files_in(FileState.WAITING_FOR_ACT)]
    world.advance(10)
    # Olga's computer rejects the copy, Nadia's uploads the whole file, and Olga's takes it.
    exchange(world, olga, nadia, olga)

    assert (waits, waiting) == (([], [], []), [path])
    assert len(texts_in(world, _PHONE)) == 1
    assert path not in texts_in(world, _PHONE)
    for computer in (nadia, olga):
        (rejected,) = computer.store.files_in(FileState.REJECTED)
        assert (rejected.path, "no act of a coordinator" in (rejected.reason or "")) == (path, True)
    assert held_texts(olga, _PHONE) == 2


def test_a_line_changed_in_any_other_way_makes_the_copy_an_edited_one_at_once(world: World) -> None:
    nadia = member_in(world, "nadia")
    _message_sent(world, nadia)
    (path,) = texts_in(world, _PHONE)
    world.store.files[path] = world.store.files[path].replace(b"Bebe", b"Come")

    olga = member_in(world, "olga")
    exchange(world, olga)

    assert [file.path for file in olga.store.files_in(FileState.REJECTED)] == [path]
    assert olga.arrived() == []


def test_a_whole_copy_counts_at_once_beside_one_that_waits_for_its_act(
    world: World,
) -> None:
    nadia = member_in(world, "nadia")
    message = _message_sent(world, nadia)
    (path,) = texts_in(world, _PHONE)
    whole = world.store.files[path]
    world.store.files[path] = blank_records(whole, lambda record: record.type == "Message")
    olga = member_in(world, "olga")
    exchange(world, olga)
    world.store.files[path.replace("-0001", "-0001-restored")] = whole

    exchange(world, olga)

    assert message.identifier in {item.record.identifier for item in olga.arrived()}


def test_a_whole_copy_put_back_in_place_leaves_at_a_coordinators_exchange_alone(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    (path,) = texts_in(world, _PHONE)
    whole = world.store.files[path]
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, nadia)
    world.store.files[path] = whole

    exchange(world, nadia)
    after_nadia = (texts_in(world, _PHONE), held_texts(nadia, _PHONE))
    exchange(world, greta)

    assert after_nadia == ([path], 0)
    assert texts_in(world, _PHONE) == []


def test_a_whole_copy_put_back_under_another_name_leaves_and_the_coordinators_hear_of_it(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    (path,) = texts_in(world, _PHONE)
    whole = world.store.files[path]
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, nadia)
    copy = path.replace("-0001", "-0001-restored")
    world.store.files[copy] = whole

    exchange(world, nadia)
    after_nadia = texts_in(world, _PHONE)
    exchange(world, greta)
    after_greta = sorted({copy, path} & world.store.files.keys())
    exchange(world, greta)

    assert (after_nadia, after_greta) == ([copy], [path])
    removals = [
        item.record.body for item in greta.arrived() if item.record.type == MISPLACED_COPY_REMOVAL
    ]
    assert removals == [
        {
            "computer_key": nadia.key,
            "folder": SHARED.folder,
            "number": 1,
            "found_in": FolderKind.SHARED_FOLDER.value,
        }
    ]
    assert greta.store.files_in(FileState.REJECTED) == []


def test_an_act_that_arrives_after_the_day_brings_the_rejected_file_back(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    before = set(world.store.files)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta)
    late = {path: world.store.files.pop(path) for path in set(world.store.files) - before}
    olga = member_in(world, "olga")
    exchange(world, olga)
    world.advance(_DAY)
    exchange(world, olga)
    rejected = len(olga.store.files_in(FileState.REJECTED))

    world.store.files.update(late)
    exchange(world, olga, olga)

    assert rejected == 1
    assert olga.store.files_in(FileState.REJECTED) == []
    assert "Answer" in {item.record.type for item in olga.arrived()}


def test_a_lost_file_comes_back_without_the_text_that_an_act_took(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    (path,) = texts_in(world, _PHONE)
    whole = world.store.files[path]
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    del world.store.files[path]

    exchange(world, nadia, nadia)
    uploads = [data for data in world.store.files.values() if b"Bebe" in data]
    # Someone puts the whole copy back beside the blanked one (UC-10 E17.3).
    restored = path.replace("-0001", "-0001-restored")
    world.store.files[restored] = whole
    exchange(world, greta, greta)

    assert [_PHONE.encode() in data for data in uploads] == [False]
    assert restored not in world.store.files
    assert texts_in(world, _PHONE) == []


def test_an_exchange_cut_between_the_kept_file_and_its_rows_finishes_at_the_next_one(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta)

    def cut(*_: object) -> None:
        message = "the power went"
        raise RuntimeError(message)

    with monkeypatch.context() as patch:
        patch.setattr("pacha.synchronisation.exchange_store._forget_body", cut)
        world.advance()
        with pytest.raises(RuntimeError):
            nadia.synchronise()
    cut_short, heard = held_texts(nadia, _PHONE), _answers_heard(nadia)
    exchange(world, nadia)

    assert cut_short == 1
    # Nothing new arrived, and the modules still hear the history again without the message.
    assert _answers_heard(nadia) > heard
    assert held_texts(nadia, _PHONE) == 0
    assert message.identifier not in {item.record.identifier for item in nadia.arrived()}


def test_a_bundled_week_is_packed_again_without_the_text_and_the_old_bundle_leaves(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    world.advance(8 * _DAY)
    exchange(world, greta, greta)
    (old,) = [path for path in world.store.files if path.endswith(".zip")]
    (first,) = [item.record for item in greta.arrived() if item.record.type == BUNDLE]

    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    both = [path for path in world.store.files if path.endswith(".zip")]
    exchange(world, greta, greta)

    assert len(both) == 2
    (new,) = [path for path in world.store.files if path.endswith(".zip")]
    assert new != old
    records = [item.record for item in greta.arrived() if item.record.type == BUNDLE]
    assert [record.superseded_record for record in records] == [None, first.identifier]
    olga = member_in(world, "olga")
    exchange(world, olga)
    delivered = olga.own.connection.execute("SELECT DISTINCT record FROM bundled_file").fetchall()
    assert delivered == [(str(records[1].identifier),)]
    assert olga.store.files_in(FileState.REJECTED) == []
    assert held_texts(olga, _PHONE) == 0


def test_of_two_weeks_packed_again_by_two_coordinators_the_earlier_record_counts(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    ilse = member_in(world, "ilse", coordinator=True)
    message = _message_sent(world, nadia, greta, ilse)
    world.advance(8 * _DAY)
    exchange(world, greta, greta, ilse)
    save(greta, erasure_of(greta, message))

    # Each computer packs the week after the act, and neither has read the other's record yet.
    exchange(world, greta, ilse, greta, ilse, greta)

    judged = [
        (item.record.key, item.record.verdict is Verdict.COUNTS)
        for item in greta.arrived()
        if item.record.type == BUNDLE
    ]
    assert judged == [(greta.key, True), (greta.key, True), (ilse.key, False)]


def _bundles_with(world: World, text: str) -> list[str]:
    """List the bundles of the store that hold a file with a text."""
    return [
        path
        for path, data in world.store.files.items()
        if path.endswith(".zip")
        for bundle in (zipfile.ZipFile(io.BytesIO(data)),)
        if any(text.encode() in bundle.read(name) for name in bundle.namelist())
    ]


def test_the_unused_bundle_of_a_second_coordinator_leaves_with_the_text_that_it_holds(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    ilse = member_in(world, "ilse", coordinator=True)
    message = _message_sent(world, nadia, greta, ilse)
    world.advance(8 * _DAY)
    # Each coordinator's computer packs the week before it reads the other's record.
    exchange(world, greta, ilse, greta, ilse)
    packed = _bundles_with(world, _PHONE)

    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, greta)

    assert len(packed) == 2
    assert _bundles_with(world, _PHONE) == []
    (kept,) = [path for path in world.store.files if path.endswith(".zip")]
    assert greta.key[:16] in kept


def test_a_record_that_names_the_counting_bundle_takes_no_bundle_out_of_the_store(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    save(greta, erasure_of(greta, message))
    world.advance(8 * _DAY)
    exchange(world, greta, greta)
    (bundle,) = [path for path in world.store.files if path.endswith(".zip")]
    (body,) = [item.record.body for item in greta.arrived() if item.record.type == BUNDLE]
    files = body["files"]
    assert isinstance(files, list)
    forged: dict[str, JsonValue] = {
        **body,
        "files": [{**file, "blanked": 0} for file in files if isinstance(file, dict)],
    }

    save(nadia, nadia.record(BUNDLE, **forged))
    exchange(world, nadia, greta, greta)

    assert [file.get("blanked") for file in files if isinstance(file, dict)] == [1]
    assert bundle in world.store.files


# The answers of a restricted field ----------------------------------------------------------


@pytest.fixture(name="fields")
def _fields(world: World) -> FieldWorld:
    return FieldWorld(world)


def _values(computer: Computer) -> list[object]:
    return [
        item.record.body["value"]
        for item in computer.arrived()
        if item.record.type == "Answer" and "value" in item.record.body
    ]


def test_a_restricted_answer_leaves_the_shared_folder_and_the_coordinators_keep_it(
    world: World, fields: FieldWorld
) -> None:
    nadia = fields.computer("nadia")
    greta, lena = (fields.computer(name, coordinator=True) for name in ("greta", "lena"))
    answer = fields.answer(nadia, "a den under the bridge")
    exchange(world, nadia, greta, lena, nadia)

    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta, nadia, lena)

    # The coordinators' copy of the answer is the one text left in the store.
    left = texts_in(world, "a den under")
    assert {path.split("/", maxsplit=1)[0] for path in left} == {"coordinators"}
    assert held_texts(nadia, "a den under the bridge") == 0
    assert _values(nadia) == []
    assert _values(greta) == _values(lena) == ["a den under the bridge"]


def test_a_coordinator_keeps_an_answer_until_its_copy_is_in_the_coordinators_folder(
    world: World, fields: FieldWorld
) -> None:
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    answer = fields.answer(nadia, "a den under the bridge")
    exchange(world, nadia, lena)
    # Greta's computer never received the answer, so her restriction leaves without its copy.
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta)
    shared = texts_in(world, "a den under the bridge")
    exchange(world, lena)
    kept = _values(lena)
    exchange(world, lena, lena, greta, lena, greta)

    assert kept == ["a den under the bridge"]
    assert len(shared) == 1
    assert not set(shared) & set(texts_in(world, "a den under the bridge"))
    assert _values(lena) == _values(greta) == ["a den under the bridge"]


def test_an_answer_that_waits_for_its_copy_never_goes_back_to_the_shared_folder(
    world: World, fields: FieldWorld
) -> None:
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    answer = fields.answer(nadia, "a den under the bridge")
    exchange(world, nadia, lena)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta)
    (shared,) = texts_in(world, "a den under the bridge")
    # The store loses the file while Lena's computer still keeps the answer for its copy.
    del world.store.files[shared]

    exchange(world, lena)
    kept = _values(lena)

    folder = shared.split("/", maxsplit=1)[0]
    assert kept == ["a den under the bridge"]
    assert [p for p in texts_in(world, "a den under the bridge") if p.startswith(folder)] == []
    assert any(str(answer.identifier).encode() in data for data in world.store.files.values())


def test_a_blanked_copy_with_an_earlier_stamp_takes_no_answer_that_waits_for_its_copy(
    world: World, fields: FieldWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    answer = fields.answer(nadia, "a den under the bridge")
    exchange(world, nadia, lena)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta)
    # No notary answers, so Lena's copy of the answer counts for no computer yet.
    world.silence_notaries()
    exchange(world, lena)
    shared = texts_in(world, "a den under the bridge")[0]
    blanked = blank_records(world.store.files[shared], lambda record: record.type == "Answer")
    world.store.files[shared.replace("-0001", "-0001-restored")] = blanked
    monkeypatch.setattr("pacha.synchronisation.incoming._earlier", lambda *_: True)

    kept = held_texts(lena, "a den under the bridge")

    exchange(world, lena)

    assert held_texts(lena, "a den under the bridge") == kept
    assert _values(lena) == ["a den under the bridge"]


def test_a_field_restricted_and_opened_twice_gives_its_answer_back_twice(
    world: World, fields: FieldWorld
) -> None:
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, "a den under the bridge")
    exchange(world, nadia, greta)
    seen: list[list[object]] = []

    for acts in ([fields.blanking(greta, answer)], []):
        fields.restrict(greta, *acts)
        exchange(world, *[greta] * 4, nadia, nadia)
        seen.append(_values(nadia))
        fields.lift(greta)
        exchange(world, *[greta] * 4, nadia, nadia)
        seen.append(_values(nadia))

    assert seen == [[], ["a den under the bridge"]] * 2


def test_an_annotators_blanking_takes_no_answer_away(world: World, fields: FieldWorld) -> None:
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, "a den under the bridge")
    exchange(world, nadia, greta)
    save(nadia, fields.blanking(nadia, answer))
    fields.restrict(greta)
    exchange(world, greta, nadia, nadia, greta, greta)

    assert held_texts(nadia, "a den under the bridge") == 2


def test_a_field_opened_again_gives_every_member_the_blanked_answer_back(
    world: World, fields: FieldWorld
) -> None:
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, "a den under the bridge")
    exchange(world, nadia, greta)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta, nadia)
    restricted = _values(nadia)

    fields.lift(greta)
    exchange(world, greta, greta, greta, nadia, nadia)
    lifted = _values(nadia)
    fields.restrict(greta)
    exchange(world, greta, greta, greta, greta, nadia, nadia)

    assert (restricted, lifted) == ([], ["a den under the bridge"])
    assert _values(nadia) == []
    assert held_texts(nadia, "a den under the bridge") == 0
    assert _values(greta) == ["a den under the bridge"]


# The position of a protected station --------------------------------------------------------


def test_one_act_blanks_a_protected_stations_fine_position_and_a_later_exchange_signs_no_second(
    world: World,
) -> None:
    with StationWorld.open(world) as stations:
        nadia = stations.computer("nadia")
        greta = stations.computer("greta", coordinator=True)
        fine = stations.fine_position()
        save(nadia, *stations.placed())
        exchange(world, nadia, greta)
        ordinary = stations.position_on(nadia)
        save(nadia, stations.sighting())
        exchange(world, nadia, nadia)
        unsigned = texts_in(world, RECORD_BLANKING)

        exchange(world, greta, greta, greta, nadia, nadia)

        assert (ordinary, unsigned) == ((fine, False), [])
        assert texts_in(world, fine) == []
        assert [held_texts(each, fine) for each in (nadia, greta)] == [0, 0]
        coarse, protected = stations.position_on(nadia)
        assert (coarse != fine, protected) == (True, True)
        assert stations.position_on(greta) == (coarse, True)
        acts = [item.record for item in nadia.arrived() if item.record.type == RECORD_BLANKING]
        assert len(acts) == 1


def test_the_act_takes_the_fine_position_of_a_station_record_that_counts_for_nothing(
    world: World,
) -> None:
    check = RefusesSome()
    world.acts = check
    with StationWorld.open(world) as stations:
        nadia = stations.computer("nadia")
        greta = stations.computer("greta", coordinator=True)
        fine = stations.fine_position()
        placed = stations.placed()
        (body,) = [
            record.body
            for record in placed
            if record.type == "Station" and record.body["id"] == str(stations.station)
        ]
        elsewhere = str(to_column(Position(latitude=11.12, longitude=21.34)))
        late = nadia.record("Station", **{**body, "generalised_position": elsewhere})
        check.refused.add(late.identifier)
        save(nadia, *placed)
        exchange(world, nadia)
        save(nadia, late, stations.sighting())
        exchange(world, nadia)
        before = [len(texts_in(world, position)) for position in (fine, elsewhere)]

        exchange(world, greta, greta, greta, nadia)

        assert before == [1, 1]
        assert texts_in(world, fine) + texts_in(world, elsewhere) == []
        assert [held_texts(nadia, position) for position in (fine, elsewhere)] == [0, 0]
        # The new record at about 11 km comes from the one that counts.
        kept = from_column(Position, fine)
        assert isinstance(kept, Position)
        assert stations.position_on(greta) == (to_column(generalise_protected(kept)), True)


def test_an_act_on_a_station_that_still_waits_for_its_stamps_is_signed_once(world: World) -> None:
    with StationWorld.open(world) as stations:
        nadia = stations.computer("nadia")
        greta = stations.computer("greta", coordinator=True)
        save(nadia, *stations.placed())
        exchange(world, nadia, greta)
        save(nadia, stations.sighting())
        exchange(world, nadia, nadia)
        world.silence_notaries()
        exchange(world, greta, greta)
        world.silence_notaries(silent=False)

        exchange(world, greta, greta, nadia)

        acts = [item.record for item in nadia.arrived() if item.record.type == RECORD_BLANKING]
        assert len(acts) == 1


def test_a_backup_made_before_the_act_keeps_the_text(world: World, tmp_path: Path) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = _message_sent(world, nadia, greta)
    backup = copy_of(nadia.folder, tmp_path / "backup")
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, nadia)

    kept = [
        path
        for path, content in contents_in_the_clear(backup).items()
        if _PHONE.encode() in content
    ]

    assert kept
    assert held_texts(nadia, _PHONE) == 0


def test_each_answer_message_and_station_carries_a_random_value_of_its_own(world: World) -> None:
    nadia = member_in(world, "nadia")

    values = [
        str(nadia.record(kind, text=_PHONE).body[RANDOM_VALUE])
        for kind in ("Answer", "Message", "Station", "Answer")
    ]

    assert len(set(values)) == 4
    assert {len(bytes.fromhex(value)) for value in values} == {16}
    assert RANDOM_VALUE not in nadia.record("Card", text=_PHONE).body


def test_the_trusted_day_counts_from_the_first_sight_of_a_copy(world: World) -> None:
    nadia = member_in(world, "nadia")
    first = world.clock.now()

    seen = nadia.store.first_seen_blanked("shared/a.jsonl", first)
    later = nadia.store.first_seen_blanked("shared/a.jsonl", first + dt.timedelta(hours=5))

    assert (seen, later) == (first, first)
