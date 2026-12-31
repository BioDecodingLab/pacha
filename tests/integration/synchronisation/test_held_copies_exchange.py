"""Every computer lists the record files that its exchanges brought, as they lie in the store.

Each test runs whole exchanges over a fake cloud store and real SQLite files, and reads the list
and the bytes as the running core composes them for Media (UC-15 main.4, D-972). Greta is a
coordinator in every test. Nadia is a coordinator in the first test alone, where her computer reads
all three folders, and an annotator in the others. Lena is a second coordinator, whose computer
needs an answer that an act of Greta takes. Iker is a volunteer, and Olga is an annotator whose
computer only reads. The five are invented. The key of the stranger's computer has no registration,
so the stranger's files wait for it.
"""

# pylint: disable=no-member  # World.store narrows the store's type by an isinstance check that Pylint does not follow.

import re
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

import pytest

from pacha.local_api.media_parts import record_files
from pacha.shared_kernel.enumerations import FieldReaders, FolderKind
from pacha.shared_kernel.held_copies import HeldCopy, HeldCopyDamagedError, HeldCopyGoneError
from pacha.shared_kernel.identifiers import ObservationFieldId
from pacha.shared_kernel.records import Record
from pacha.synchronisation.blanked_lines import blanked
from pacha.synchronisation.exchange_store import ExchangeOutcome, FileState
from tests.support.blanked_records import (
    FieldModule,
    FieldWorld,
    after_an_update,
    blank_in_store,
    copy_record_of,
    erasure_of,
    exchange,
    files_in,
    held_texts,
    member_in,
    save,
    sent,
    take_out,
    texts_in,
)
from tests.support.exchange_world import Computer, World, world_in
from tests.support.moved_answers import FOLDERS, FieldMoves, FieldRows, KindPlan
from tests.support.synchronisation import FakeNotary

_SHARED: Final = FolderKind.SHARED_FOLDER
_EVERY_FOLDER: Final = tuple(FolderKind)
_PHONE: Final = "the owner's phone is 555 0101"
_HOUSE: Final = "the owner's house is the blue one"
_FIELD_OF_FOLDER: Final = {
    FolderKind.SHARED_FOLDER: (ObservationFieldId(uuid.UUID(int=1)), FieldReaders.EVERY_MEMBER),
    FolderKind.COORDINATORS_FOLDER: (
        ObservationFieldId(uuid.UUID(int=2)),
        FieldReaders.COORDINATORS_ONLY,
    ),
    FolderKind.THIRD_FOLDER: (
        ObservationFieldId(uuid.UUID(int=3)),
        FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS,
    ),
}
"""One field for each folder, whose readers send its answers to that folder (D-955)."""


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[World]:
    with world_in(tmp_path) as world:
        yield world


def _reader_of(world: World, name: str, *kinds: FolderKind) -> Computer:
    """Add a computer that reads and writes the folders of these kinds."""
    return world.computer(
        name,
        reacts=True,
        plan=KindPlan(kinds),
        kinds={FOLDERS[kind].folder: kind for kind in kinds},
        moves=FieldMoves(FieldRows(dict(_FIELD_OF_FOLDER.values()))),
    )


def _listed(computer: Computer, kind: FolderKind = _SHARED) -> list[HeldCopy]:
    held_copies, _ = record_files(computer.folder)
    return held_copies.held_copies(kind)


def _entry_of(computer: Computer, name: str, kind: FolderKind = _SHARED) -> HeldCopy:
    """Give the one entry of a file of a folder."""
    (entry,) = (entry for entry in _listed(computer, kind) if entry.name == name)
    return entry


def _read(computer: Computer, entry: HeldCopy) -> bytes:
    """Read one listed file on a thread of its own, as long work may read (D-1059)."""
    _, held_copy_bytes = record_files(computer.folder)
    with ThreadPoolExecutor(max_workers=1) as apart:
        return apart.submit(held_copy_bytes.bytes_of, entry).result()


def test_the_author_and_a_receiver_list_the_file_of_each_folder_as_it_lies_in_the_store(
    world: World,
) -> None:
    # A notary stamps one file at a time, and the first exchange sends three.
    world.notaries += [FakeNotary(f"notary {number}", world.clock) for number in range(3, 7)]
    greta = _reader_of(world, "greta", *_EVERY_FOLDER)
    nadia = _reader_of(world, "nadia", *_EVERY_FOLDER)
    iker = _reader_of(world, "iker", _SHARED)
    for field, _ in _FIELD_OF_FOLDER.values():
        save(greta, greta.record("Answer", field=str(field), value="Bebe"))

    exchange(world, greta, nadia, iker)

    listed = {kind: _listed(greta, kind) for kind in _EVERY_FOLDER}
    assert {kind: len(entries) for kind, entries in listed.items()} == dict.fromkeys(
        _EVERY_FOLDER, 1
    )
    assert {kind: _listed(nadia, kind) for kind in _EVERY_FOLDER} == listed
    entries = [entry for (entry,) in listed.values()]
    stored = {f"{FOLDERS[entry.folder].folder}/{entry.name}": entry for entry in entries}
    for computer in (greta, nadia):
        read = {path: _read(computer, entry) for path, entry in stored.items()}
        assert read == world.store.files
    # A volunteer's computer receives no file of the other two folders, so it lists none (D-955).
    assert [_listed(iker, kind) for kind in _EVERY_FOLDER] == [listed[_SHARED], [], []]


def test_a_file_that_waits_for_its_stamps_keeps_its_entry_once_it_counts(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    world.silence_notaries()
    sent(world, nadia)
    exchange(world, greta)
    assert len(files_in(greta, FileState.WAITING_FOR_STAMPS)) == 1

    # A backup that Greta makes now may hold the last copy of the file (UC-15 main.2, D-972).
    (waiting,) = _listed(greta)
    read = _read(greta, waiting)
    world.silence_notaries(silent=False)
    # Nadia's computer obtains the stamps at one exchange and carries them at the next (D-597).
    exchange(world, nadia, nadia, greta)

    assert read == world.store.files[f"shared/{waiting.name}"]
    assert files_in(greta, FileState.WAITING_FOR_STAMPS) == []
    assert _listed(greta).count(waiting) == 1
    assert _read(greta, waiting) == read


def test_a_blanked_file_keeps_its_name_and_its_old_entry_reads_nothing(world: World) -> None:
    nadia, greta = member_in(world, "nadia"), member_in(world, "greta", coordinator=True)
    (message,) = sent(world, nadia, _PHONE)
    exchange(world, greta)
    (before,) = _listed(nadia)
    assert _PHONE.encode() in _read(nadia, before)

    save(greta, erasure_of(greta, message))
    exchange(world, greta, nadia)

    after = _entry_of(nadia, before.name)
    # A backup that copied the old bytes would keep the text that the coordinator erased (UC-15
    # V7.1, D-953).
    assert after.sha256 != before.sha256
    assert _read(nadia, after) == world.store.files[f"shared/{after.name}"]
    assert _PHONE.encode() not in _read(nadia, after)
    with pytest.raises(HeldCopyGoneError, match=before.name):
        _read(nadia, before)


def test_a_file_that_waits_gives_a_backup_no_text_of_an_erased_message(world: World) -> None:
    greta, nadia = member_in(world, "greta", coordinator=True), member_in(world, "nadia")
    iker = member_in(world, "iker")
    world.silence_notaries()
    sent(world, iker, _HOUSE)
    (message,) = sent(world, greta, _PHONE)
    exchange(world, nadia)
    (other, before) = _listed(nadia)
    assert _PHONE.encode() in _read(nadia, before)

    # The file of the act takes both stamps, so Greta's first file still waits for its own when the
    # act counts (UC-45 V7, UC-10 E11.2).
    world.silence_notaries(silent=False)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, nadia)

    waiting = {}
    for computer in (greta, nadia):
        assert f"shared/{before.name}" in files_in(computer, FileState.WAITING_FOR_STAMPS)
        # Iker's file waits too, and no act names a record of it.
        assert other in _listed(computer)
        # A backup made now must hold no text of the erased message (UC-15, D-957). The name stays,
        # so the backup replaces the copy that it made before the act (V7.1).
        waiting[computer.name] = _entry_of(computer, before.name)
        assert _PHONE.encode() not in _read(computer, waiting[computer.name])
        with pytest.raises(HeldCopyGoneError, match=before.name):
            _read(computer, before)

    # Greta's computer obtains the stamps at one exchange and carries them at the next (D-597).
    exchange(world, greta, greta, nadia)

    assert f"shared/{before.name}" not in files_in(nadia, FileState.WAITING_FOR_STAMPS)
    after = _entry_of(nadia, before.name)
    assert waiting == {"greta": after, "nadia": after}
    assert _read(nadia, after) == world.store.files[f"shared/{after.name}"]


def _waits_for_its_key(world: World) -> Record:
    """Send a file of a key that nobody registered, one line of which someone edited."""
    stranger = member_in(world, "stranger", register=False)
    (message,) = sent(world, stranger, _PHONE)
    (path,) = texts_in(world, _PHONE)
    broken = world.store.files[path].replace(b'"type":"Answer"', b'"type":Answer', 1)
    world.store.files[path] = broken
    return message


def _waits_for_its_act(world: World) -> Record:
    """Send a file of two messages, the first of which lost its text to an act that no one sent."""
    house, message = sent(world, member_in(world, "nadia"), _HOUSE, _PHONE)
    (path,) = texts_in(world, _PHONE)
    blank_in_store(world, path, house)
    return message


@pytest.mark.parametrize(
    ("arrange", "state"),
    [
        (_waits_for_its_key, FileState.WAITING_FOR_KEY),
        (_waits_for_its_act, FileState.WAITING_FOR_ACT),
    ],
)
def test_only_the_erased_text_leaves_the_bytes_that_a_waiting_file_gives_a_backup(
    world: World, arrange: Callable[[World], Record], state: FileState
) -> None:
    message = arrange(world)
    greta, olga = member_in(world, "greta", coordinator=True), member_in(world, "olga")
    exchange(world, olga)
    (before,) = _listed(olga)
    lines = _read(olga, before).splitlines()

    save(greta, erasure_of(greta, message))
    # Olga's computer tries the waiting file again at its second exchange, which brings nothing.
    exchange(world, greta, olga, olga)

    assert files_in(olga, state) == [f"shared/{before.name}"]
    assert _read(olga, _entry_of(olga, before.name)).splitlines() == [
        blanked(line) if _PHONE.encode() in line else line for line in lines
    ]


def test_a_second_act_takes_its_text_too_out_of_what_a_waiting_file_gives_a_backup(
    world: World,
) -> None:
    stranger, olga = member_in(world, "stranger", register=False), member_in(world, "olga")
    greta = member_in(world, "greta", coordinator=True)
    phone, house = sent(world, stranger, _PHONE, _HOUSE)
    exchange(world, olga)
    (before,) = _listed(olga)

    save(greta, erasure_of(greta, phone))
    exchange(world, greta, olga)
    after_one = _read(olga, _entry_of(olga, before.name))
    save(greta, erasure_of(greta, house))
    exchange(world, greta, olga)
    after_both = _read(olga, _entry_of(olga, before.name))

    texts = (_PHONE.encode(), _HOUSE.encode())
    assert [text in after_one for text in texts] == [False, True]
    assert [text in after_both for text in texts] == [False, False]


@pytest.mark.parametrize("restricted", [True, False])
def test_a_waiting_answer_loses_its_text_for_a_backup_only_where_wider_readers_see_it(
    world: World, *, restricted: bool
) -> None:
    fields = FieldWorld(world)
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    world.silence_notaries()
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia)
    (before,) = _listed(nadia)
    world.silence_notaries(silent=False)
    act = fields.blanking(greta, answer)

    if restricted:
        fields.restrict(greta, act)
    else:
        # Every member may still read the field, so the act takes no answer (UC-43 V7.4).
        save(greta, act)
    exchange(world, greta, nadia)

    assert files_in(nadia, FileState.WAITING_FOR_STAMPS) == [f"shared/{before.name}"]
    after = _entry_of(nadia, before.name)
    assert (_HOUSE.encode() in _read(nadia, after)) is not restricted


def test_a_waiting_answer_keeps_its_text_for_a_backup_of_the_folder_of_its_readers(
    world: World,
) -> None:
    fields = FieldWorld(world)
    greta = fields.computer("greta", coordinator=True)
    fields.restrict(greta)
    exchange(world, greta)
    world.silence_notaries()
    answer = fields.answer(greta, _HOUSE)
    exchange(world, greta)
    coordinators = FolderKind.COORDINATORS_FOLDER
    (before,) = _listed(greta, coordinators)
    world.silence_notaries(silent=False)

    save(greta, fields.blanking(greta, answer))
    exchange(world, greta)

    assert files_in(greta, FileState.WAITING_FOR_STAMPS) == [f"coordinators/{before.name}"]
    assert _entry_of(greta, before.name, coordinators) == before
    assert _HOUSE.encode() in _read(greta, before)


def test_a_coordinator_keeps_an_answer_for_its_copy_and_gives_a_backup_none_of_its_text(
    world: World,
) -> None:
    fields = FieldWorld(world)
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    world.silence_notaries()
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia, lena)
    (before,) = _listed(lena)
    world.silence_notaries(silent=False)
    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, lena)
    assert files_in(lena, FileState.WAITING_FOR_STAMPS) == [f"shared/{before.name}"]
    waiting = _entry_of(lena, before.name)

    # Nadia's computer obtains the stamps at one exchange and carries them at the next (D-597). No
    # copy of the answer counts yet, so Lena's computer must keep the text (UC-43 V7.4).
    exchange(world, nadia, nadia, lena)

    assert files_in(lena, FileState.WAITING_FOR_STAMPS) == []
    in_the_file_and_in_the_row = 2
    assert held_texts(lena, _HOUSE) == in_the_file_and_in_the_row
    # Nadia's computer blanked the answer itself, so a backup gets the same files from both.
    assert _entry_of(lena, before.name) == waiting
    assert _listed(lena) == _listed(nadia)
    content = _read(lena, waiting)
    assert _HOUSE.encode() not in content
    assert len(content) == waiting.size

    # Greta's computer reads the answer, sends the copy and blanks the store's file (UC-43 V7.4).
    exchange(world, greta, greta, lena)

    assert _entry_of(lena, before.name) == waiting
    assert content == world.store.files[f"shared/{before.name}"]


def test_each_act_takes_its_answer_out_of_what_a_backup_gets_while_no_copy_counts(
    world: World,
) -> None:
    fields = FieldWorld(world)
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    phone, house = fields.answer(nadia, _PHONE), fields.answer(nadia, _HOUSE)
    exchange(world, nadia, lena)
    (before,) = _listed(lena)
    # Greta's computer never reads the answers, so it sends no copy and Lena's still needs them.
    originals = take_out(world, _HOUSE)
    fields.restrict(greta)
    exchange(world, greta)

    given = []
    for answer in (phone, house):
        save(greta, fields.blanking(greta, answer))
        exchange(world, greta)
        world.store.files.update(originals)
        exchange(world, lena)
        given.append(_read(lena, _entry_of(lena, before.name)))
        take_out(world, _HOUSE)

    texts = (_PHONE.encode(), _HOUSE.encode())
    assert [[text in content for text in texts] for content in given] == [
        [False, True],
        [False, False],
    ]
    assert [held_texts(lena, text) > 0 for text in (_PHONE, _HOUSE)] == [True, True]


@dataclass(frozen=True)
class _FileOfTwoAnswers:
    """One file of Nadia's with two answers, of which Greta copies the first alone.

    Attributes:
        world: The computers and their store.
        fields: The field of both answers.
        greta: The computer of the coordinator who restricts the field and copies the first answer.
        lena: The second coordinator's computer, which received the file before any act.
        copied: The answer that Greta copies, about the phone.
        needed: The answer without a copy, about the house, which Lena's computer must keep (BL4).
        name: The file's name in the shared folder.
    """

    world: World
    fields: FieldWorld
    greta: Computer
    lena: Computer
    copied: Record
    needed: Record
    name: str

    @classmethod
    def sent_in(cls, world: World) -> Self:
        """Send the file from Nadia's computer to Lena's."""
        # A notary stamps one file at a time, and one exchange of Greta's sends two.
        world.notaries += [FakeNotary(f"notary {number}", world.clock) for number in (3, 4)]
        fields, module = FieldWorld(world), FieldModule()
        nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
        # Lena's computer learns who reads the field from the records alone, as the core does.
        lena = fields.computer("lena", coordinator=True, rows=module.rows)
        module.join(world, lena)
        copied, needed = fields.answer(nadia, _PHONE), fields.answer(nadia, _HOUSE)
        exchange(world, nadia, lena)
        (entry,) = _listed(lena)
        return cls(world, fields, greta, lena, copied, needed, entry.name)

    def restrict_the_field(self) -> None:
        """Save the restriction on Greta's computer, with an act on each answer."""
        acts = [self.fields.blanking(self.greta, answer) for answer in (self.copied, self.needed)]
        self.fields.restrict(self.greta, *acts)

    def copy_the_first_answer(self) -> None:
        """Save Greta's copy of the first answer alone, for the folder of the field's readers."""
        copy = copy_record_of(self.greta, self.copied)
        self.greta.outbox.append_to(FOLDERS[FolderKind.COORDINATORS_FOLDER], copy)

    def bring_to_lena(self) -> None:
        """Send what waits on Greta's computer, and let Lena's receive it."""
        # Greta's computer copies each answer that it reads, so the file is away during its turn.
        original = take_out(self.world, _HOUSE)
        exchange(self.world, self.greta)
        self.world.store.files.update(original)
        exchange(self.world, self.lena)

    def texts_for_a_backup(self) -> list[bool]:
        """Tell which of the two texts Lena's list gives a backup."""
        return _two_texts_in(_read(self.lena, _entry_of(self.lena, self.name)))

    def texts_in_the_kept_file(self) -> list[bool]:
        """Tell which of the two texts Lena's computer still holds in the file's own bytes."""
        store = self.lena.store
        (kept,) = (file for file in store.held_files() if f"shared/{self.name}" in file.paths)
        return _two_texts_in(store.held.content_of(kept.fingerprint) or b"")


def _two_texts_in(content: bytes) -> list[bool]:
    return [text.encode() in content for text in (_PHONE, _HOUSE)]


def test_a_backup_gets_neither_answer_of_a_file_when_the_copy_of_one_comes_with_the_acts(
    world: World,
) -> None:
    file = _FileOfTwoAnswers.sent_in(world)
    file.copy_the_first_answer()
    file.restrict_the_field()

    # Lena's computer learns of the restriction between the two calls of ``Blankings.apply`` in this
    # exchange. The second call alone must blank the first answer and then make the version.
    file.bring_to_lena()

    assert file.lena.store.last_outcome(file.lena.key) is ExchangeOutcome.COMPLETED
    assert file.texts_for_a_backup() == [False, False]
    assert file.texts_in_the_kept_file() == [False, True]


def test_a_backup_gets_neither_answer_of_a_file_when_the_copy_of_one_comes_after_the_acts(
    world: World,
) -> None:
    file = _FileOfTwoAnswers.sent_in(world)
    file.restrict_the_field()
    file.bring_to_lena()
    file.copy_the_first_answer()

    # The first answer now goes, so the exchange writes the file's row again. A row that kept its
    # old version would no longer match the row's new hash, and every read would report damage.
    file.bring_to_lena()

    assert file.lena.store.last_outcome(file.lena.key) is ExchangeOutcome.COMPLETED
    assert file.texts_for_a_backup() == [False, False]
    assert file.texts_in_the_kept_file() == [False, True]


@pytest.mark.parametrize("value", [_HOUSE, _PHONE], ids=["the same answer", "another text"])
def test_a_backup_gets_no_text_of_a_second_file_that_brings_a_needed_answer_again(
    world: World, value: str
) -> None:
    fields = FieldWorld(world)
    nadia, greta = fields.computer("nadia"), fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia, lena)
    (first,) = _listed(lena)
    # The second file holds the same line, or another text under its identifier (UC-10 E17).
    save(nadia, answer.model_copy(update={"body": {**answer.body, "value": value}}))
    exchange(world, nadia, lena)
    (second,) = (entry for entry in _listed(lena) if entry != first)
    assert value.encode() in _read(lena, second)
    needed = [held_texts(lena, text) for text in (_HOUSE, value)]

    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, lena)

    # Lena's computer keeps the answer in both files until a copy counts (BL4).
    assert [held_texts(lena, text) for text in (_HOUSE, value)] == needed
    given = b"".join(_read(lena, entry) for entry in _listed(lena))
    assert _two_texts_in(given) == [False, False]


def test_a_damaged_last_line_of_another_file_stops_no_exchange_while_an_answer_is_needed(
    world: World,
) -> None:
    fields = FieldWorld(world)
    iker, nadia = fields.computer("iker"), fields.computer("nadia")
    greta = fields.computer("greta", coordinator=True)
    lena = fields.computer("lena", coordinator=True)
    fields.answer(iker, "Bebe")
    exchange(world, iker, lena)
    (damaged,) = _listed(lena)
    answer = fields.answer(nadia, _HOUSE)
    exchange(world, nadia, lena)
    # The exchange looks for Nadia's answer in the list that the last line of each file holds.
    broken = _read(lena, damaged).replace(b'"fingerprints":[', b'"fingerprints":{')
    connection = lena.store.held.connection()
    with lena.own.transaction():
        connection.execute(
            "UPDATE held.held_file SET content = ? WHERE content_sha256 = ?",
            (broken, damaged.sha256),
        )

    fields.restrict(greta, fields.blanking(greta, answer))
    exchange(world, greta, lena)

    assert lena.store.last_outcome(lena.key) is ExchangeOutcome.COMPLETED
    listed = _listed(lena)
    assert damaged in listed
    given = b"".join(_read(lena, entry) for entry in listed if entry != damaged)
    assert _two_texts_in(given) == [False, False]


def test_a_waiting_file_with_a_time_outside_the_calendar_stops_no_exchange(world: World) -> None:
    stranger, nadia = member_in(world, "stranger", register=False), member_in(world, "nadia")
    olga = member_in(world, "olga")
    sent(world, stranger, _PHONE)
    (path,) = texts_in(world, _PHONE)
    # Midnight of the year 1 in this zone lies in the year 0 of UTC, which Python's calendar lacks.
    world.store.files[path] = re.sub(
        rb'"time":"[^"]+"', b'"time":"0001-01-01T00:00:00+23:59"', world.store.files[path]
    )
    (message,) = sent(world, nadia, _HOUSE)

    exchange(world, olga)

    assert files_in(olga, FileState.WAITING_FOR_KEY) == [path]
    assert olga.store.last_outcome(olga.key) is ExchangeOutcome.COMPLETED
    assert message.identifier in {arrival.record.identifier for arrival in olga.arrived()}


@pytest.mark.parametrize("damaged", ["a record", "the first line"])
def test_damage_to_a_file_that_waits_for_its_key_still_shows_after_an_exchange(
    world: World, damaged: str
) -> None:
    stranger, olga = member_in(world, "stranger", register=False), member_in(world, "olga")
    greta = member_in(world, "greta", coordinator=True)
    (message,) = sent(world, stranger, _PHONE)
    exchange(world, olga)
    (entry,) = _listed(olga)
    whole = _read(olga, entry).decode()
    other_key = stranger.key[:-1] + ("0" if stranger.key[-1] != "0" else "1")
    old, new = ("Bebe", "Bebo") if damaged == "a record" else (stranger.key, other_key)
    with olga.own.transaction() as connection:
        connection.execute("UPDATE received_file SET content = ?", (whole.replace(old, new, 1),))

    exchange(world, olga)
    after_nothing_new = _listed(olga)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, olga)

    # A new hash under the same name would let a backup replace its good copy (UC-15 V7.1).
    assert after_nothing_new == [entry]
    assert entry in _listed(olga)
    with pytest.raises(HeldCopyDamagedError, match=entry.name):
        _read(olga, entry)


def test_another_copy_of_a_file_that_waits_for_its_key_takes_the_place_of_the_first(
    world: World,
) -> None:
    stranger, olga = member_in(world, "stranger", register=False), member_in(world, "olga")
    sent(world, stranger)
    exchange(world, olga)
    (path,) = files_in(olga, FileState.WAITING_FOR_KEY)
    changed = world.store.files[path].replace(b"Bebe", b"Come")
    world.store.files[path] = changed

    olga.incoming.judge_again([path])

    (after,) = _listed(olga)
    assert _read(olga, after) == changed


def test_a_file_whose_key_no_longer_counts_waits_for_the_key_in_place_of_its_act(
    world: World,
) -> None:
    greta, olga = member_in(world, "greta", coordinator=True), member_in(world, "olga")
    nadia = member_in(world, "nadia")
    (message,) = sent(world, nadia, _PHONE)
    (path,) = texts_in(world, _PHONE)
    blank_in_store(world, path, message)
    exchange(world, olga)
    assert files_in(olga, FileState.WAITING_FOR_ACT) == [path]

    # A late record may take the trust from a key (D-694). A file that still waited for its act
    # would then be rejected after a day (UC-10 V7.5), although only its key is missing.
    world.registry.forget(nadia.signer)
    save(greta, erasure_of(greta, message))
    exchange(world, greta, olga)

    assert files_in(olga, FileState.WAITING_FOR_KEY) == [path]


def test_an_updated_computer_lists_its_files_again_after_its_next_exchange(world: World) -> None:
    nadia = member_in(world, "nadia")
    sent(world, nadia)
    before = _listed(nadia)
    updated = after_an_update(world, nadia)

    at_the_start = _listed(updated)
    exchange(world, updated)

    # The update emptied the rows that name each file, and the exchange reads the store again
    # (S2 of D-1061).
    assert at_the_start == []
    assert len(before) == 1
    assert _listed(updated) == before
