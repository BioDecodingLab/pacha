"""Which act takes which body, and which answer keeps its body (rules BL2 to BL4 and BL7, D-987).

Every computer runs its whole exchange over one store, as in ``test_blankings``.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest

from pacha.field_register.rules import generalise_protected
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.enumerations import FolderKind, Role
from pacha.shared_kernel.files import from_column, to_column
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.services import RecordOutbox
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.file_parts import record_lines_of, with_stamps
from pacha.synchronisation.ports import CloudStoreError
from pacha.synchronisation.records import RECORD_BLANKING, STATION
from pacha.synchronisation.repairs import StoreRepair
from tests.support.blanked_records import (
    FIELD,
    GRETA,
    OPEN_FIELD,
    SHARED_WITH_ALL,
    FieldModule,
    FieldWorld,
    RefusesSome,
    RolesHere,
    StationWorld,
    blank_in_store,
    blanked_lines,
    copy_record_of,
    erasure_of,
    exchange,
    held_texts,
    save,
    sent,
    texts_in,
)
from tests.support.bundles import ReadingStore
from tests.support.exchange_world import PERSON, Computer, World, world_in
from tests.support.moved_answers import FOLDERS, FieldMoves, FieldRows, KindPlan
from tests.support.store_room import grant_role

if TYPE_CHECKING:
    from pydantic import JsonValue

_DEN: Final = "a den under the bridge"
_PHONE: Final = "the owner's phone is 555 0101"


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path, ReadingStore()) as world:
        yield world


@pytest.fixture(name="fields")
def _fields(world: World) -> FieldWorld:
    return FieldWorld(world)


def _greta(fields: FieldWorld) -> Computer:
    return fields.computer("greta", coordinator=True)


def _counts(computer: Computer, *acts: Record) -> bool:
    """Tell whether acts arrived on a computer and count, so that a test has its act at work."""
    counted = {
        item.record.identifier
        for item in computer.arrived()
        if item.record.verdict is Verdict.COUNTS
    }
    return {act.identifier for act in acts} <= counted


def _send(world: World, acts: list[Record], *computers: Computer) -> None:
    """Exchange in turn until the acts count on each computer.

    An act that takes readers away waits for the stamps of two notaries before it counts.
    """
    for _ in range(6):
        exchange(world, *computers)
        if all(_counts(computer, *acts) for computer in computers):
            return
    pytest.fail("the acts never arrived")


@pytest.mark.parametrize(
    ("change", "kept"), [("ended", 0), ("began", 2)], ids=["role ended since", "role began since"]
)
def test_an_answers_act_counts_by_its_authors_role_at_the_acts_arrival(
    world: World, fields: FieldWorld, change: str, kept: int
) -> None:
    nadia, greta = fields.computer("nadia"), _greta(fields)
    answer = fields.answer(nadia, _DEN)
    exchange(world, nadia, greta)
    act = fields.blanking(greta, answer)
    fields.restrict(greta, act)
    _send(world, [act], greta)
    getattr(fields.roles, change)[GRETA] = world.advance()

    exchange(world, nadia)

    assert (_counts(nadia, act), held_texts(nadia, _DEN)) == (True, kept)


def test_each_act_takes_the_records_of_its_own_types_alone(
    world: World, fields: FieldWorld
) -> None:
    nadia, greta = fields.computer("nadia"), _greta(fields)
    message = nadia.record("Message", field=str(OPEN_FIELD), text=_PHONE)
    save(nadia, message)
    answer = fields.answer(nadia, _DEN)
    exchange(world, nadia, greta)
    acts = [
        greta.record("MessageErasure", message=str(answer.identifier)),
        greta.record(RECORD_BLANKING, records=[str(answer.identifier), str(message.identifier)]),
        fields.blanking(greta, message),
    ]
    fields.restrict(greta, *acts)
    _send(world, acts, greta, nadia)

    assert (held_texts(nadia, _DEN), held_texts(nadia, _PHONE)) == (2, 2)


def test_the_act_on_an_answer_takes_its_later_versions_and_never_its_own_body(
    world: World, fields: FieldWorld
) -> None:
    nadia, greta = fields.computer("nadia"), _greta(fields)
    answer = fields.answer(nadia, _DEN)
    fields.answer(nadia, "a den by the river", earlier=answer)
    exchange(world, nadia, greta)
    act = fields.blanking(greta, answer)
    fields.restrict(greta, act)

    _send(world, [act], greta, nadia)

    assert [held_texts(nadia, text) for text in (_DEN, "a den by the river")] == [0, 0]
    assert act.identifier in {item.record.identifier for item in nadia.arrived()}


def test_a_coordinators_computer_blanks_an_answer_that_counts_for_nothing_without_a_copy(
    world: World, fields: FieldWorld
) -> None:
    check = RefusesSome()
    world.acts = check
    nadia, greta = fields.computer("nadia"), _greta(fields)
    answer = fields.answer(nadia, _DEN)
    check.refused.add(answer.identifier)
    exchange(world, nadia, greta)

    act = fields.blanking(greta, answer)
    fields.restrict(greta, act)
    _send(world, [act], greta)

    assert texts_in(world, _DEN) == []


def test_an_answer_of_a_field_that_a_computer_does_not_know_keeps_its_body(
    world: World, fields: FieldWorld
) -> None:
    nadia, greta = fields.computer("nadia", rows=FieldRows()), _greta(fields)
    answer = nadia.record("Answer", field=str(FIELD), value=_DEN)
    nadia.outbox.append_to(SHARED_WITH_ALL, answer)
    exchange(world, nadia, greta)
    act = fields.blanking(greta, answer)
    fields.restrict(greta, act)

    _send(world, [act], greta, nadia)

    assert (_counts(nadia, act), held_texts(nadia, _DEN)) == (True, 2)


def test_an_answer_in_a_folder_whose_kind_a_computer_does_not_know_keeps_its_body(
    world: World, fields: FieldWorld
) -> None:
    folders = (FolderKind.SHARED_FOLDER, FolderKind.THIRD_FOLDER)
    greta = fields.computer("greta", coordinator=True, reads=folders)
    nadia = world.computer(
        "nadia",
        reacts=True,
        plan=KindPlan(folders),
        # Nadia's computer reads the third folder too and lacks only its kind.
        kinds={SHARED_WITH_ALL.folder: FolderKind.SHARED_FOLDER},
        moves=FieldMoves(fields.rows),
        coordinators=RolesHere(),
        blanks=True,
    )
    answer = nadia.record("Answer", field=str(FIELD), value=_DEN)
    nadia.outbox.append_to(FOLDERS[FolderKind.THIRD_FOLDER], answer)
    exchange(world, nadia, greta)
    act = fields.blanking(greta, answer)
    fields.restrict(greta, act)

    _send(world, [act], greta, nadia)

    assert (_counts(nadia, act), held_texts(nadia, _DEN)) == (True, 2)


@pytest.mark.parametrize(
    ("kind", "refused"),
    [(FolderKind.SHARED_FOLDER, False), (FolderKind.COORDINATORS_FOLDER, True)],
    ids=["in the wider folder", "refused"],
)
def test_only_a_copy_that_counts_in_the_readers_folder_frees_an_answer_and_its_wider_copies(
    world: World, fields: FieldWorld, kind: FolderKind, *, refused: bool
) -> None:
    # Greta's computer does not know the field, so it copies no answer on its own.
    world.acts = RefusesSome(types=frozenset({ANSWER_COPY} if refused else ()))
    nadia = fields.computer("nadia")
    greta = fields.computer("greta", coordinator=True, rows=FieldRows())
    lena = fields.computer("lena", coordinator=True)
    answer = fields.answer(nadia, _DEN)
    exchange(world, nadia)
    greta.outbox.append_to(FOLDERS[kind], copy_record_of(greta, answer))
    act = fields.blanking(greta, answer)
    fields.restrict(greta, act)
    _send(world, [act], greta)

    exchange(world, lena)

    # Lena's computer made a copy of its own, which counts only once it comes back.
    assert _counts(lena, act)
    assert blanked_lines(lena) == 0
    assert texts_in(world, RECORD_BLANKING) == []


def test_a_lost_file_of_the_readers_own_folder_comes_back_with_its_answer(
    world: World, fields: FieldWorld
) -> None:
    greta, lena = _greta(fields), fields.computer("lena", coordinator=True)
    fields.restrict(greta)
    exchange(world, greta, greta)
    answer = fields.answer(greta, _DEN)
    exchange(world, greta, greta, lena)
    save(greta, fields.blanking(greta, answer))
    exchange(world, greta, lena)
    (path,) = texts_in(world, _DEN)
    del world.store.files[path]

    exchange(world, lena)

    (again,) = texts_in(world, _DEN)
    assert again.startswith(FOLDERS[FolderKind.COORDINATORS_FOLDER].folder)


def test_a_rejected_copy_of_a_blanked_answer_leaves_every_folder_but_the_readers_own(
    world: World, fields: FieldWorld
) -> None:
    greta = _greta(fields)
    answer = fields.answer(greta, _DEN)
    exchange(world, greta, greta)
    (shared,) = texts_in(world, _DEN)
    whole = world.store.files[shared]
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta)
    # The coordinators' own folder keeps an answer that an act names, since they may read it.
    answered = fields.answer(greta, _PHONE)
    save(greta, fields.blanking(greta, answered))
    exchange(world, greta, greta)
    (own,) = texts_in(world, _PHONE)
    # Neither copy has the stamps that its name's file had, so the arrival check rejects both.
    wider, readers = (path.replace("-000", "-a-000") for path in (shared, own))
    world.store.files[wider] = with_stamps(whole, ())
    world.store.files[readers] = with_stamps(world.store.files[own], ())

    # The restriction made the module derive its rows anew, so the role comes after it.
    grant_role(greta.own, PERSON, Role.COORDINATOR)

    exchange(world, greta, greta)

    assert wider not in world.store.files
    assert texts_in(world, _PHONE) == sorted([own, readers])


def test_no_answer_goes_back_to_the_wider_folder_while_a_file_waits_for_its_act(
    world: World, fields: FieldWorld
) -> None:
    nadia, greta = fields.computer("nadia"), _greta(fields)
    answer = fields.answer(nadia, _DEN)
    exchange(world, nadia, greta)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta, nadia)
    (message,) = sent(world, nadia, _PHONE)
    (path,) = texts_in(world, _PHONE)
    blank_in_store(world, path, message)
    exchange(world, greta)
    fields.lift(greta)

    exchange(world, greta, greta, greta)
    while_it_waits = _shared_copies(world)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, greta)

    assert (while_it_waits, len(_shared_copies(world))) == ([], 1)


def _shared_copies(world: World) -> list[str]:
    shared = FOLDERS[FolderKind.SHARED_FOLDER].folder
    return [path for path in texts_in(world, ANSWER_COPY) if path.startswith(f"{shared}/")]


def test_a_refused_act_on_a_copy_left_in_the_wider_folder_holds_no_later_act_back(
    world: World, fields: FieldWorld
) -> None:
    check = RefusesSome()
    world.acts = check
    nadia, greta = fields.computer("nadia"), _greta(fields)
    answer = fields.answer(nadia, _DEN)
    exchange(world, nadia, greta)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta, nadia)
    fields.lift(greta)
    exchange(world, greta, greta, greta, nadia)
    copies: list[JsonValue] = [
        str(item.record.identifier) for item in nadia.arrived() if item.record.type == ANSWER_COPY
    ]
    act = nadia.record(RECORD_BLANKING, records=copies)
    check.refused.add(act.identifier)
    save(nadia, act)
    exchange(world, nadia)

    fields.restrict(greta)
    exchange(world, greta, greta, greta, greta, nadia, nadia)

    assert len(copies) == 1
    assert held_texts(nadia, _DEN) == 0


def test_an_act_that_needs_the_modules_blanks_in_the_exchange_that_brings_it(
    world: World, fields: FieldWorld
) -> None:
    module = FieldModule()
    nadia, greta = fields.computer("nadia", rows=module.rows), _greta(fields)
    module.join(world, nadia)
    answer = fields.answer(nadia, _DEN)
    exchange(world, nadia, greta)
    act = fields.blanking(greta, answer)
    fields.restrict(greta, act)
    _send(world, [act], greta)
    module.heard.clear()

    exchange(world, nadia)

    assert held_texts(nadia, _DEN) == 0
    # The module hears the restriction and its act, then the history without the blanked answer.
    assert sorted(module.heard) == ["Answer", "Answer", "ObservationField", "ObservationField"]


# The position of a protected station --------------------------------------------------------


def _protected(world: World, stations: StationWorld) -> tuple[Computer, Computer]:
    """Send a station's records, and then the sighting that protects it."""
    nadia, greta = stations.computer("nadia"), stations.computer("greta", coordinator=True)
    save(nadia, *stations.placed())
    exchange(world, nadia, greta)
    save(nadia, stations.sighting())
    return nadia, greta


def _station(stations: StationWorld) -> Record:
    (record,) = [
        record
        for record in stations.placed()
        if record.type == STATION and record.body["id"] == str(stations.station)
    ]
    return record


@pytest.mark.parametrize("kind", [RECORD_BLANKING, "Answer"])
def test_an_act_that_takes_no_station_record_holds_no_later_act_back(
    world: World, kind: str
) -> None:
    check = RefusesSome()
    world.acts = check
    with StationWorld.open(world) as stations:
        nadia, greta = _protected(world, stations)
        named = str(_station(stations).identifier)
        # The arrival check refuses an annotator's RecordBlanking. Every member may write an
        # Answer, which counts and takes no station's record.
        bodies: dict[str, dict[str, JsonValue]] = {
            RECORD_BLANKING: {"records": [named]},
            "Answer": {"answer": named},
        }
        act = nadia.record(kind, **bodies[kind], blanked=True)
        if kind == RECORD_BLANKING:
            check.refused.add(act.identifier)
        save(nadia, act)
        exchange(world, nadia, nadia)

        exchange(world, greta, greta, greta)

        assert texts_in(world, stations.fine_position()) == []


def test_an_exchange_cut_before_the_outbox_takes_the_act_signs_it_at_the_next_one(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with StationWorld.open(world) as stations:
        nadia, greta = _protected(world, stations)
        exchange(world, nadia, nadia)
        append = RecordOutbox.append

        def cut(outbox: RecordOutbox, *records: Record) -> None:
            if any(record.type == RECORD_BLANKING for record in records):
                message = "the power went"
                raise RuntimeError(message)
            append(outbox, *records)

        with monkeypatch.context() as patch:
            patch.setattr(RecordOutbox, "append", cut)
            world.advance()
            with pytest.raises(RuntimeError):
                greta.synchronise()
        exchange(world, greta, greta, greta)

        assert texts_in(world, stations.fine_position()) == []


def test_the_new_position_goes_before_the_act_and_this_computers_modules_hear_it_at_once(
    world: World,
) -> None:
    with StationWorld.open(world) as stations:
        nadia, greta = _protected(world, stations)
        exchange(world, nadia, nadia)

        exchange(world, greta)

        assert stations.position_on(greta)[0] != stations.fine_position()
        (path,) = texts_in(world, RECORD_BLANKING)
        lines = record_lines_of(world.store.files[path])
        kinds = [kind for line in lines for kind in (STATION, RECORD_BLANKING) if _is(line, kind)]
        assert kinds[-2:] == [STATION, RECORD_BLANKING]


def _is(line: bytes, kind: str) -> bool:
    return f'"type":"{kind}"'.encode() in line


def test_the_new_position_comes_from_the_stations_last_record_that_counts(world: World) -> None:
    elsewhere = Position(latitude=11.12, longitude=21.34)
    with StationWorld.open(world) as stations:
        nadia, greta = _protected(world, stations)
        body = {**_station(stations).body, "generalised_position": str(to_column(elsewhere))}
        save(nadia, nadia.record(STATION, **body))
        exchange(world, nadia, nadia)

        exchange(world, greta, greta)

        coarse = from_column(Position, stations.position_on(greta)[0])
        assert coarse == generalise_protected(elsewhere)


def test_a_station_whose_last_record_an_act_names_already_gets_one_new_position(
    world: World,
) -> None:
    check = RefusesSome()
    world.acts = check
    with StationWorld.open(world) as stations:
        nadia, greta = _protected(world, stations)
        exchange(world, nadia, nadia)
        world.silence_notaries()
        exchange(world, greta)
        world.silence_notaries(silent=False)
        # A record that counts for nothing holds another position while Greta's act still waits.
        elsewhere = str(to_column(Position(latitude=11.12, longitude=21.34)))
        late = nadia.record(
            STATION, **{**_station(stations).body, "generalised_position": elsewhere}
        )
        check.refused.add(late.identifier)
        save(nadia, late)
        exchange(world, nadia)
        world.silence_notaries()

        exchange(world, greta)

        world.silence_notaries(silent=False)
        exchange(world, *2 * [greta, greta, greta, nadia])
        kinds = [item.record.type for item in nadia.arrived() if item.record.key == greta.key]
        assert (kinds.count(RECORD_BLANKING), kinds.count(STATION)) == (2, 1)


def test_an_exchange_that_failed_signs_no_act_until_one_completes(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with StationWorld.open(world) as stations:
        nadia, greta = _protected(world, stations)
        exchange(world, nadia, nadia)

        def fail(*_: object, **__: object) -> None:
            message = "the connection went"
            raise CloudStoreError(message)

        with monkeypatch.context() as patch:
            patch.setattr(StoreRepair, "repair", fail)
            exchange(world, greta)
        signed = greta.own.connection.execute("SELECT COUNT(*) FROM blanking").fetchone()
        protected = stations.position_on(greta)[1]
        exchange(world, greta)

        # The failed exchange brought the sighting, so the modules already know the station.
        assert (protected, signed) == (True, (0,))
        assert len(texts_in(world, RECORD_BLANKING)) == 1


def test_an_act_whose_file_leaves_names_nothing_any_more(world: World) -> None:
    with StationWorld.open(world) as stations:
        greta = stations.computer("greta", coordinator=True)
        act = greta.record(RECORD_BLANKING, records=[str(uuid.UUID(int=3))])
        save(greta, act)
        exchange(world, greta, greta)
        rows = "SELECT COUNT(*) FROM blanking"
        before = greta.own.connection.execute(rows).fetchone()

        for file in greta.store.held_files():
            kept = greta.store.accepted_with(file.fingerprint)
            assert kept is not None
            greta.store.withdraw(kept, "the file fails its series")

        assert (before, greta.own.connection.execute(rows).fetchone()) == ((1,), (0,))
