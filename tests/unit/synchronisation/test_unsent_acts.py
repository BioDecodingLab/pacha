"""What becomes of an act that needs the cloud store when its send fails (UC-01 E6, E9, UC-10 E3).

Two computers exchange record files through a store in memory. Nadia's computer saves her take, as
the core does for ``take_batch``, and runs its send. Each test names one moment at which the
connection drops, or one reason for which the store takes no write. It then reads what her outbox,
the store and the other computer hold.
"""

from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest

from pacha.shared_kernel.bus import NeverReached
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import FileState, StoreWrites, SynchronisationTrigger
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, Verdict, new_record_id
from pacha.shared_kernel.values import SentFile
from pacha.synchronisation.errors import KeyFilesNotRemembered
from pacha.synchronisation.outgoing import Outgoing
from pacha.synchronisation.ports import (
    CloudStoreError,
    CloudStoreFullError,
    CloudStoreRefusedError,
    StoredFileMissingError,
)
from pacha.synchronisation.unsent_acts import ActSends, needs_its_send
from tests.support.blanked_records import (
    answers_on,
    erasure_of,
    exchange,
    held_texts,
    member_in,
    save,
    texts_in,
)
from tests.support.exchange_world import (
    Computer,
    HalfWritingStore,
    RoomWatchParts,
    World,
    world_in,
)
from tests.support.people import no_changes
from tests.support.store_acts import Desk, send_held
from tests.support.store_room import RESERVE_LEFT, ROOMY, FakeRoom
from tests.support.waiting_sign_ups import MATEO

if TYPE_CHECKING:
    from pydantic import JsonValue

_IN_PAPELERA: Final = {"file_state": FileState.IN_THE_RECYCLE_BIN.value}
_RESTORED: Final = {"file_state": FileState.AVAILABLE.value, "act": "change_file_state"}


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path) as made:
        yield made


@pytest.fixture
def nadia(world: World) -> Desk:
    return Desk(world.computer("nadia"))


@pytest.fixture
def kurt(world: World) -> Computer:
    return world.computer("kurt")


def _received(computer: Computer) -> list[Record]:
    """Exchange, then give the records of the others that arrived, without their verdict."""
    computer.synchronise()
    return [arrival.record.model_copy(update={"verdict": None}) for arrival in computer.arrived()]


def _exchange_later(world: World, desk: Desk) -> None:
    """Exchange after five minutes, when the clock would not send yet (D-583)."""
    world.advance(5)
    desk.computer.synchronise(SynchronisationTrigger.CLOCK)


def _sent_in_the_last_exchange(desk: Desk) -> tuple[int, int]:
    """Give the record files and the records that the log of the last exchange counts."""
    log = desk.computer.own.connection.execute(
        "SELECT sent_files, sent_records FROM exchange_log ORDER BY started_at DESC LIMIT 1"
    )
    files, records = log.fetchone()
    return files, records


def _go_silent(store: HalfWritingStore) -> None:
    store.unreachable = True


def _stop_halfway(store: HalfWritingStore) -> None:
    store.cut_next_write = True


def _lose_the_answer(store: HalfWritingStore) -> None:
    store.lose_next_answer = True


def test_an_act_whose_send_fails_outright_is_taken_back_and_her_answer_waits(
    world: World, nadia: Desk, kurt: Computer
) -> None:
    answer = nadia.save("record_answer", nadia.computer.record())
    nadia.save("take_batch", nadia.computer.record("Take"), nadia.computer.record("Take"))
    world.store.unreachable = True

    nadia.send()

    assert nadia.told == [NeverReached(writes=None)]
    assert nadia.waiting() == answer
    world.store.unreachable = False
    _exchange_later(world, nadia)
    assert _received(kurt) == answer


def test_an_act_whose_upload_did_not_finish_is_taken_back_once_the_store_lacks_its_file(
    world: World, nadia: Desk, kurt: Computer
) -> None:
    answer = nadia.save("record_answer", nadia.computer.record())
    take = nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.cut_next_write = True
    nadia.send()
    while_unknown = nadia.waiting()

    _exchange_later(world, nadia)

    # The answer of the same file goes up whole at once, whatever started the exchange (D-590).
    assert nadia.told == [None]
    assert while_unknown == [*answer, *take]
    assert nadia.waiting() == []
    assert _received(kurt) == answer


def test_an_act_alone_in_its_unfinished_upload_leaves_no_file_in_the_store(
    world: World, nadia: Desk
) -> None:
    nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.cut_next_write = True
    nadia.send()
    half = dict(world.store.files)

    _exchange_later(world, nadia)

    assert len(half) == 1
    assert world.store.files == {}
    assert nadia.computer.outbox.size() == 0


@pytest.mark.parametrize(
    "change",
    [
        _IN_PAPELERA,
        _RESTORED,
        {"file_state": FileState.ERASED.value},
        {"file_state": FileState.RETAINED.value},
    ],
    ids=["to «Papelera»", "restored", "erased", "retained"],
)
def test_a_half_sent_change_of_a_files_state_goes_up_whole_in_the_next_exchange(
    world: World, nadia: Desk, kurt: Computer, change: "Mapping[str, JsonValue]"
) -> None:
    act = nadia.save("change_file_state", nadia.computer.record("CardMedium", **change))
    world.store.cut_next_write = True
    nadia.send()

    _exchange_later(world, nadia)

    # PACHA showed the file in its new state, so no exchange undoes the act (UC-10 E2, V7.1).
    assert nadia.told == [None]
    assert nadia.waiting() == []
    assert _received(kurt) == act


def test_a_half_sent_restore_waits_for_a_store_that_is_full_by_the_next_exchange(
    world: World, nadia: Desk, kurt: Computer
) -> None:
    act = nadia.save("change_file_state", nadia.computer.record("CardMedium", **_RESTORED))
    world.store.cut_next_write = True
    nadia.send()
    world.store.refuse = lambda: CloudStoreFullError("no room is left")
    _exchange_later(world, nadia)
    while_full = nadia.waiting()
    world.store.refuse = None

    _exchange_later(world, nadia)

    # PACHA already answered that it saved the act, so the act waits as an answer does (CE-4).
    assert while_full == act
    assert _received(kurt) == act


@pytest.mark.parametrize(
    ("kind", "body", "is_placement"),
    [
        ("KeptAnswer", _IN_PAPELERA, False),
        ("CardMedium", {"file_state": FileState.LOST.value}, False),
        ("CardMedium", {**_IN_PAPELERA, "act": "send_sequence_to_repair"}, False),
        ("CardMedium", _IN_PAPELERA, True),
    ],
    ids=["another type", "a lost mark", "a repair", "a clock correction"],
)
def test_a_half_sent_record_of_another_act_goes_back(
    world: World,
    nadia: Desk,
    kind: str,
    body: "Mapping[str, JsonValue]",
    *,
    is_placement: bool,
) -> None:
    record = nadia.computer.record(kind, **body)
    if is_placement:
        # A move or a correction copies the state and names the record that it supersedes (MC9).
        earlier = new_record_id(world.clock.now())
        record = record.model_copy(update={"superseded_record": earlier})
    nadia.save("take_batch", record)
    world.store.cut_next_write = True
    nadia.send()

    _exchange_later(world, nadia)

    assert nadia.waiting() == []
    assert world.store.files == {}


def test_a_half_sent_act_goes_back_when_only_some_of_its_records_change_a_files_state(
    world: World, nadia: Desk
) -> None:
    nadia.save(
        "take_batch",
        nadia.computer.record("CardMedium", **_IN_PAPELERA),
        nadia.computer.record("Sequence"),
    )
    world.store.cut_next_write = True
    nadia.send()

    _exchange_later(world, nadia)

    # An act goes back whole or not at all, so no other computer reads a part of it.
    assert nadia.waiting() == []
    assert world.store.files == {}


@pytest.mark.parametrize("answer_of_the_store", [CloudStoreRefusedError, StoredFileMissingError])
def test_a_part_that_the_store_does_not_delete_stops_no_exchange(
    world: World,
    nadia: Desk,
    monkeypatch: pytest.MonkeyPatch,
    answer_of_the_store: type[CloudStoreError],
) -> None:
    nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.cut_next_write = True
    nadia.send()

    def refuse(path: str) -> None:
        raise answer_of_the_store(path)

    monkeypatch.setattr(world.store, "remove_file", refuse)
    _exchange_later(world, nadia)
    answer = nadia.save("record_answer", nadia.computer.record())
    world.advance(15)
    nadia.computer.synchronise()

    assert answer[0].identifier in {a.record.identifier for a in nadia.computer.arrived()}


def test_another_file_at_the_place_of_her_unfinished_upload_stays_in_the_store(
    world: World, nadia: Desk, kurt: Computer
) -> None:
    kurt.outbox.append(kurt.record())
    kurt.synchronise()
    ((_, another),) = world.store.files.items()
    nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.cut_next_write = True
    before = set(world.store.files)
    nadia.send()
    (place,) = set(world.store.files) - before
    world.store.files[place] = another

    _exchange_later(world, nadia)

    assert nadia.computer.outbox.size() == 0
    assert world.store.files[place] == another


def test_an_act_whose_whole_file_the_store_holds_counts_as_sent(
    world: World, nadia: Desk, kurt: Computer, monkeypatch: pytest.MonkeyPatch
) -> None:
    take = nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.lose_next_answer = True
    nadia.send()
    written: list[str] = []
    monkeypatch.setattr(world.store, "write_file", lambda path, _: written.append(path))

    _exchange_later(world, nadia)

    assert nadia.told == [None]
    assert nadia.waiting() == []
    # The file never goes up a second time, and the log counts it as sent (D-583).
    assert not written
    assert nadia.computer.store.last_send(nadia.computer.key) == world.clock.now()
    assert _sent_in_the_last_exchange(nadia) == (1, 1)
    assert _received(kurt) == take


def test_only_a_file_whose_upload_began_is_looked_for_in_the_store(
    world: World, nadia: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.store.refuse = lambda: CloudStoreFullError("no room is left")
    for _ in range(2):
        nadia.save("record_answer", nadia.computer.record())
        world.advance(15)
        nadia.computer.synchronise()
    looked_for: list[str] = []
    read = world.store.read_file

    def read_and_note(path: str) -> bytes:
        looked_for.append(path)
        return read(path)

    monkeypatch.setattr(world.store, "read_file", read_and_note)
    nadia.computer.synchronise()

    # The second file waits behind the first, which the store refused, so no upload of it began.
    assert len(nadia.computer.outbox.unconfirmed_uploads()) == 1
    assert len(looked_for) == 1


@pytest.mark.parametrize("fault", [_go_silent, _stop_halfway, _lose_the_answer])
def test_an_answer_is_never_taken_back(
    world: World, nadia: Desk, kurt: Computer, fault: Callable[[HalfWritingStore], None]
) -> None:
    answer = nadia.save("record_answer", nadia.computer.record())
    owed = nadia.sends.owed
    fault(world.store)
    nadia.send()
    while_silent = nadia.waiting()

    world.store.unreachable = False
    world.advance(15)
    nadia.computer.synchronise()

    assert not owed
    assert while_silent == answer
    assert _received(kurt) == answer


def test_the_answer_comes_before_the_files_of_the_others(nadia: Desk, kurt: Computer) -> None:
    kurt.append()
    kurt.synchronise()
    nadia.save("take_batch", nadia.computer.record("Take"))
    arrived_when_told: list[int] = []

    send_held(
        nadia.sends,
        lambda: nadia.computer.synchronise(SynchronisationTrigger.URGENT_ACT),
        lambda _: arrived_when_told.append(len(nadia.computer.arrived())),
    )

    # An urgent act waits only for its own confirmation (UC-10).
    assert arrived_when_told == [0]
    assert len(nadia.computer.arrived()) == 2


@pytest.mark.parametrize(
    ("refusal", "writes"),
    [
        (CloudStoreFullError("no room is left"), StoreWrites.FULL),
        (CloudStoreRefusedError("permission denied"), StoreWrites.REFUSED),
    ],
    ids=["full", "refused"],
)
def test_a_store_that_takes_no_write_gives_her_act_back_and_keeps_her_answer_waiting(
    world: World, nadia: Desk, kurt: Computer, refusal: CloudStoreError, writes: StoreWrites
) -> None:
    answer = nadia.save("record_answer", nadia.computer.record())
    nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.refuse = lambda: refusal

    nadia.send()

    # Every act but her answers, flags and messages saves nothing meanwhile (UC-10 E3.1, D-594).
    assert nadia.told == [NeverReached(writes)]
    assert nadia.waiting() == answer
    world.store.refuse = None
    world.advance(15)
    nadia.computer.synchronise()
    assert _received(kurt) == answer


def test_a_restore_that_a_full_store_refuses_goes_back(world: World, nadia: Desk) -> None:
    nadia.save("change_file_state", nadia.computer.record("CardMedium", **_RESTORED))
    world.store.refuse = lambda: CloudStoreFullError("no room is left")

    nadia.send()

    # The local API answers that the act needs the cloud, so the photo stays in «Papelera» (B2).
    assert nadia.told == [NeverReached(StoreWrites.FULL)]
    assert nadia.waiting() == []


def test_a_full_store_gives_back_an_act_behind_the_file_that_it_refused(
    world: World, nadia: Desk
) -> None:
    answer = nadia.save("record_answer", nadia.computer.record())
    world.store.refuse = lambda: CloudStoreFullError("no room is left")
    nadia.computer.synchronise()
    world.advance(1)
    nadia.save("take_batch", nadia.computer.record("Take"))

    nadia.send()

    # The older file goes up first, and the store refuses it, so no upload of the take began.
    assert nadia.told == [NeverReached(StoreWrites.FULL)]
    assert nadia.waiting() == answer


@pytest.mark.parametrize("refusal", [CloudStoreFullError, CloudStoreRefusedError])
def test_an_act_of_the_reserve_waits_for_a_store_that_takes_no_write(
    world: World, nadia: Desk, kurt: Computer, refusal: type[CloudStoreError]
) -> None:
    revocation = nadia.save("revoke_computer_key", nadia.computer.record("ComputerKeyRevocation"))
    world.store.refuse = lambda: refusal("the store takes no write")
    nadia.send()

    # The store then falls silent, which takes no act back that PACHA said it had saved.
    world.store.unreachable = True
    _exchange_later(world, nadia)
    while_silent = nadia.waiting()
    world.store.unreachable, world.store.refuse = False, None
    _exchange_later(world, nadia)

    # A security act always goes through, once the store takes its file (UC-10 E3.1, D-891).
    assert nadia.told == [None]
    assert while_silent == revocation
    assert _received(kurt) == revocation


def test_an_act_of_the_reserve_goes_back_when_the_store_falls_silent(
    world: World, nadia: Desk
) -> None:
    nadia.save("revoke_computer_key", nadia.computer.record("ComputerKeyRevocation"))
    world.store.unreachable = True

    nadia.send()

    # The reserve is room in a full store, so it helps no act against a silent one (CE-4).
    assert nadia.told == [NeverReached(writes=None)]
    assert nadia.waiting() == []


def test_only_the_reserve_left_gives_her_act_back_and_sends_the_act_of_the_reserve(
    world: World, kurt: Computer
) -> None:
    room = FakeRoom(ROOMY)
    nadia = Desk(world.computer("nadia", room=RoomWatchParts(room)))
    revocation = nadia.save("revoke_computer_key", nadia.computer.record("ComputerKeyRevocation"))
    nadia.save("take_batch", nadia.computer.record("Take"))
    room.reading = RESERVE_LEFT

    nadia.send()

    # The store counts as full for every act but those of the reserve (UC-10 E3.1, D-891).
    assert nadia.told == [NeverReached(StoreWrites.RESERVE_ONLY)]
    assert _received(kurt) == revocation


def test_a_refused_write_whose_file_the_store_holds_whole_counts_as_sent(
    world: World, nadia: Desk, kurt: Computer, monkeypatch: pytest.MonkeyPatch
) -> None:
    take = nadia.save("take_batch", nadia.computer.record("Take"))
    write = world.store.write_file

    def write_then_refuse(path: str, content: bytes) -> None:
        write(path, content)
        message = "the drive refuses to set the file's time"
        raise CloudStoreRefusedError(message)

    monkeypatch.setattr(world.store, "write_file", write_then_refuse)
    nadia.send()

    # Another file under the same number would stop her later exchanges (UC-10 E12).
    assert nadia.told == [None]
    assert nadia.waiting() == []
    assert _sent_in_the_last_exchange(nadia) == (1, 1)
    assert _received(kurt) == take


def test_an_act_stays_unknown_when_the_store_falls_silent_after_it_refused_the_write(
    world: World, nadia: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    take = nadia.save("take_batch", nadia.computer.record("Take"))

    def refuse_then_go_silent(path: str, content: bytes) -> None:
        del path, content  # The drive refuses whatever file comes.
        world.store.unreachable = True
        message = "permission denied"
        raise CloudStoreRefusedError(message)

    monkeypatch.setattr(world.store, "write_file", refuse_then_go_silent)
    nadia.send()
    while_silent = nadia.waiting()
    world.store.unreachable = False
    _exchange_later(world, nadia)

    # Only the store could tell whether it kept the file, so the next exchange asks (UC-01 E9).
    assert nadia.told == [None]
    assert while_silent == take
    assert nadia.waiting() == []
    assert world.store.files == {}


def test_a_file_that_the_store_holds_with_a_blanked_line_counts_as_sent(world: World) -> None:
    nadia, kurt = Desk(member_in(world, "nadia")), member_in(world, "kurt")
    greta = member_in(world, "greta", coordinator=True)
    message = nadia.computer.record("Message", text="the ridge path")
    nadia.save("record_answer", nadia.computer.record())
    nadia.save("write_message", message)
    take = nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.lose_next_answer = True
    nadia.send()
    exchange(world, kurt, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    blanked = dict(world.store.files)

    for _ in range(3):
        exchange(world, nadia.computer)
    exchange(world, kurt)

    # Every computer goes on counting the file (D-953), so the take stays and no second file goes
    # up under its number, which would stop her exchanges with KeyFilesNotRemembered (UC-10 E12).
    assert nadia.waiting() == []
    assert blanked.items() <= world.store.files.items()
    assert texts_in(world, "the ridge path") == []
    assert held_texts(kurt, "the ridge path") == 0
    assert answers_on(kurt) == answers_on(nadia.computer) == 1
    for computer in (nadia.computer, kurt):
        assert take[0].identifier in {each.record.identifier for each in computer.arrived()}


def test_a_file_that_cannot_be_written_again_still_says_that_the_act_went_back(
    world: World, nadia: Desk, kurt: Computer, monkeypatch: pytest.MonkeyPatch
) -> None:
    answer = nadia.save("record_answer", nadia.computer.record())
    nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.refuse = lambda: CloudStoreFullError("no room is left")

    def fail(outgoing: Outgoing, files: tuple[SentFile, ...]) -> None:
        del outgoing  # The secure store gives no signer, whichever computer asks.
        if files:
            message = "the secure store is locked"
            raise OSError(message)

    with monkeypatch.context() as patched:
        patched.setattr(Outgoing, "write_again", fail)
        with pytest.raises(OSError, match="locked"):
            nadia.send()

    # The act left the outbox before the failure, and the next exchange packs her answer again.
    assert nadia.told == [NeverReached(StoreWrites.FULL)]
    world.store.refuse = None
    world.advance(15)
    nadia.computer.synchronise()
    assert _received(kurt) == answer


def test_the_next_exchange_drops_the_rows_that_a_failing_module_kept(
    world: World, nadia: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The module of this world handles the records of one type.
    (take,) = nadia.save("take_batch", nadia.computer.record("Answer"))
    world.store.unreachable = True
    with monkeypatch.context() as patched:
        patched.setattr(nadia.computer.collector, "handle", _fail_to_handle)
        nadia.send()
    world.store.unreachable = False

    _exchange_later(world, nadia)

    # No act goes back in this exchange, so the line that the outbox kept is what drops the rows.
    handled = [(each.identifier, each.verdict) for each, _ in nadia.computer.collector.handled]
    assert handled == [(take.identifier, None), (take.identifier, Verdict.NOT_COUNTED)]


def _fail_to_handle(record: Record, arrival: object) -> None:
    del record, arrival  # The module's file is locked for every record.
    message = "the module's file is locked"
    raise OSError(message)


def test_an_act_waits_when_the_store_answers_that_it_lacks_the_folder(
    world: World, nadia: Desk, kurt: Computer, monkeypatch: pytest.MonkeyPatch
) -> None:
    take = nadia.save("take_batch", nadia.computer.record("Take"))

    def lack(folder: str) -> None:
        raise StoredFileMissingError(folder)

    with monkeypatch.context() as patched:
        patched.setattr(world.store, "list_files", lack)
        nadia.send()
    waiting = nadia.waiting()
    world.store.unreachable = True
    _exchange_later(world, nadia)
    world.store.unreachable = False
    _exchange_later(world, nadia)

    # The store neither fell silent nor refused a write, so the act waits like any record, and a
    # later silence no longer takes it back.
    assert nadia.told == [None]
    assert waiting == take
    assert _received(kurt) == take


def test_an_act_waits_when_the_exchange_must_first_ask_for_a_new_key(
    nadia: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    # An outbox restored from a backup does not remember the files it sent after it (UC-10 E12).
    monkeypatch.setattr(nadia.computer.outbox, "remembers_sending", lambda _: False)
    take = nadia.save("take_batch", nadia.computer.record("Take"))

    with pytest.raises(KeyFilesNotRemembered):
        nadia.send()

    assert nadia.told == [None]
    assert nadia.waiting() == take
    assert not nadia.sends.owed


def test_a_new_act_goes_up_in_the_exchange_that_takes_an_earlier_one_back(
    world: World, nadia: Desk, kurt: Computer
) -> None:
    nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.cut_next_write = True
    nadia.send()
    second = nadia.save("take_batch", nadia.computer.record("Take"))

    world.advance(1)
    nadia.send()

    assert nadia.told == [None, None]
    assert _received(kurt) == second


@pytest.mark.parametrize("operation", ["record_answer", "list_offered_batches"])
def test_a_call_that_saves_no_act_owes_no_send_while_an_earlier_act_is_unknown(
    world: World, nadia: Desk, operation: str
) -> None:
    nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.cut_next_write = True
    nadia.send()

    nadia.save(operation)

    assert not nadia.sends.owed


def test_the_answer_names_the_act_of_the_call_and_no_other_act_taken_back(nadia: Desk) -> None:
    other = nadia.computer.record("Take")
    sends = ActSends(nadia.computer.outbox)
    with sends.act_of("take_batch", {}):
        nadia.computer.outbox.append(nadia.computer.record("Take"))

    send_held(sends, lambda: _end_with(sends, other), nadia.told.append)

    assert nadia.told == [None]


@pytest.mark.parametrize(
    ("meanwhile", "of_the_second"),
    [
        pytest.param(_go_silent, NeverReached(writes=None), id="the store falls silent"),
        pytest.param(lambda _: None, None, id="the store answers"),
    ],
)
def test_one_exchange_tells_every_act_that_is_held(
    world: World,
    nadia: Desk,
    monkeypatch: pytest.MonkeyPatch,
    meanwhile: Callable[[HalfWritingStore], None],
    of_the_second: NeverReached | None,
) -> None:
    told: list[tuple[str, NeverReached | None]] = []
    nadia.save("take_batch", nadia.computer.record("Take"))
    nadia.sends.hold(lambda why: told.append(("first", why)))
    send = Outgoing.send

    def send_then_fail(outgoing: Outgoing, path: Path) -> None:
        send(outgoing, path)
        message = "the outbox's file is locked"
        raise OSError(message)

    with monkeypatch.context() as patched:
        patched.setattr(Outgoing, "send", send_then_fail)
        with pytest.raises(OSError, match="locked"):
            nadia.computer.synchronise()
    # The store holds the first take, so nothing refuses the second one meanwhile (UC-01 E9).
    nadia.sends.refuse_on_undecided("take_batch", {})
    nadia.save("take_batch", nadia.computer.record("Take"))
    nadia.sends.hold(lambda why: told.append(("second", why)))

    meanwhile(world.store)
    world.advance(1)
    nadia.computer.synchronise()

    assert sorted(told, key=lambda each: each[0]) == [("first", None), ("second", of_the_second)]
    assert not nadia.sends.holds


def test_a_call_that_marked_no_act_gives_nothing_to_hold(nadia: Desk) -> None:
    assert nadia.sends.hold(nadia.told.append) is None
    assert not nadia.sends.holds


def _end_with(sends: ActSends, taken_back: Record) -> None:
    sends.acts_taken_back({taken_back.identifier: NeverReached(writes=None)})
    sends.send_ended()


def test_a_second_send_of_an_exchange_changes_no_answer(nadia: Desk) -> None:
    nadia.save("take_batch", nadia.computer.record("Take"))
    nadia.send()

    nadia.computer.synchronise()

    assert nadia.told == [None]


@pytest.mark.parametrize(
    "operation",
    [
        "anonymise_person",
        "cancel_inference_run",
        "connect_epicollect_project",
        "create_person",
        "delete_model",
        "delete_person",
        "delete_retired_weight_files",
        "disconnect_epicollect_project",
        "make_computer_key",
        "pack_bundles",
        "register_computer_key",
        "remove_misplaced_copy",
        "remove_sequence_from_batch",
        "replace_epicollect_client_app",
        "retry_inference_run",
        "sign_up",
    ],
)
def test_an_act_that_changed_more_than_records_waits_for_the_next_exchange(
    world: World, nadia: Desk, operation: str
) -> None:
    made = nadia.save(operation, nadia.computer.record("Person"))
    world.store.unreachable = True

    nadia.computer.synchronise()

    assert nadia.waiting() == made


@pytest.mark.parametrize(
    ("operation", "needed"),
    [
        ("take_batch", True),
        ("escalate_fields", True),
        ("record_sequence_answers", False),
        ("write_message", False),
        ("import_card", False),
        ("synchronise", False),
    ],
)
def test_the_table_of_a_silent_store_says_which_acts_need_their_send(
    operation: str, *, needed: bool
) -> None:
    assert needs_its_send(operation, {}) is needed


@pytest.mark.parametrize(
    ("recorded_as", "waiting"),
    [
        pytest.param(None, 0, id="a change of her alone"),
        pytest.param(MATEO, 1, id="a join with the entry of Mateo"),
    ],
)
def test_a_change_of_a_person_outlives_a_silent_store_only_when_it_joins_her_to_an_entry(
    world: World, nadia: Desk, recorded_as: PersonId | None, waiting: int
) -> None:
    made = {**no_changes(), "recorded_as": recorded_as}
    arguments = {"changes": PersonChanges.model_validate(made)}
    nadia.save("update_person", nadia.computer.record("Person"), arguments=arguments)
    world.store.unreachable = True

    nadia.computer.synchronise()

    # The entry's contact left this computer with the join, and no record gives it again (D-770).
    assert len(nadia.waiting()) == waiting


def test_an_act_left_by_a_power_cut_before_its_send_is_decided_by_the_next_exchange(
    world: World, nadia: Desk
) -> None:
    nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.unreachable = True

    # PACHA stopped before the send, so the clock's first exchange decides the act.
    nadia.computer.synchronise(SynchronisationTrigger.CLOCK)

    assert nadia.waiting() == []


def test_an_unknown_act_stays_unknown_while_the_store_is_silent(world: World, nadia: Desk) -> None:
    take = nadia.save("take_batch", nadia.computer.record("Take"))
    world.store.cut_next_write = True
    nadia.send()
    world.store.unreachable = True

    _exchange_later(world, nadia)

    assert nadia.waiting() == take
    assert nadia.computer.outbox.undecided_acts() != []


def test_a_silence_after_the_send_takes_nothing_back(
    world: World, nadia: Desk, kurt: Computer, monkeypatch: pytest.MonkeyPatch
) -> None:
    take = nadia.save("take_batch", nadia.computer.record("Take"))
    write = world.store.write_file

    def write_then_go_silent(path: str, content: bytes) -> None:
        write(path, content)
        world.store.unreachable = True

    monkeypatch.setattr(world.store, "write_file", write_then_go_silent)
    nadia.send()
    monkeypatch.setattr(world.store, "write_file", write)
    world.store.unreachable = False

    assert nadia.told == [None]
    assert _received(kurt) == take
