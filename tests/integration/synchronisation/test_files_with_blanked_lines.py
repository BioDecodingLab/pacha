"""What happens to a record file whose line lost its text (rules BL3, BL5 and BL6; D-953, D-987).

The act names one record, and every other record of the file must keep its count and its check.
Every computer runs its whole exchange over one store, as in ``test_blankings``.
"""

import datetime as dt
import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, encode_record, fingerprint_of
from pacha.synchronisation.bundles import Bundling
from pacha.synchronisation.exchange_store import HOLDS_TAKEN_TEXT, ArrivalHistory, FileState
from pacha.synchronisation.file_parts import last_line_of, with_stamps
from tests.support.blanked_records import (
    CountsAfterGrant,
    RefusesSome,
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
from tests.support.exchange_world import SHARED, Computer, World, world_in
from tests.support.moved_answers import FOLDERS

_PHONE: Final = "the owner's phone is 555 0101"
_HOUSE: Final = "the owner lives by the bridge"
_DAY: Final = 24 * 60
_COORDINATORS: Final = FOLDERS[FolderKind.COORDINATORS_FOLDER]


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path, ReadingStore()) as world:
        yield world


def _erased_without_its_act(world: World, greta: Computer, message: Record) -> dict[str, bytes]:
    """Erase a message through Greta's computer, and hold the file of her act back."""
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    return take_out(world, "MessageErasure")


def test_an_act_that_the_arrival_check_refused_takes_no_text(world: World) -> None:
    check = RefusesSome()
    world.acts = check
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    act = erasure_of(greta, message)
    check.refused.add(act.identifier)
    save(greta, act)

    exchange(world, greta, nadia, greta)

    assert [held_texts(each, _PHONE) for each in (nadia, greta)] == [2, 2]
    assert len(texts_in(world, _PHONE)) == 1


def test_an_act_that_stops_counting_leaves_the_other_records_of_its_file(world: World) -> None:
    check = RefusesSome()
    world.acts = check
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    act = erasure_of(greta, message)
    save(greta, act)
    exchange(world, greta, nadia, greta)

    refuse_later(check, act, nadia, greta)
    exchange(world, nadia, greta)
    olga = member_in(world, "olga")
    exchange(world, olga)
    first = answers_on(olga)
    world.advance(2 * _DAY)
    exchange(world, nadia, greta, olga)

    assert [(answers_on(each), files_in(each, FileState.REJECTED)) for each in (nadia, greta)] == [
        (2, []),
        (2, []),
    ]
    # A new computer never saw the act count, so it takes the file for an edited one after a day.
    assert (first, answers_on(olga), len(files_in(olga, FileState.REJECTED))) == (0, 0, 1)


def test_a_computer_waits_a_day_for_each_of_two_acts_on_one_file(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    messages = sent(world, nadia, _PHONE, _HOUSE)
    exchange(world, greta)
    after_the_copy = []
    for message in messages:
        hidden = _erased_without_its_act(world, greta, message)
        exchange(world, nadia)
        after_the_copy.append(texts_in(world, str(message.body["text"])))
        world.store.files.update(hidden)
        exchange(world, nadia)
        world.advance(10 * _DAY)

    assert after_the_copy == [[], []]
    assert [held_texts(nadia, text) for text in (_PHONE, _HOUSE)] == [0, 0]


def test_the_day_starts_again_once_the_copy_was_whole(world: World) -> None:
    nadia = member_in(world, "nadia")
    (message,) = sent(world, nadia, _PHONE)
    (path,) = texts_in(world, _PHONE)
    whole = world.store.files[path]
    blank_in_store(world, path, message)
    exchange(world, nadia)
    world.store.files[path] = whole
    exchange(world, nadia)
    world.advance(10 * _DAY)
    blank_in_store(world, path, message)

    exchange(world, nadia)

    assert texts_in(world, _PHONE) == []


def test_an_act_and_a_copy_blanked_under_a_new_name_count_in_the_exchange_that_brings_both(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    lena = member_in(world, "lena")
    (message,) = sent(world, nadia, _PHONE)
    exchange(world, greta, lena)
    (path,) = texts_in(world, _PHONE)
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    world.store.files[path.replace("-0001", "-0001-again")] = world.store.files.pop(path)

    exchange(world, lena)

    assert (files_in(lena, FileState.REJECTED), held_texts(lena, _PHONE), answers_on(lena)) == (
        [],
        0,
        2,
    )


def test_no_original_goes_up_while_its_blanked_copy_under_another_name_waits_for_the_act(
    world: World,
) -> None:
    nadia = member_in(world, "nadia")
    (message,) = sent(world, nadia, _PHONE)
    (path,) = texts_in(world, _PHONE)
    blank_in_store(world, path, message)
    world.store.files[path.replace("-0001", "-0001-again")] = world.store.files.pop(path)

    exchange(world, nadia, nadia)

    assert texts_in(world, _PHONE) == []


@pytest.mark.parametrize(
    ("kind", "answers"), [("RoleGrant", 1), ("Survey", 0)], ids=["grants the role", "grants none"]
)
def test_a_file_that_holds_the_role_its_own_act_needs_counts_with_the_act(
    world: World, kind: str, answers: int
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    message = nadia.record("Message", text=_PHONE)
    save(nadia, message, nadia.record("Answer", value=1), nadia.record(kind, person="Greta"))
    exchange(world, nadia, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    world.acts = CountsAfterGrant()
    olga = member_in(world, "olga")

    exchange(world, olga)

    assert (answers_on(olga), len(files_in(olga, FileState.WAITING_FOR_ACT))) == (
        answers,
        1 - answers,
    )


# Files with two changed lines ---------------------------------------------------------------


def test_a_blanked_line_hides_no_edited_line_of_its_file(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    (path,) = texts_in(world, _PHONE)
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    world.store.files[path] = world.store.files[path].replace(b"Bebe", b"Come")
    olga = member_in(world, "olga")

    exchange(world, olga, olga)

    assert (files_in(olga, FileState.REJECTED), answers_on(olga)) == ([path], 0)


def test_a_file_waits_until_an_act_names_every_blanked_line_of_it(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    phone, house = sent(world, nadia, _PHONE, _HOUSE)
    exchange(world, greta)
    (path,) = texts_in(world, _PHONE)
    save(greta, erasure_of(greta, phone))
    exchange(world, greta)
    blank_in_store(world, path, house)
    olga = member_in(world, "olga")

    exchange(world, olga)
    waits = (len(files_in(olga, FileState.WAITING_FOR_ACT)), answers_on(olga))
    world.advance(_DAY)
    exchange(world, olga, olga)
    after_a_day = (files_in(olga, FileState.REJECTED), answers_on(olga))
    save(greta, erasure_of(greta, house))
    exchange(world, greta, olga)

    assert (waits, after_a_day) == ((1, 0), ([path], 0))
    assert (files_in(olga, FileState.REJECTED), answers_on(olga)) == ([], 2)


def test_a_line_blanked_beside_the_named_one_brings_the_original_back_after_a_day(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    phone, house = sent(world, nadia, _PHONE, _HOUSE)
    exchange(world, greta)
    (path,) = texts_in(world, _HOUSE)
    save(greta, erasure_of(greta, phone))
    exchange(world, greta, nadia)
    blank_in_store(world, path, house)

    exchange(world, nadia)
    at_first = texts_in(world, _HOUSE)
    world.advance(_DAY)
    exchange(world, nadia)

    assert (at_first, len(texts_in(world, _HOUSE))) == ([], 1)
    assert texts_in(world, _PHONE) == []


# Copies that the arrival check rejected -----------------------------------------------------


def _without_stamps(content: bytes) -> bytes:
    return with_stamps(content, ())


def _edited(content: bytes) -> bytes:
    return content.replace(b"Bebe", b"Come")


def _in_an_unknown_folder(content: bytes) -> bytes:
    return content.replace(b'"folder":"shared"', b'"folder":"nobody\'s"')


@pytest.mark.parametrize("change", [_without_stamps, _edited, _in_an_unknown_folder])
def test_a_rejected_copy_that_holds_a_taken_text_leaves_at_a_coordinators_exchange(
    world: World, change: Callable[[bytes], bytes]
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    (path,) = texts_in(world, _PHONE)
    whole = world.store.files[path]
    assert change(whole) != whole
    exchange(world, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    with_text, without_text = (path.replace("-0001", f"-0001-{name}") for name in ("a", "b"))
    world.store.files[with_text] = change(whole)
    world.store.files[without_text] = _edited(world.store.files[path])

    # Nadia's computer would stop at a copy of its own key in a folder that it never wrote.
    lena = member_in(world, "lena")
    exchange(world, lena)
    after_lena = texts_in(world, _PHONE)
    marked_by_lena = lena.store.file_at(with_text)
    exchange(world, greta, greta)

    assert (after_lena, texts_in(world, _PHONE)) == ([with_text], [])
    # Only a coordinator's computer removes a copy, so an annotator's keeps the first reason.
    assert marked_by_lena is not None
    assert marked_by_lena.reason != HOLDS_TAKEN_TEXT
    # A rejected copy without the text stays, so the coordinators can look at it.
    assert without_text in world.store.files


# What the rows of a blanked record keep -----------------------------------------------------


def _sent_twice(world: World, first: Computer, second: Computer, *, text: str) -> Record:
    """Send a message from one computer, and a record of its identifier from another one."""
    (message,) = sent(world, first, _PHONE)
    (path,) = texts_in(world, _PHONE)
    # The second computer drops a record that arrived already, so it must not see the first file.
    content = world.store.files.pop(path)
    save(second, message.model_copy(update={"body": {**message.body, "text": text}}))
    exchange(world, second)
    world.store.files[path] = content
    return message


def _line_of(computer: Computer, record: Record) -> list[str]:
    rows = computer.own.connection.execute(
        "SELECT line FROM record WHERE id = ?", (str(record.identifier),)
    )
    return [str(line) for (line,) in rows]


def _signed(record: Record) -> list[str]:
    return [fingerprint_of(encode_record(record))]


def _stamped_earlier(content: bytes) -> bytes:
    """Give a file the stamps that two notaries gave its fingerprint a minute earlier."""
    stamps = []
    for text in last_line_of(content).stamps:
        stamp = json.loads(text)
        earlier = dt.datetime.fromisoformat(stamp["stamped_at"]) - dt.timedelta(minutes=1)
        stamps.append(json.dumps({**stamp, "stamped_at": earlier.isoformat()}))
    return with_stamps(content, stamps)


@pytest.mark.parametrize("name", ["-0001", "-0001-again"], ids=["in place", "another name"])
def test_a_blanked_line_keeps_its_signed_fingerprint_when_its_file_is_dated_again(
    world: World, name: str
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    (path,) = texts_in(world, _PHONE)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, nadia)
    before = nadia.arrived()[0].key.stamp
    world.store.files[path.replace("-0001", name)] = _stamped_earlier(world.store.files[path])

    exchange(world, nadia)

    assert before - nadia.arrived()[0].key.stamp == dt.timedelta(minutes=1)
    assert _line_of(nadia, message) == _signed(message)


def test_a_blanked_line_keeps_its_signed_fingerprint_when_late_stamps_release_its_file(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    world.silence_notaries()
    (message,) = sent(world, nadia, _PHONE)
    (path,) = texts_in(world, _PHONE)
    blank_in_store(world, path, message)
    olga = member_in(world, "olga")
    exchange(world, olga)
    before = olga.arrived()
    world.silence_notaries(silent=False)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, nadia, nadia, greta, olga, olga)

    assert before == []
    assert _line_of(olga, message) == _signed(message)


def test_a_blanked_line_keeps_its_signed_fingerprint_when_a_later_copy_takes_its_place(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    lena = member_in(world, "lena")
    message = _sent_twice(world, nadia, lena, text=_PHONE)
    exchange(world, greta)
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    (first,) = [file for file in greta.store.files_in(FileState.ACCEPTED) if file.key == nadia.key]

    greta.store.withdraw(first, "the file fails its series")

    assert _line_of(greta, message) == _signed(message)


def test_an_erasure_takes_the_text_of_a_record_that_reuses_the_messages_identifier(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    lena = member_in(world, "lena")
    message = _sent_twice(world, nadia, lena, text=_HOUSE)
    exchange(world, greta)
    held = (held_texts(greta, _PHONE), held_texts(greta, _HOUSE))
    save(greta, erasure_of(greta, message))
    exchange(world, greta)

    assert held == (2, 2)
    assert (held_texts(greta, _PHONE), held_texts(greta, _HOUSE)) == (0, 0)


def test_a_module_that_goes_on_from_its_checkpoint_receives_no_blanked_record(
    world: World,
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    save(nadia, nadia.record("Answer", value=1))
    exchange(world, nadia)
    (message,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    checkpoint = nadia.arrived()[0].key
    save(greta, erasure_of(greta, message))
    exchange(world, greta, nadia)

    after = [item.record.type for item in ArrivalHistory(nadia.own).after(checkpoint)]

    assert after == ["Answer", "Answer", "MessageErasure"]


# The store's other files --------------------------------------------------------------------


@dataclass(frozen=True)
class _Folders:
    """The folders that a computer writes, beside the two that it reads."""

    writes: tuple[SharedFolder, ...]

    def written(self) -> Sequence[SharedFolder]:
        """Name the folders that the computer writes."""
        return self.writes

    def readable(self) -> Sequence[SharedFolder]:
        """Name the shared folder and the coordinators' folder."""
        return (SHARED, _COORDINATORS)


def test_a_coordinators_computer_rewrites_no_copy_in_a_folder_that_it_only_reads(
    world: World,
) -> None:
    both = _Folders((SHARED, _COORDINATORS))
    nadia = member_in(world, "nadia", plan=both)
    greta = member_in(world, "greta", coordinator=True, plan=_Folders((SHARED,)))
    lena = member_in(world, "lena", coordinator=True, plan=both)
    message = nadia.record("Message", text=_PHONE)
    nadia.outbox.append_to(_COORDINATORS, message)
    exchange(world, nadia, greta, lena)
    save(greta, erasure_of(greta, message))

    exchange(world, greta, greta)
    after_greta = (held_texts(greta, _PHONE), len(texts_in(world, _PHONE)))
    exchange(world, lena)

    assert after_greta == (0, 1)
    assert texts_in(world, _PHONE) == []


def test_a_coordinators_computer_leaves_a_rejected_copy_in_a_folder_that_it_only_reads(
    world: World,
) -> None:
    both = _Folders((SHARED, _COORDINATORS))
    kinds = {
        SHARED.folder: FolderKind.SHARED_FOLDER,
        _COORDINATORS.folder: FolderKind.COORDINATORS_FOLDER,
    }
    nadia = member_in(world, "nadia", plan=both, kinds=kinds)
    greta = member_in(world, "greta", coordinator=True, plan=_Folders((SHARED,)), kinds=kinds)
    lena = member_in(world, "lena", coordinator=True, plan=both, kinds=kinds)
    message = nadia.record("Message", text=_PHONE)
    nadia.outbox.append_to(_COORDINATORS, message, nadia.record("Answer", value="Bebe"))
    exchange(world, nadia, greta, lena)
    (path,) = texts_in(world, _PHONE)
    edited = path.replace("-0001", "-0001-a")
    world.store.files[edited] = _edited(world.store.files[path])
    save(greta, erasure_of(greta, message))

    exchange(world, greta, greta, greta)
    reason = getattr(greta.store.file_at(edited), "reason", None)
    exchange(world, lena, lena, lena)

    assert reason not in {None, HOLDS_TAKEN_TEXT}
    assert texts_in(world, _PHONE) == []


def test_a_week_that_waits_to_be_packed_again_raises_no_alarm(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    lena = member_in(world, "lena", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    world.advance(8 * _DAY)
    exchange(world, greta, greta, lena)
    alarms: list[list[str]] = []
    watch = Bundling.watch

    def noted(bundling: Bundling, member: PersonId) -> list[str]:
        altered = watch(bundling, member)
        alarms.append(altered)
        return altered

    monkeypatch.setattr(Bundling, "watch", noted)
    save(greta, erasure_of(greta, message))
    exchange(world, greta)
    for path in [path for path in world.store.files if path.endswith(".zip")]:
        del world.store.files[path]

    exchange(world, lena)

    assert alarms == [[], []]
