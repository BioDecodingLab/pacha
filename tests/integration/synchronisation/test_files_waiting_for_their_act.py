"""How a record file waits for the act that took a text out of it (rules BL6 and BL9; UC-10 V7.5).

A blanked file counts only with a coordinator's act that counts, and a file without one waits a day.
Olga's computer is new in each scene, so it never held the original; Nadia's computer sent it.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record, decode_record
from pacha.synchronisation.exchange_store import FileState
from pacha.synchronisation.file_parts import record_lines_of
from pacha.synchronisation.records import WITNESS_RECORD
from pacha.synchronisation.witnesses import CoordinatorRoles
from tests.support.blanked_records import (
    CountsAfterGrant,
    RefusesSome,
    after_an_update,
    answers_on,
    blank_in_store,
    erasure_of,
    exchange,
    files_in,
    held_texts,
    member_in,
    refuse_later,
    save,
    sent,
    take_out,
    texts_in,
)
from tests.support.bundles import ReadingStore
from tests.support.exchange_world import PERSON, Computer, Registry, World, world_in
from tests.support.store_changes import NetworkListing

_PHONE: Final = "the owner's phone is 555 0101"
_HOUSE: Final = "the owner's house is no. 0202"
_DAY: Final = 24 * 60


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path, ReadingStore()) as world:
        yield world


def _waiting(computer: Computer) -> list[str]:
    return files_in(computer, FileState.WAITING_FOR_ACT)


def _rejected(computer: Computer) -> list[str]:
    return files_in(computer, FileState.REJECTED)


def _blanked_without_act(world: World, sender: Computer, text: str = _PHONE) -> str:
    """Send a file with two answers and a message, take the text out, and give the file's path."""
    (message,) = sent(world, sender, text)
    (path,) = texts_in(world, text)
    blank_in_store(world, path, message)
    return path


# The store's copy changes --------------------------------------------------------------------


@pytest.mark.parametrize("days", [0, 2], ids=["while its copy waits", "after its copy's day"])
def test_an_original_put_back_at_the_path_of_its_blanked_copy_counts(
    world: World, days: int
) -> None:
    (message,) = sent(world, member_in(world, "nadia"), _PHONE)
    (path,) = texts_in(world, _PHONE)
    whole = world.store.files[path]
    blank_in_store(world, path, message)
    olga = member_in(world, "olga")
    exchange(world, olga)
    world.advance(days * _DAY)
    exchange(world, olga)
    before = answers_on(olga)
    world.store.files[path] = whole

    exchange(world, olga)

    assert (before, answers_on(olga), _rejected(olga)) == (0, 2, [])


def test_a_computer_reads_a_changed_copy_of_the_same_size_again(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    phone, house = sent(world, nadia, _PHONE, _HOUSE)
    exchange(world, greta)
    (path,) = texts_in(world, _PHONE)
    whole = world.store.files[path]
    save(greta, erasure_of(greta, house))
    exchange(world, greta)
    named = world.store.files[path]
    world.store.files[path] = whole
    blank_in_store(world, path, phone)
    olga = member_in(world, "olga", changes=NetworkListing(world.store))
    exchange(world, olga)
    before = answers_on(olga)
    same_size = len(world.store.files[path]) == len(named)
    world.store.files[path] = named

    exchange(world, olga)

    assert (same_size, before, answers_on(olga)) == (True, 0, 2)


def test_a_holder_whose_tables_were_replaced_uploads_the_original_after_the_day(
    world: World,
) -> None:
    nadia = member_in(world, "nadia")
    _blanked_without_act(world, nadia)
    updated = after_an_update(world, nadia)
    exchange(world, updated)
    at_first = texts_in(world, _PHONE)
    world.advance(_DAY)

    exchange(world, updated, updated, updated)

    assert (at_first, len(texts_in(world, _PHONE)), answers_on(updated)) == ([], 1, 2)


def test_an_original_goes_up_once_its_waiting_copy_left_the_store(world: World) -> None:
    nadia = member_in(world, "nadia")
    path = _blanked_without_act(world, nadia)
    again = path.replace("-0001", "-0001-again")
    world.store.files[again] = world.store.files.pop(path)
    exchange(world, nadia, nadia)
    while_it_waits = texts_in(world, _PHONE)
    del world.store.files[again]

    exchange(world, nadia, nadia)

    assert (while_it_waits, len(texts_in(world, _PHONE))) == ([], 1)


# The day of each act -------------------------------------------------------------------------


def test_a_blanked_copy_that_comes_back_after_it_left_the_store_waits_a_day_of_its_own(
    world: World,
) -> None:
    nadia = member_in(world, "nadia")
    path = _blanked_without_act(world, nadia)
    exchange(world, nadia)
    copy = world.store.files.pop(path)
    # A day later the original goes up into another day's folder, so nothing whole takes the path.
    world.advance(_DAY)
    exchange(world, nadia)
    world.advance(10 * _DAY)
    world.store.files[path] = copy

    exchange(world, nadia)

    assert _rejected(nadia) == []


def test_a_second_line_blanked_after_a_rejection_waits_a_day_of_its_own(world: World) -> None:
    phone, house = sent(world, member_in(world, "nadia"), _PHONE, _HOUSE)
    (path,) = texts_in(world, _PHONE)
    blank_in_store(world, path, phone)
    olga = member_in(world, "olga")
    exchange(world, olga)
    world.advance(_DAY)
    exchange(world, olga)
    after_a_day = _rejected(olga)
    blank_in_store(world, path, house)

    exchange(world, olga)

    assert (after_a_day, _rejected(olga), _waiting(olga)) == ([path], [], [path])


def test_the_day_of_a_waiting_file_goes_on_after_its_copy_left_the_store(world: World) -> None:
    path = _blanked_without_act(world, member_in(world, "nadia"))
    olga = member_in(world, "olga")
    exchange(world, olga)
    del world.store.files[path]
    exchange(world, olga)
    world.advance(_DAY)

    exchange(world, olga)

    assert _rejected(olga) == [path]


# The place of a waiting file in its series ---------------------------------------------------


def _second_file_and_its_rival(world: World) -> tuple[str, bytes, dict[str, bytes]]:
    """Give Nadia's second file, and another first file of her key that the second does not name.

    A computer restored from a backup writes such a file, since it numbers its files again. The
    store holds none of them, so each test brings them in the order that it needs.
    """
    nadia = member_in(world, "nadia")
    sent(world, nadia, "the first file")
    sent(world, nadia, _PHONE)
    ((path, second),) = take_out(world, _PHONE).items()
    world.store.files.clear()
    sent(world, member_in(world, "restored", signer=nadia.signer), _HOUSE)
    return path, second, take_out(world, _HOUSE)


@pytest.mark.parametrize("beside_the_original", [False, True], ids=["alone", "beside the original"])
def test_a_waiting_file_that_names_another_predecessor_is_rejected(
    world: World, *, beside_the_original: bool
) -> None:
    path, second, rival = _second_file_and_its_rival(world)
    olga = member_in(world, "olga")
    if beside_the_original:
        world.store.files[path] = second
        exchange(world, olga)
    copy = path.replace(".jsonl", " (1).jsonl")
    world.store.files[copy] = second
    (message,) = (item for item in _records_of(world, copy) if item.type == "Message")
    blank_in_store(world, copy, message)
    exchange(world, olga)
    waited = _waiting(olga)
    world.store.files.update(rival)

    exchange(world, olga, olga)

    rejected = {copy, path} if beside_the_original else {copy}
    assert (waited, set(_rejected(olga)), answers_on(olga)) == ([copy], rejected, 2)


@pytest.mark.parametrize("waits_first", [True, False], ids=["it came first", "it came second"])
def test_a_file_that_waits_rejects_a_next_file_that_names_another_one(
    world: World, *, waits_first: bool
) -> None:
    path, second, rival = _second_file_and_its_rival(world)
    world.store.files.update(rival)
    (first,) = rival
    (message,) = (item for item in _records_of(world, first) if item.type == "Message")
    blank_in_store(world, first, message)
    blanked = world.store.files.pop(first)
    olga = member_in(world, "olga")
    for name, content in sorted(
        [(first, blanked), (path, second)], key=lambda file: (file[0] == first) is not waits_first
    ):
        world.store.files[name] = content
        exchange(world, olga)

    assert (_waiting(olga), _rejected(olga), answers_on(olga)) == ([first], [path], 0)


def test_a_file_that_waits_for_its_act_is_not_missing_from_its_series(world: World) -> None:
    nadia = member_in(world, "nadia")
    path = _blanked_without_act(world, nadia)
    sent(world, nadia, _HOUSE)
    olga = member_in(world, "olga")

    exchange(world, olga)

    assert (_waiting(olga), answers_on(olga), olga.store.missing_files()) == ([path], 2, [])


def _records_of(world: World, path: str) -> list[Record]:
    return [decode_record(line) for line in record_lines_of(world.store.files[path])]


# Where the act may lie -----------------------------------------------------------------------


def test_a_file_that_holds_a_message_and_its_erasure_counts(world: World) -> None:
    greta = member_in(world, "greta", coordinator=True)
    message = greta.record("Message", text=_PHONE)
    save(greta, message, greta.record("Answer", value=1), erasure_of(greta, message))
    exchange(world, greta, greta)
    olga = member_in(world, "olga")

    exchange(world, olga)

    assert (texts_in(world, _PHONE), answers_on(olga)) == ([], 1)


def test_an_act_that_counts_brings_a_file_back_after_a_refused_one(world: World) -> None:
    check = RefusesSome()
    world.acts = check
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    (path,) = texts_in(world, _PHONE)
    exchange(world, greta)
    refused = erasure_of(greta, message)
    check.refused.add(refused.identifier)
    save(greta, refused)
    exchange(world, greta)
    save(nadia, nadia.record("Answer", value=3))
    exchange(world, nadia)
    blank_in_store(world, path, message)
    olga = member_in(world, "olga")
    exchange(world, olga)
    # The answer of Nadia's later file counts, although her first file was tried and left again.
    before = (_waiting(olga), answers_on(olga))
    save(greta, erasure_of(greta, message))
    exchange(world, greta)

    exchange(world, olga)

    assert (before, _waiting(olga), answers_on(olga)) == (([path], 1), [], 3)


def test_a_file_waits_while_the_file_that_holds_its_act_waits(world: World) -> None:
    check = RefusesSome()
    world.acts = check
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (phone,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    house = greta.record("Message", text=_HOUSE)
    save(greta, erasure_of(greta, phone), house)
    exchange(world, greta)
    refused = erasure_of(greta, house)
    check.refused.add(refused.identifier)
    save(greta, refused)
    exchange(world, greta)
    (path,) = texts_in(world, _HOUSE)
    blank_in_store(world, path, house)
    olga = member_in(world, "olga")

    exchange(world, olga)
    at_first = (len(_waiting(olga)), answers_on(olga))
    world.advance(_DAY)
    exchange(world, olga)

    assert (at_first, len(_rejected(olga)), answers_on(olga)) == ((2, 0), 2, 0)


def test_a_file_waits_when_the_role_of_its_act_lies_in_a_file_that_waits(world: World) -> None:
    check = CountsAfterGrant()
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    house = nadia.record("Message", text=_HOUSE)
    save(nadia, house, nadia.record("RoleGrant", person="Greta"))
    exchange(world, nadia)
    (path,) = texts_in(world, _HOUSE)
    (phone,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    refused = erasure_of(greta, house)
    check.refused.add(refused.identifier)
    world.acts = check
    save(greta, erasure_of(greta, phone), refused)
    exchange(world, greta)
    blank_in_store(world, path, house)
    olga = member_in(world, "olga")

    exchange(world, olga)

    assert (len(_waiting(olga)), answers_on(olga)) == (2, 0)


def test_the_last_act_brings_back_each_file_whose_act_lay_in_the_next_one(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (phone,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    house = greta.record("Message", text=_HOUSE)
    save(greta, erasure_of(greta, phone), house)
    exchange(world, greta)
    save(greta, erasure_of(greta, house))
    exchange(world, greta)
    (last,) = (path for path in world.store.files if path.endswith("-0002.jsonl"))
    last_act = world.store.files.pop(last)
    olga = member_in(world, "olga")
    exchange(world, olga)
    world.advance(_DAY)
    exchange(world, olga)
    after_a_day = (len(_rejected(olga)), answers_on(olga))
    world.store.files[last] = last_act

    exchange(world, olga)

    assert (after_a_day, _rejected(olga), answers_on(olga)) == ((2, 0), [], 2)


# An act in a file that no check passed yet ---------------------------------------------------


class _KeyInAFile(Registry):
    """Gives one key only to a computer on which the record that registers the key arrived.

    The chain of trust of a real computer learns each key from such a record (D-600).
    """

    def __init__(self) -> None:
        super().__init__()
        self.late: ComputerKeyId | None = None
        self.reader: Computer | None = None

    def public_key_of(self, key: ComputerKeyId) -> bytes | None:
        """Give a registered key, and the late one only after its record arrived."""
        known = self.reader is not None and _has_arrived(self.reader, "Registration")
        return super().public_key_of(key) if key != self.late or known else None


@dataclass
class _RoleInAFile(CoordinatorRoles):
    """Knows the coordinator only once the record that grants the role arrived on a computer."""

    reader: Computer | None = None

    def is_coordinator(self, person: PersonId, at: object) -> bool:
        """Tell whether the grant arrived, whatever the person and the instant."""
        del person, at
        return self.reader is not None and _has_arrived(self.reader, "RoleGrant")

    def was_coordinator(self, person: PersonId, by: object) -> bool:
        """Tell whether the grant arrived, whatever the person and the instant."""
        return self.is_coordinator(person, by)


def _has_arrived(computer: Computer, kind: str) -> bool:
    return any(item.record.type == kind for item in computer.arrived())


def test_a_blanked_file_that_registers_the_key_of_its_act_counts_with_the_act(
    world: World,
) -> None:
    registry = world.registry = _KeyInAFile()
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = nadia.record("Message", text=_PHONE)
    save(nadia, message, nadia.record("Answer", value=1), nadia.record("Registration"))
    exchange(world, nadia, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    olga = member_in(world, "olga")
    registry.late, registry.reader = greta.key, olga

    exchange(world, olga)

    assert (_waiting(olga), answers_on(olga)) == ([], 1)


def test_a_blanked_file_that_makes_a_witness_of_its_act_counts_with_the_act(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    lena = member_in(world, "lena")
    message = nadia.record("Message", text=_PHONE)
    save(nadia, message, nadia.record("Answer", value=1), nadia.record("RoleGrant"))
    exchange(world, nadia, greta)
    save(greta, erasure_of(greta, message))
    world.silence_notaries()
    exchange(world, greta)
    world.silence_notaries(silent=False)
    (path,) = texts_in(world, _PHONE)
    blank_in_store(world, path, message)
    (act_file,) = greta.store.files_in(FileState.WAITING_FOR_STAMPS)
    received_at = world.clock.now().isoformat()
    save(lena, lena.record(WITNESS_RECORD, file=act_file.fingerprint, received_at=received_at))
    exchange(world, lena)
    roles = _RoleInAFile()
    olga = member_in(world, "olga", coordinators=roles, named_holders={lena.key: PERSON})
    roles.reader = olga

    exchange(world, olga)

    assert (_waiting(olga), answers_on(olga)) == ([], 1)


def test_a_waiting_file_that_does_not_read_stops_no_exchange(world: World) -> None:
    path = _blanked_without_act(world, member_in(world, "nadia"))
    stranger = member_in(world, "stranger", register=False)
    sent(world, stranger, _HOUSE)
    (unknown,) = texts_in(world, _HOUSE)
    broken = world.store.files[unknown].replace(b'"type":"Message"', b'"type":Message')
    world.store.files[unknown] = broken
    olga = member_in(world, "olga")

    exchange(world, olga)

    assert (_waiting(olga), files_in(olga, FileState.WAITING_FOR_KEY)) == ([path], [unknown])


def test_an_act_that_names_no_record_stops_no_exchange(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    save(greta, greta.record("MessageErasure", message="nobody"), erasure_of(greta, message))

    exchange(world, greta, nadia)

    assert (held_texts(nadia, _PHONE), answers_on(nadia)) == (0, 2)


# The acts that count no longer ---------------------------------------------------------------


@pytest.mark.parametrize("updated", [False, True], ids=["same tables", "replaced tables"])
def test_a_file_taken_already_blanked_keeps_its_records_when_its_act_is_refused_later(
    world: World, *, updated: bool
) -> None:
    check = world.acts = RefusesSome()
    (message,) = sent(world, member_in(world, "nadia"), _PHONE)
    greta = member_in(world, "greta", coordinator=True)
    act = erasure_of(greta, message)
    save(greta, act)
    exchange(world, greta, greta)
    olga = member_in(world, "olga")
    exchange(world, olga)
    refuse_later(check, act, olga)
    if updated:
        olga = after_an_update(world, olga)
    exchange(world, olga)
    world.advance(2 * _DAY)

    exchange(world, olga)

    assert (answers_on(olga), _waiting(olga), _rejected(olga)) == (2, [], [])
