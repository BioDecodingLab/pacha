"""Media and Annotation read one list of records and agree on whether a photo is damaged.

Media shows the state of a photo's file, and Annotation sets the photo's sequence aside while the
file does not open. Each keeps the records in its own file and walks them by the rule of
pacha.shared_kernel.file_standing (GF9 in docs/design/media.md). A photo that Media takes for
damaged and Annotation for whole would reach the annotators, who never answer from damaged media
(D-301), so the tests hand the same records to both. The last two tests hold Media alone, since only
Media reads the discarded card of a cancelled import. The photo is invented.
"""

import datetime as dt
import tempfile
from collections.abc import Callable, Sequence
from enum import Enum
from pathlib import Path

import peewee
import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from pacha.annotation import tables as annotation_tables
from pacha.annotation.media_records import MediumRepairHandler
from pacha.media import tables as media_tables
from pacha.media.records import CardDiscarded, RowHandler
from pacha.media.tables import MediaRow
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.records import Record
from tests.support.bus import arrival
from tests.support.photo_records import PhotoRecords

_MINUTE = dt.timedelta(minutes=1)


class _Step(Enum):
    """What happens to the photo after its import, each step a minute after the one before."""

    IMPORTED = "a second import records the file whole"
    IMPORTED_DAMAGED = "a second import reads the file damaged"
    REPAIRED = "an annotator sends the sequence to repair"
    RESTORED = "a restore from the backup brings the file back"
    LOST = "a coordinator marks the file lost"
    MOVED = "a computer that knows of no repair corrects the card's clock"
    MOVED_UNVERIFIED = "a computer that knows only an import whose copy failed does the same"


_TELLING_NOTHING = frozenset({_Step.MOVED, _Step.MOVED_UNVERIFIED})
"""The steps whose record only repeats the state that its writer last saw."""

_DAMAGING = frozenset({_Step.REPAIRED, _Step.IMPORTED_DAMAGED})


def _records_of(steps: Sequence[_Step]) -> list[Record]:
    photo = PhotoRecords()
    make: dict[_Step, Callable[[], Record]] = {
        _Step.IMPORTED: photo.imported,
        _Step.IMPORTED_DAMAGED: photo.imported_damaged,
        _Step.REPAIRED: photo.repaired,
        _Step.RESTORED: lambda: photo.put(FileState.AVAILABLE),
        _Step.LOST: lambda: photo.put(FileState.LOST),
        _Step.MOVED: photo.moved,
        _Step.MOVED_UNVERIFIED: lambda: photo.moved(FileState.UNVERIFIED),
    }
    made = [photo.recording]
    for step in steps:
        photo.clock.advance(_MINUTE)
        made.append(make[step]())
    return made


def _state_in_media(folder: Path, records: Sequence[Record]) -> FileState:
    with media_tables.open_own_file(folder) as own:
        handlers: dict[str, RowHandler | CardDiscarded] = {
            "CardMedium": RowHandler(own),
            "DiscardedCard": CardDiscarded(own),
        }
        with own.transaction():
            for minute, record in enumerate(records):
                arrived = arrival(record, minute)
                handlers[record.type].handle(arrived.record, arrived.key)
        with own.bound():
            return FileState(MediaRow.get().file_state)


def _in_repair_in_annotation(folder: Path, records: Sequence[Record]) -> bool:
    with annotation_tables.open_own_file(folder) as own:
        with own.transaction() as connection:
            for minute, record in enumerate(records):
                arrived = arrival(record, minute)
                MediumRepairHandler(own).handle(arrived.record, arrived.key)
            kept = connection.execute("SELECT in_repair FROM sequence_repair").fetchall()
        return (1,) in kept


def _damaged_in_each(records: Sequence[Record]) -> tuple[bool, bool]:
    with tempfile.TemporaryDirectory() as folder:
        return (
            _state_in_media(Path(folder), records) is FileState.UNREADABLE,
            _in_repair_in_annotation(Path(folder), records),
        )


@given(
    steps=st.lists(st.sampled_from(_Step), max_size=5),
    places=st.lists(st.integers(0, 5), min_size=6, max_size=6),
)
@example(steps=[_Step.REPAIRED, _Step.MOVED], places=[0] * 6)
@example(steps=[_Step.REPAIRED, _Step.MOVED_UNVERIFIED], places=[0] * 6)
def test_both_modules_take_a_photo_for_damaged_until_an_act_or_an_import_brings_it_back(
    steps: list[_Step], places: list[int]
) -> None:
    made = _records_of(steps)
    arrived = [made[place] for place in sorted(range(len(made)), key=places.__getitem__)]
    # The last step that tells something of the file decides, and a move tells nothing.
    telling = [step for step in steps if step not in _TELLING_NOTHING]
    damaged = bool(telling) and telling[-1] in _DAMAGING

    assert _damaged_in_each(arrived) == (damaged, damaged)


@pytest.mark.parametrize("arrive_reversed", [False, True], ids=["in order", "reversed"])
@pytest.mark.parametrize("repair_last", [False, True], ids=["restore last", "repair last"])
def test_two_acts_of_one_instant_follow_the_order_of_their_identifiers(
    *, repair_last: bool, arrive_reversed: bool
) -> None:
    photo = PhotoRecords()
    photo.clock.advance(_MINUTE)
    repair, restore = photo.repaired(), photo.put(FileState.AVAILABLE)
    smaller, larger = sorted((repair.identifier, restore.identifier), key=str)
    acts = [
        repair.model_copy(update={"identifier": larger if repair_last else smaller}),
        restore.model_copy(update={"identifier": smaller if repair_last else larger}),
    ]
    if arrive_reversed:
        acts.reverse()

    assert _damaged_in_each([photo.recording, *acts]) == (repair_last, repair_last)


@pytest.mark.parametrize("import_has_the_larger", [False, True])
def test_an_import_comes_before_an_act_of_the_same_instant(*, import_has_the_larger: bool) -> None:
    photo = PhotoRecords()
    photo.clock.advance(_MINUTE)
    second, repair = photo.imported(), photo.repaired()
    smaller, larger = sorted((second.identifier, repair.identifier), key=str)
    second = second.model_copy(update={"identifier": larger if import_has_the_larger else smaller})
    repair = repair.model_copy(update={"identifier": smaller if import_has_the_larger else larger})

    # Someone met the damage in a file that the import had brought, so the damage stands.
    assert _damaged_in_each([photo.recording, second, repair]) == (True, True)


@pytest.mark.parametrize("import_again", [PhotoRecords.imported, PhotoRecords.imported_damaged])
def test_a_second_import_takes_no_photo_out_of_papelera(
    tmp_path: Path, import_again: Callable[[PhotoRecords], Record]
) -> None:
    photo = PhotoRecords()
    made = [photo.recording]
    for make in (
        photo.repaired,
        lambda: photo.put(FileState.IN_THE_RECYCLE_BIN),
        lambda: import_again(photo),
    ):
        photo.clock.advance(_MINUTE)
        made.append(make())
    # The photo is not the first of its sequence, so the import also places it (MI19).
    made.append(photo.grouped(made[-1]))

    # Only a coordinator's restore brings the photo back (D-968), so its sequence still waits.
    assert _state_in_media(tmp_path, made) is FileState.IN_THE_RECYCLE_BIN
    assert _in_repair_in_annotation(tmp_path, made)


def test_an_import_that_a_person_cancelled_no_longer_makes_a_damaged_photo_whole(
    tmp_path: Path,
) -> None:
    photo, steps = PhotoRecords(), []
    for make in (photo.repaired, photo.imported):
        photo.clock.advance(_MINUTE)
        steps.append(make())
    photo.clock.advance(_MINUTE)

    # The next record of the photo derives its state again, without the import (D-570).
    state = _state_in_media(
        tmp_path, [photo.recording, *steps, photo.discarded(steps[-1]), photo.moved()]
    )

    assert state is FileState.UNREADABLE


@pytest.mark.parametrize("seen", [FileState.AVAILABLE, FileState.UNVERIFIED])
def test_an_import_that_a_person_cancelled_no_longer_leaves_a_whole_photo_unverified(
    tmp_path: Path, seen: FileState
) -> None:
    photo = PhotoRecords()
    photo.clock.advance(_MINUTE)
    unverified = photo.imported(FileState.UNVERIFIED)
    photo.clock.advance(_MINUTE)

    # The computer that moves the photo may still show the failed copy of the cancelled import.
    state = _state_in_media(
        tmp_path, [photo.recording, unverified, photo.discarded(unverified), photo.moved(seen)]
    )

    assert state is FileState.AVAILABLE


def test_a_repair_that_repeats_an_erasure_keeps_no_photo_of_a_cancelled_import(
    tmp_path: Path,
) -> None:
    # Any member may sign a repair, so the state «borrado» that hers copies erases nothing, and
    # the next import must copy the photo (D-190, UC-14 V15.2).
    photo = PhotoRecords()
    photo.rows[1].file_state = FileState.ERASED.value
    photo.clock.advance(_MINUTE)
    made = [photo.recording, photo.repaired_while_gone(), photo.discarded(photo.recording)]

    with pytest.raises(peewee.DoesNotExist):
        _state_in_media(tmp_path, made)
