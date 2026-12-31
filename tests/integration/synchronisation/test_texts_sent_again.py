"""A text that comes again after a coordinator's act took it leaves every place once more.

A second file, with a number of its own, brings back a record that an act names (UC-10 E17). Only
that line then loses its text: in the store, on every computer and in the list that a backup copies.
The other records of the file go on counting (the arbiter's ruling of 25 December 2026 under
D-1114). Each test runs whole exchanges over a fake cloud store and real SQLite files. Greta and
Lena are coordinators, Nadia is an annotator, Iris is a specialist, and Iker and Olga are
volunteers. The people are invented.
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

from collections.abc import Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.tables import open_own_file as open_annotation_file
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.bus import Subscriber
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind, NoticeKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record
from pacha.synchronisation import exchange_store
from pacha.synchronisation.answer_copies import ANSWER_COPY
from pacha.synchronisation.exchange_store import ArrivalHistory, ExchangeOutcome, FileState
from pacha.synchronisation.ports import CloudStoreUnreachableError
from pacha.synchronisation.records import BUNDLE, MISPLACED_COPY_REMOVAL, STATION
from tests.support.blanked_records import (
    FIELD,
    GRETA,
    OPEN_FIELD,
    FieldWorld,
    StationWorld,
    copy_record_of,
    counts_on,
    erasure_of,
    exchange,
    files_in,
    held_texts,
    member_in,
    places_with,
    removals_on,
    save,
    sent,
    silent_beyond,
    take_out,
    texts_in,
)
from tests.support.desktop_shell import ShellSetup, person_named, shell_in
from tests.support.exchange_world import Collector, Computer, World, world_in
from tests.support.moved_answers import FOLDERS, FieldRows
from tests.support.notice_audience import FakeAudience
from tests.support.store_acts import Desk

_PHONE: Final = "the owner's phone is 555 0101"
_HOUSE: Final = "the owner's house is the blue one"
_LENA: Final = person_named("Lena")
_DAY: Final = 24 * 60
_SHARED: Final = FolderKind.SHARED_FOLDER


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path) as world:
        yield world


def _changed(record: Record, name: str, value: str) -> Record:
    """Give a record with another text under its identifier (UC-10 E17.2)."""
    return record.model_copy(update={"body": {**record.body, name: value}})


def _rows_about_texts(computer: Computer) -> list[list[tuple[object, ...]]]:
    """Read the rows that say which file holds a record, and whether it lost its body there."""
    return [
        computer.own.connection.execute(statement).fetchall()
        for statement in (
            "SELECT line, file FROM blanked_record ORDER BY line, file",
            "SELECT line, file, field FROM resent_record ORDER BY line, file",
            "SELECT line, file, body FROM record ORDER BY line",
            "SELECT line, file, body FROM reused_record ORDER BY line",
            "SELECT copy, line FROM carried_answer ORDER BY copy",
        )
    ]


def _places_agree(computer: Computer) -> bool:
    """Tell whether each checkpoint of a module would find the same records and the same count."""
    history = ArrivalHistory(computer.own)
    whole = list(history.after(None))
    # Every count holds the arrivals that a withdrawal took out, so the last one gives their sum.
    withdrawn = history.count_through(whole[-1].key) - len(whole)
    return withdrawn >= 0 and all(
        history.count_through(arrival.key) - withdrawn + len(list(history.after(arrival.key)))
        == len(whole)
        and all(later.key > arrival.key for later in history.after(arrival.key))
        for arrival in whole
    )


def _asked_by(world: World, computer: Computer) -> list[str]:
    """List the statements of one more exchange of a computer."""
    statements: list[str] = []
    computer.own.connection.set_trace_callback(statements.append)
    exchange(world, computer)
    computer.own.connection.set_trace_callback(None)
    return statements


def _files_read_again(world: World, computer: Computer) -> list[str]:
    """List the statements of one more exchange that ask for the bytes of a kept file."""
    # The listing asks for the length of each kept file, which reads none of its bytes.
    asked = [each.replace("length(held_file.content)", "") for each in _asked_by(world, computer)]
    return [each for each in asked if "held.held_file" in each and "content" in each]


def _messages_heard(world: World, computer: Computer) -> Collector:
    """Subscribe a module to the messages of a computer, and give what it hears."""
    heard = Collector()
    file = world.stack.enter_context(open_annotation_file(computer.folder))
    computer.bus.subscribe(Subscriber(Module.ANNOTATION, file, {"Message": heard}, rebuilt={}))
    return heard


# A record of each kind that an act may take ---------------------------------------------------


@pytest.mark.parametrize("text", [_PHONE, _HOUSE], ids=["the same text", "another text"])
def test_an_erased_message_that_comes_again_leaves_every_place_and_its_file_counts(
    world: World, text: str
) -> None:
    nadia, iker = member_in(world, "nadia"), member_in(world, "iker")
    greta = member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, iker, nadia)

    other = nadia.record("Answer", value="Bebe")
    save(nadia, _changed(message, "text", text), other)
    exchange(world, nadia, iker)
    on_the_members = [held_texts(computer, text) for computer in (nadia, iker)]
    exchange(world, greta, nadia, iker, greta)

    # Each member's computer blanks the line in the exchange that accepts the file, the author's
    # too. Greta's computer then writes the store's copy again in one exchange.
    assert on_the_members == [0, 0]
    computers = (nadia, iker, greta)
    assert places_with(world, text, *computers) == []
    assert [held_texts(computer, text) for computer in computers] == [0, 0, 0]
    assert [counts_on(computer, other) for computer in computers] == [True, True, True]
    assert [computer.store.missing_files() for computer in computers] == [[], [], []]
    assert [files_in(computer, FileState.REJECTED) for computer in computers] == [[], [], []]
    assert removals_on(greta) == [(nadia.key, 2, _SHARED.value)]


def test_an_answer_that_comes_again_leaves_the_shared_folder_and_counts_from_its_copy(
    world: World,
) -> None:
    fields = FieldWorld(world)
    # Nadia's computer has not heard of the restriction, so it still files answers for everyone.
    before = FieldRows(dict.fromkeys((FIELD, OPEN_FIELD), FieldReaders.EVERY_MEMBER))
    nadia, iker = fields.computer("nadia", rows=before), fields.computer("iker")
    greta = fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, _HOUSE)
    later = fields.answer(nadia, _HOUSE, answer)
    exchange(world, nadia, greta, iker)
    # The act names the first version alone, and it takes the later one with it.
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta, iker)
    assert places_with(world, _HOUSE, iker, greta) == []

    other = nadia.record("Message", field=str(OPEN_FIELD), text="the batteries are flat")
    save(nadia, answer, later, other)
    exchange(world, nadia)
    assert len(places_with(world, _HOUSE)) == 1
    before.readers[FIELD] = FieldReaders.COORDINATORS_ONLY
    exchange(world, greta, iker, nadia, greta)

    computers = (nadia, iker, greta)
    assert places_with(world, _HOUSE, *computers) == []
    assert [held_texts(computer, _HOUSE) for computer in (nadia, iker)] == [0, 0]
    assert [counts_on(computer, other) for computer in computers] == [True, True, True]
    assert [counts_on(computer, answer) for computer in computers] == [False, False, True]
    assert [computer.store.missing_files() for computer in computers] == [[], [], []]


def _protected_station(stations: StationWorld, nadia: Computer, greta: Computer) -> Record:
    """Send a station from Nadia's computer, protect it, and give its record at about 1 km.

    Nadia's key signs the records, as when her Field register makes them, so her computer sends a
    record again when she saves it again.
    """
    placed = [record.model_copy(update={"key": nadia.key}) for record in stations.placed()]
    save(nadia, *placed)
    exchange(stations.world, nadia, greta)
    save(nadia, stations.sighting())
    exchange(stations.world, nadia, *[greta, nadia] * 3)
    (station,) = (
        record
        for record in placed
        if record.type == STATION and record.body["id"] == str(stations.station)
    )
    return station


def test_a_protected_position_that_comes_again_leaves_every_place(world: World) -> None:
    with StationWorld.open(world) as stations:
        nadia, greta = stations.computer("nadia"), stations.computer("greta", coordinator=True)
        station = _protected_station(stations, nadia, greta)
        fine = stations.fine_position()
        assert places_with(world, fine, nadia, greta) == []

        other = nadia.record("Message", text="the batteries are flat")
        # Her Field register heard the first record while it waited, so the record only goes up.
        nadia.outbox.append(station, other)
        exchange(world, nadia)
        sent_again = places_with(world, fine)
        exchange(world, greta)

        assert len(sent_again) == 1
        assert places_with(world, fine, nadia, greta) == []
        assert [held_texts(computer, fine) for computer in (nadia, greta)] == [0, 0]
        assert [counts_on(computer, other) for computer in (nadia, greta)] == [True, True]
        assert stations.position_on(nadia)[0] != fine


def test_a_coarser_position_that_comes_again_stays_and_no_exchange_reads_its_file_again(
    world: World,
) -> None:
    with StationWorld.open(world) as stations:
        nadia, greta = stations.computer("nadia"), stations.computer("greta", coordinator=True)
        station = _protected_station(stations, nadia, greta)
        # The record at about 11 km supersedes the blanked one, and no act names it.
        (coarser,) = (
            item.record
            for item in greta.arrived()
            if item.record.superseded_record == station.identifier
        )
        greta.outbox.append(coarser)
        exchange(world, greta, nadia, greta)

        position = str(coarser.body["generalised_position"])
        assert len(places_with(world, position)) == 2
        assert _files_read_again(world, nadia) == []


# What the coordinators hear ------------------------------------------------------------------


def _copies_told(shell: ShellSetup, person: PersonId) -> int:
    notices = shell.service.list_notices(person, None)
    return sum(notice.kind is NoticeKind.COPY_REMOVED for notice in notices)


def test_each_coordinator_hears_once_of_a_text_that_came_back(world: World) -> None:
    nadia = member_in(world, "nadia")
    greta = member_in(world, "greta", coordinator=True)
    lena = member_in(world, "lena", coordinator=True)
    shells: list[ShellSetup] = []
    for computer in (greta, lena):
        folder = world.root / f"{computer.name}-shell"
        folder.mkdir()
        shell = world.stack.enter_context(shell_in(folder))
        audience = FakeAudience(coordinator_set=frozenset({GRETA, _LENA}))
        computer.bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)
        shells.append(shell)
    (message,) = sent(world, nadia, _PHONE)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, lena)

    save(nadia, message)
    exchange(world, nadia, greta)
    # The record is an urgent act, so it leaves in the exchange that wrote the file again.
    waiting = [record.type for record in greta.waiting()]
    exchange(world, lena, greta, lena)

    assert MISPLACED_COPY_REMOVAL not in waiting
    assert removals_on(lena) == [(nadia.key, 2, _SHARED.value)]
    told = [[_copies_told(shell, person) for person in (GRETA, _LENA)] for shell in shells]
    assert told == [[1, 1], [1, 1]]


def test_a_file_stamped_before_the_act_loses_its_text_and_tells_nobody(world: World) -> None:
    nadia, iker, olga = (member_in(world, name) for name in ("nadia", "iker", "olga"))
    greta = member_in(world, "greta", coordinator=True)
    heard = _messages_heard(world, olga)
    # The store shows Nadia's file late, so Iker's later file brings the message first.
    (message,) = sent(world, nadia, _PHONE)
    late = take_out(world, _PHONE)
    save(iker, message)
    exchange(world, iker, greta, olga)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, olga)
    heard.handled.clear()

    world.store.files.update(late)
    exchange(world, olga, greta, iker, nadia, greta)

    computers = (nadia, iker, olga, greta)
    assert places_with(world, _PHONE, *computers) == []
    assert [held_texts(computer, _PHONE) for computer in computers] == [0, 0, 0, 0]
    # Nadia's file has the earlier stamp, so it takes over the message's row on Olga's computer. No
    # module there hears the text again.
    assert [record.body.get("text") for record, _ in heard.handled] == []
    assert removals_on(greta) == []


def test_a_file_that_holds_the_act_too_loses_its_text_and_tells_nobody(world: World) -> None:
    greta = member_in(world, "greta", coordinator=True)
    (message,) = sent(world, greta, _PHONE)

    # The text did not come back after the act, since one file brings both.
    save(greta, message, erasure_of(greta, message))
    exchange(world, greta, greta, greta)

    assert places_with(world, _PHONE, greta) == []
    assert removals_on(greta) == []


def test_the_coordinators_hear_of_a_file_whose_other_text_was_taken_after_it_arrived(
    world: World,
) -> None:
    nadia = member_in(world, "nadia")
    greta = member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta)
    # The second file brings back a text that the act took before, beside a text of its own.
    new = nadia.record("Message", text=_HOUSE)
    save(nadia, message, new)
    exchange(world, nadia)
    late = take_out(world, _HOUSE)
    save(greta, erasure_of(greta, new))
    exchange(world, greta, greta)

    world.store.files.update(late)
    exchange(world, greta, greta)

    assert [places_with(world, text, greta) for text in (_PHONE, _HOUSE)] == [[], []]
    assert removals_on(greta) == [(nadia.key, 2, _SHARED.value)]


def test_a_file_withdrawn_from_its_series_leaves_no_row_about_its_texts(world: World) -> None:
    nadia, iker = member_in(world, "nadia"), member_in(world, "iker")
    (message,) = sent(world, nadia, _PHONE)
    exchange(world, iker)
    before = _rows_about_texts(iker)
    save(nadia, message)
    exchange(world, nadia, iker)
    assert _rows_about_texts(iker) != before
    (second,) = (file for file in iker.store.files_in(FileState.ACCEPTED) if file.number == 2)

    iker.store.withdraw(second, "the file before it arrived later")

    assert _rows_about_texts(iker) == before


# One answer in two folders -------------------------------------------------------------------


@pytest.mark.parametrize("act_first", [True, False])
def test_a_shared_file_loses_an_answer_that_keeps_its_vote_in_the_coordinators_folder(
    world: World, *, act_first: bool
) -> None:
    fields = FieldWorld(world)
    fields.rows.readers[FIELD] = FieldReaders.COORDINATORS_ONLY
    before = FieldRows({FIELD: FieldReaders.EVERY_MEMBER})
    nadia, iker = fields.computer("nadia", rows=before), fields.computer("iker")
    greta = fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    save(greta, greta.record("Message", text="the batteries are flat"))
    exchange(world, greta)
    answer = fields.answer(greta, _HOUSE)
    exchange(world, greta, lena)
    (kept,) = texts_in(world, _HOUSE)
    act = fields.blanking(greta, answer)

    save(nadia, answer)
    if not act_first:
        exchange(world, nadia, lena, greta)
    # The act meets the field still open, so it goes to the shared folder.
    fields.rows.readers[FIELD] = FieldReaders.EVERY_MEMBER
    fields.restrict(greta, act)
    exchange(world, greta, greta, lena)
    if act_first:
        exchange(world, nadia)
    before.readers[FIELD] = FieldReaders.COORDINATORS_ONLY
    exchange(world, iker, greta, lena, nadia, greta)

    assert kept.startswith("coordinators/")
    assert texts_in(world, _HOUSE) == [kept]
    assert places_with(world, _HOUSE, nadia, iker, greta, lena) == []
    assert [held_texts(computer, _HOUSE) for computer in (nadia, iker)] == [0, 0]
    assert [counts_on(computer, answer) for computer in (greta, lena)] == [True, True]
    assert [_places_agree(computer) for computer in (greta, lena)] == [True, True]
    # The shared file holds the answer alone, so it is Nadia's first file.
    assert removals_on(greta) == ([(nadia.key, 1, _SHARED.value)] if act_first else [])


def test_the_removal_record_names_the_third_folder_when_an_answer_comes_back_there(
    world: World,
) -> None:
    fields = FieldWorld(world)
    third = FolderKind.THIRD_FOLDER
    admitted = FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS
    fields.rows.readers[FIELD] = admitted
    # Iris is a specialist, and her computer has not heard of the restriction.
    iris = fields.computer("iris", rows=FieldRows({FIELD: admitted}), reads=(_SHARED, third))
    greta = fields.computer("greta", coordinator=True, reads=(*FOLDERS,))
    answer = fields.answer(iris, _HOUSE)
    exchange(world, iris, greta)
    fields.restrict(greta, fields.blanking(greta, answer))
    # Greta sends a file to each folder at once, and the act's file waits for its stamps.
    exchange(world, *[greta] * 5)

    save(iris, answer)
    exchange(world, iris, greta, greta)

    assert removals_on(greta) == [(iris.key, 2, third.value)]
    assert [path for path in texts_in(world, _HOUSE) if not path.startswith("coordinators/")] == []


def test_an_answer_counts_once_from_its_file_beside_the_copy_of_a_blanked_one(
    world: World,
) -> None:
    fields = FieldWorld(world)
    fields.rows.readers[FIELD] = FieldReaders.COORDINATORS_ONLY
    nadia = fields.computer("nadia", rows=FieldRows({FIELD: FieldReaders.EVERY_MEMBER}))
    greta = fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    answer = fields.answer(greta, _HOUSE)
    exchange(world, greta)
    late = take_out(world, _HOUSE)
    save(nadia, answer)
    exchange(world, nadia, lena, lena)
    act = fields.blanking(lena, answer)
    fields.rows.readers[FIELD] = FieldReaders.EVERY_MEMBER
    fields.restrict(lena, act)
    exchange(world, lena, lena, lena)
    copies = [item for item in lena.arrived() if item.record.type == ANSWER_COPY]

    # Greta's file has the earlier stamps, and it lies in the coordinators' folder.
    world.store.files.update(late)
    exchange(world, lena, lena, lena)

    given = [item for item in lena.arrived() if item.record.identifier == answer.identifier]
    assert [item.record.body for item in given] == [answer.body]
    assert _places_agree(lena)
    assert [item for item in lena.arrived() if item.record.type == ANSWER_COPY] == copies
    assert len(copies) == 1


def test_an_answer_that_the_shared_folder_lost_is_copied_there_once_when_its_field_opens(
    world: World,
) -> None:
    fields = FieldWorld(world)
    fields.rows.readers[FIELD] = FieldReaders.COORDINATORS_ONLY
    nadia = fields.computer("nadia", rows=FieldRows({FIELD: FieldReaders.EVERY_MEMBER}))
    greta = fields.computer("greta", coordinator=True)
    answer = fields.answer(greta, _HOUSE)
    exchange(world, greta)
    act = fields.blanking(greta, answer)
    save(nadia, answer)
    exchange(world, nadia, greta)
    fields.rows.readers[FIELD] = FieldReaders.EVERY_MEMBER
    fields.restrict(greta, act)
    exchange(world, greta, greta, greta)

    # Greta's computer still counts the answer from the coordinators' folder, so it copies the
    # original alone, and never the earlier copy that carries the same answer.
    fields.lift(greta)
    exchange(world, greta, greta)
    fields.restrict(greta)
    exchange(world, *[greta] * 5)
    fields.lift(greta)
    exchange(world, *[greta] * 3)

    assert greta.store.last_outcome(greta.key) is ExchangeOutcome.COMPLETED
    assert len(places_with(world, _HOUSE)) == 1
    assert [counts_on(greta, answer), _places_agree(greta)] == [True, True]


@pytest.mark.parametrize("shared_first", [True, False])
def test_an_answer_keeps_its_text_when_the_file_that_it_counts_from_leaves_its_series(
    world: World, *, shared_first: bool
) -> None:
    fields = FieldWorld(world)
    before = FieldRows({FIELD: FieldReaders.EVERY_MEMBER})
    nadia = fields.computer("nadia", rows=before)
    greta = fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    fields.rows.readers[FIELD] = FieldReaders.COORDINATORS_ONLY
    # The answer counts from the first file. A second file beside it and a file in the shared
    # folder hold another text under its identifier (UC-10 E17.2).
    first = fields.answer(greta, _PHONE)
    exchange(world, greta, lena)
    other = _changed(first, "value", _HOUSE)
    save(greta, other)
    exchange(world, greta)
    second = take_out(world, _HOUSE) if shared_first else {}
    save(nadia, other)
    exchange(world, nadia, lena)
    act = fields.blanking(lena, first)
    fields.rows.readers[FIELD] = FieldReaders.EVERY_MEMBER
    fields.restrict(lena, act)
    exchange(world, lena, lena, lena)
    world.store.files.update(second)
    exchange(world, lena)
    assert places_with(world, _HOUSE, lena) == []

    (counted,) = (
        file
        for file in lena.store.files_in(FileState.ACCEPTED)
        if (file.key, file.number) == (greta.key, 1)
    )
    lena.store.withdraw(counted, "the file before it arrived later")
    lena.judgement.judge()

    assert [counts_on(lena, record) for record in (first, other)] == [False, True]


def test_an_act_that_comes_again_keeps_its_body(world: World) -> None:
    fields = FieldWorld(world)
    nadia = fields.computer("nadia")
    greta = fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia, greta)
    act = fields.blanking(greta, answer)
    fields.restrict(greta, act)
    exchange(world, greta, greta, greta)

    # The restriction's own act went to the shared folder, and so does the same act now.
    fields.rows.readers[FIELD] = FieldReaders.EVERY_MEMBER
    greta.outbox.append(act)
    fields.rows.readers[FIELD] = FieldReaders.COORDINATORS_ONLY
    exchange(world, greta, nadia, greta)

    assert len(places_with(world, str(act.body["random_value"]))) == 2
    assert [counts_on(computer, act) for computer in (nadia, greta)] == [True, True]
    assert _files_read_again(world, nadia) == []


def test_an_answer_of_a_field_opened_again_stays_until_a_second_restriction(world: World) -> None:
    fields = FieldWorld(world)
    nadia, iker = fields.computer("nadia"), fields.computer("iker")
    greta = fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia, greta, iker)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta, iker, nadia)

    fields.lift(greta)
    save(nadia, answer)
    exchange(world, nadia, greta, iker, greta)
    (second,) = (path for path in places_with(world, _HOUSE) if nadia.key[:16] in path)
    assert held_texts(iker, _HOUSE) > 0

    # The restriction brings no new act on the answer, so the first act takes it again.
    # Greta's copy in the shared folder needs an act of its own, which waits for its stamps.
    fields.restrict(greta)
    exchange(world, *[greta, iker, nadia] * 5)

    assert second in world.store.files
    assert places_with(world, _HOUSE, nadia, iker, greta) == []
    assert [held_texts(computer, _HOUSE) for computer in (nadia, iker)] == [0, 0]
    assert counts_on(greta, answer)


# Power cuts, stops and later computers -------------------------------------------------------


def _exchange_cut_before_the_rows(
    world: World, computer: Computer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run an exchange that loses its power once a file's bytes lost a text and its rows did not."""

    def cut(*_: object) -> None:
        reason = "the power went"
        raise RuntimeError(reason)

    with monkeypatch.context() as patch:
        patch.setattr(exchange_store, "_forget_body", cut)
        world.advance()
        with pytest.raises(RuntimeError):
            computer.synchronise()


@pytest.mark.parametrize("text", [_PHONE, _HOUSE], ids=["the same text", "another text"])
def test_a_power_cut_between_the_bytes_and_the_rows_lets_the_next_exchange_end_the_work(
    world: World, monkeypatch: pytest.MonkeyPatch, text: str
) -> None:
    nadia, iker, olga = (member_in(world, name) for name in ("nadia", "iker", "olga"))
    greta = member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, iker, olga)
    save(nadia, _changed(message, "text", text))
    exchange(world, nadia, olga)

    _exchange_cut_before_the_rows(world, iker, monkeypatch)
    unfinished = _rows_about_texts(iker) != _rows_about_texts(olga)
    exchange(world, iker)
    ended = _rows_about_texts(iker), iker.store.held.withdrawn_arrivals()
    exchange(world, iker)

    assert unfinished
    assert held_texts(iker, text) == 0
    assert ended[0] == _rows_about_texts(olga)
    assert (_rows_about_texts(iker), iker.store.held.withdrawn_arrivals()) == ended


def test_an_answer_leaves_the_rows_after_a_power_cut_although_its_blanked_line_names_no_field(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    fields = FieldWorld(world)
    nadia, iker = fields.computer("nadia"), fields.computer("iker")
    greta = fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia, greta, iker)
    fields.restrict(greta, fields.blanking(greta, answer))
    # The act leaves Greta's computer after the copy of the answer, in her third exchange.
    exchange(world, greta, greta, greta)

    _exchange_cut_before_the_rows(world, iker, monkeypatch)
    unfinished = held_texts(iker, _HOUSE)
    exchange(world, iker)

    assert unfinished == 1
    assert held_texts(iker, _HOUSE) == 0
    assert len(_rows_about_texts(iker)[0]) == 1


def test_no_module_hears_a_taken_text_from_an_exchange_that_stops_before_the_repair(
    world: World,
) -> None:
    nadia, iker = member_in(world, "nadia"), member_in(world, "iker")
    greta = member_in(world, "greta", coordinator=True)
    heard = _messages_heard(world, iker)
    (message,) = sent(world, nadia, _PHONE)
    late = take_out(world, _PHONE)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, iker)
    world.store.files.update(late)
    # A record of another key makes Iker's computer receive before it sends (UC-10 E12.3), and the
    # store then fails the send.
    save(iker, nadia.record("Answer", value="Bebe"))
    world.store.refuse = lambda: CloudStoreUnreachableError("the store went silent")

    exchange(world, iker)

    assert iker.store.last_outcome(iker.key) is ExchangeOutcome.STOPPED
    assert files_in(iker, FileState.ACCEPTED) != []
    assert held_texts(iker, _PHONE) == 0
    assert [record.body.get("text") for record, _ in heard.handled] == []


def _erased_beside_a_late_file(
    world: World, olga: Computer, *, message_alone: bool = False
) -> dict[str, bytes]:
    """Bring Olga's computer an erased message, and give a file with its text and earlier stamps.

    Iker's file brings the message first, and the store never showed Nadia's earlier file. That file
    holds two new answers beside the message, unless the test asks for the message alone.
    """
    nadia, iker = member_in(world, "nadia"), member_in(world, "iker")
    greta = member_in(world, "greta", coordinator=True)
    message = nadia.record("Message", text=_PHONE)
    answers = [] if message_alone else [nadia.record("Answer", value=value) for value in (1, 2)]
    save(nadia, message, *answers)
    exchange(world, nadia)
    late = take_out(world, _PHONE)
    save(iker, message)
    exchange(world, iker, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, olga)
    save(iker, iker.record("Answer", value="Bebe"))
    exchange(world, iker)
    return late


def test_no_module_hears_a_taken_text_after_the_store_went_silent_in_the_middle_of_a_download(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    olga = member_in(world, "olga")
    heard = _messages_heard(world, olga)
    late = _erased_beside_a_late_file(world, olga)
    heard.handled.clear()
    # Olga's computer reads the late file before Iker's new one, where the store goes silent.
    world.store.files.update(late)
    with silent_beyond(world, monkeypatch, late):
        exchange(world, olga)
    # PACHA's next start hands the modules whatever the exchange left them.
    olga.bus.catch_up()

    assert olga.store.last_outcome(olga.key) is ExchangeOutcome.STOPPED
    assert late.keys() <= set(files_in(olga, FileState.ACCEPTED))
    assert held_texts(olga, _PHONE) == 0
    assert [record.body.get("text") for record, _ in heard.handled] == []


@pytest.mark.parametrize("lost", ["the upload of the act", "the download"])
def test_no_module_hears_a_taken_text_while_it_drops_an_act_that_never_left(
    world: World, monkeypatch: pytest.MonkeyPatch, lost: str
) -> None:
    olga = member_in(world, "olga")
    heard = _messages_heard(world, olga)
    late = _erased_beside_a_late_file(world, olga)
    desk = Desk(olga)
    desk.save("assign_batch", olga.record("Message", text="the batteries are flat"))
    if lost == "the upload of the act":
        world.store.cut_next_write = True
        desk.send()
    # A record of another key makes Olga's computer receive before it decides the act (UC-10 E12.3).
    save(olga, world.computers["nadia"].record("Answer", value="Bebe"))
    heard.handled.clear()
    world.store.files.update(late)

    # Every module catches up with the late file as soon as PACHA takes the act back (UC-01 E6, E9).
    with silent_beyond(world, monkeypatch, late) if lost == "the download" else nullcontext():
        exchange(world, olga)

    texts = [record.body.get("text") for record, _ in heard.handled]
    assert late.keys() <= set(files_in(olga, FileState.ACCEPTED))
    assert texts != []
    assert _PHONE not in texts


def _path_of_second_file(sender: Computer, reader: Computer) -> str:
    (path,) = (
        file.path
        for file in reader.store.files_in(FileState.ACCEPTED)
        if (file.key, file.number) == (sender.key, 2)
    )
    return path


@pytest.mark.parametrize("message_alone", [True, False])
def test_no_module_hears_a_taken_text_from_a_file_written_over_another_one(
    world: World, *, message_alone: bool
) -> None:
    olga = member_in(world, "olga")
    heard = _messages_heard(world, olga)
    late = _erased_beside_a_late_file(world, olga, message_alone=message_alone)
    (content,) = late.values()
    exchange(world, olga)
    heard.handled.clear()
    # Iker's second file is accepted, so the repair alone reads the other file at its path.
    path = _path_of_second_file(world.computers["iker"], olga)
    world.store.files[path] = content

    exchange(world, olga)

    accepted = [file.path for file in olga.store.files_in(FileState.ACCEPTED) if file.number == 1]
    assert path in accepted
    assert held_texts(olga, _PHONE) == 0
    assert [record.body.get("text") for record, _ in heard.handled] == []


def test_a_module_hears_a_new_message_from_a_file_written_over_another_one(world: World) -> None:
    nadia, iker, olga = (member_in(world, name) for name in ("nadia", "iker", "olga"))
    heard = _messages_heard(world, olga)
    sent(world, nadia, _PHONE)
    (content,) = take_out(world, _PHONE).values()
    save(iker, iker.record("Answer", value="Bebe"))
    exchange(world, iker)
    save(iker, iker.record("Answer", value="Camina"))
    exchange(world, iker, olga)
    world.store.files[_path_of_second_file(iker, olga)] = content

    exchange(world, olga)

    # The exchange finds nothing else, and the modules hear of the file in it all the same.
    assert [record.body["text"] for record, _ in heard.handled] == [_PHONE]


@pytest.mark.parametrize("text", [_PHONE, _HOUSE], ids=["the same text", "another text"])
def test_a_new_computer_holds_the_rows_of_one_that_blanked_the_files_itself(
    world: World, text: str
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta)
    save(nadia, _changed(message, "text", text))
    exchange(world, nadia, greta, greta)

    olga = member_in(world, "olga")
    exchange(world, olga)

    assert len(_rows_about_texts(olga)[0]) == 2
    assert _rows_about_texts(olga) == _rows_about_texts(greta)
    # Both files came without the text, so no file that a record counts from lost its body here, and
    # no module replays (rule BL3).
    assert olga.store.held.withdrawn_arrivals() == 0


def test_a_new_computer_marks_both_blanked_files_of_a_field_that_is_open_again(
    world: World,
) -> None:
    fields = FieldWorld(world)
    nadia, iker = fields.computer("nadia"), fields.computer("iker")
    greta = fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia)
    save(nadia, answer)
    exchange(world, nadia, greta, iker)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta, iker, nadia)
    fields.lift(greta)
    exchange(world, greta, iker)

    olga = fields.computer("olga")
    exchange(world, olga)

    marked, with_a_text, *_ = _rows_about_texts(iker)
    assert (len(marked), with_a_text) == (2, [])
    assert _rows_about_texts(olga)[:2] == [marked, with_a_text]


def test_a_week_is_packed_again_once_after_both_files_of_a_message_lost_its_text(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    save(nadia, message)
    exchange(world, nadia, greta)
    world.advance(8 * _DAY)
    exchange(world, greta, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, greta, greta)

    # Lena's new computer reads both files already blanked, and counts the lines as Greta's does.
    lena = member_in(world, "lena", coordinator=True)
    exchange(world, lena, greta, lena, greta)

    packed = [item.record.body for item in greta.arrived() if item.record.type == BUNDLE]
    assert len(packed) == 2
    files = packed[-1]["files"]
    assert isinstance(files, list)
    lost = [file["blanked"] for file in files if isinstance(file, dict)]
    assert lost == [1, 1]
    assert places_with(world, _PHONE, lena, greta) == []


def test_a_blanked_copy_that_takes_over_an_answer_copy_leaves_no_answer(world: World) -> None:
    fields = FieldWorld(world)
    nadia, olga = fields.computer("nadia"), fields.computer("olga")
    greta = fields.computer("greta", coordinator=True)
    copy = copy_record_of(greta, nadia.record("Answer", field=str(FIELD), value=_HOUSE))
    save(greta, copy)
    exchange(world, greta)
    late = take_out(world, _HOUSE)
    save(nadia, copy)
    exchange(world, nadia, olga)
    # The act names the copy, and the first file arrives on Olga's computer blanked already.
    save(greta, greta.record("RecordBlanking", records=[str(copy.identifier)]))
    world.store.files.update(late)
    exchange(world, greta, greta)

    exchange(world, olga)

    assert held_texts(olga, _HOUSE) == 0
    carried = olga.own.connection.execute("SELECT copy FROM carried_answer").fetchall()
    assert carried == []


# What an exchange reads and what it survives --------------------------------------------------


def test_an_exchange_with_no_text_to_take_out_reads_no_accepted_file_again(world: World) -> None:
    fields = FieldWorld(world)
    nadia, iker = fields.computer("nadia"), fields.computer("iker")
    greta = fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia, greta)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta, nadia)
    # The field is open again, so each exchange judges the second file and takes nothing out.
    fields.lift(greta)
    save(nadia, answer)
    exchange(world, nadia, greta, iker, iker)

    assert any("resent_record" in statement for statement in _asked_by(world, iker))
    assert _files_read_again(world, iker) == []
    # An exchange that never reached the store accepted no file, so it judges none again.
    world.store.unreachable = True
    assert not any("resent_record" in statement for statement in _asked_by(world, iker))


def test_an_answer_that_names_no_field_under_a_taken_identifier_stops_no_exchange(
    world: World,
) -> None:
    fields = FieldWorld(world)
    before = FieldRows({FIELD: FieldReaders.EVERY_MEMBER})
    nadia, iker = fields.computer("nadia", rows=before), fields.computer("iker")
    greta = fields.computer("greta", coordinator=True)
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia, greta)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, greta, greta)

    save(nadia, _changed(answer, "field", "no field at all"))
    exchange(world, nadia, iker, greta)

    outcomes = [computer.store.last_outcome(computer.key) for computer in (iker, greta)]
    assert outcomes == [ExchangeOutcome.COMPLETED, ExchangeOutcome.COMPLETED]
