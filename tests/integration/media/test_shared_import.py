"""Two computers that import one card at once, over their real SQLite files and their real buses.

Each computer keeps its own data folder, and the records of one reach the other only through a
synchronise, as UC-14 E16 tells: the computer that records the card's last file alone groups the
card, and a cancel on one computer lets the other copy the files it skipped (UC-14 E16.1, V15).
An import that fails or stops after the card's last file leaves the grouping to the next import
of the card (UC-14 E3.1, IFR-1).
"""

import datetime as dt
import typing
import uuid
from collections import Counter
from pathlib import Path, PurePosixPath

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.media.domain import Card
from pacha.media.tables import CardMediumRow
from pacha.shared_kernel.dtos import ControlPhotoTime
from pacha.shared_kernel.enumerations import FileState, LostMediumSequenceDecision, TaskState
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, SequenceId
from pacha.shared_kernel.records import Record
from tests.contract_bindings.media.correct_clock import CONTROL, retrieval
from tests.support.media_exchange import TwoComputers, change_photo, fingerprints_recorded
from tests.support.media_world import FIRST_PHOTO, RETRIEVAL, UTC_MINUS_5, MediaWorld, burst

if typing.TYPE_CHECKING:
    from collections.abc import Callable, Iterable

LABEL = "CAM03_R5"
CARD = f"/cards/{LABEL}"
TARGET = DeploymentId(uuid.UUID(int=32))
HOUR = dt.timedelta(hours=1)
TWO_BURSTS = [10] * 5 + [90] + [10] * 5
"""The gaps of twelve photos in two bursts of six, in seconds."""
CORRECTED_FIRST_PHOTO = (FIRST_PHOTO - HOUR).replace(tzinfo=dt.timezone(UTC_MINUS_5))
"""The real time of IMG_0001 once the coordinator corrects a clock that ran an hour fast."""


def _sequences_written(world: MediaWorld) -> list[str]:
    """List the identifiers of the Sequence records that a computer wrote."""
    return [str(r.body["id"]) for r in world.outbox.appended if r.type == "Sequence"]


def _grouping(world: MediaWorld) -> dict[str, str]:
    """Read each medium's sequence, by the medium's fingerprint."""
    prints = {row.id: row.fingerprint for row in world.media()}
    return {prints[row.id]: row.sequence for row in world.card_media()}


def _one_medium_per_file(world: MediaWorld, count: int) -> bool:
    """Tell whether each file of the card has one medium, in a sequence that exists."""
    sequences = {row.id for row in world.sequences()}
    media = world.card_media()
    return (
        len(media) == len({row.fingerprint for row in world.media()}) == count
        and {row.sequence for row in media} == sequences
    )


@pytest.mark.parametrize("real_outbox", [False, True], ids=["fake outbox", "real outbox"])
def test_the_computer_that_records_the_last_file_alone_groups_the_card(
    tmp_path: Path, *, real_outbox: bool
) -> None:
    # Arrange: eight photos in two bursts; the office records three before the laptop starts.
    with TwoComputers.open(tmp_path, real_outbox=real_outbox) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, [10, 10, 10, 60, 10, 10, 10]))
        # Act
        computers.import_at_once(CARD, office_files=3)
        office, laptop = computers.office, computers.laptop
        # Assert: the laptop met the office's three files and recorded the five others.
        office_files = fingerprints_recorded(office.outbox.appended)
        laptop_files = fingerprints_recorded(laptop.outbox.appended)
        assert (len(office_files), len(laptop_files)) == (3, 5)
        assert not set(office_files) & set(laptop_files)
        # The laptop recorded the last file, so it alone wrote the two sequences.
        assert (len(_sequences_written(laptop)), _sequences_written(office)) == (2, [])
        for world in (office, laptop):
            assert _one_medium_per_file(world, 8)
            assert [task.state for task in world.tasks()] == [TaskState.FINISHED]
        assert _grouping(office) == _grouping(laptop)
        # The office's copy of the file that the laptop recorded first went (UC-14 E16.1).
        assert len(office.store.copies) == 3


def test_a_cancel_after_a_record_file_left_lets_the_other_computer_copy_the_skipped_files(
    tmp_path: Path,
) -> None:
    # Arrange: twelve photos. The laptop records its card, then the office copies: a synchronise
    # sends the office's card and first four files, which the laptop meets, and the coordinator
    # cancels the office's import at its seventh copy.
    with TwoComputers.open(tmp_path, real_outbox=True) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        # Act: the office's discarded card reaches the laptop once it has appended six records.
        computers.cancel_office_while_laptop_copies(
            CARD, sent=4, cancelled_at=7, discard_reaches_laptop_at=6
        )
        office, laptop = computers.office, computers.laptop
        # Assert: the office removed every copy it made, and its discarded card names the card
        # and the four files that a record file carried.
        assert not office.store.copies
        [discarded] = [r for r in office.outbox.appended if r.type == "DiscardedCard"]
        named = discarded.body["records"]
        assert isinstance(named, list)
        assert len(named) == 5
        # The laptop met the four files, then copied them once their records stopped counting.
        laptop_files = fingerprints_recorded(laptop.outbox.appended)
        assert len(laptop_files) == len(set(laptop_files)) == 12
        assert len(laptop.store.copies) == 12
        assert len(_sequences_written(laptop)) == 2
        assert _sequences_written(office) == []
        for world in (office, laptop):
            assert _one_medium_per_file(world, 12)
            assert len(world.cards()) == 1
        assert _grouping(office) == _grouping(laptop)
        assert [task.state for task in office.tasks()] == [TaskState.CANCELLED]
        assert [task.state for task in laptop.tasks()] == [TaskState.FINISHED]


def test_a_file_copied_twice_in_a_race_counts_once_in_the_progress_of_the_import(
    tmp_path: Path,
) -> None:
    # Arrange: twelve photos. While the laptop copies the first file, the office records its
    # card and first four files, which a synchronise sends, and the coordinator cancels the
    # office's import at its seventh copy. The laptop's copy of the first file therefore goes.
    with TwoComputers.open(tmp_path, real_outbox=True) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        office, laptop = computers.office, computers.laptop

        def office_imports(copied: int) -> None:
            if copied != 1:
                return
            computers.after_appends(office, 5, lambda: computers.synchronise(office))
            office.cancel_import_at(7)
            office.import_card(CARD)
            office.store.after_copy = None

        laptop.store.after_copy = office_imports
        # Act: the office's discarded card reaches the laptop after its card and three files.
        computers.after_appends(laptop, 4, lambda: computers.synchronise(office))
        laptop.import_card(CARD)
        computers.synchronise(laptop)
        computers.synchronise(office)
        # Assert: the laptop copied the first file again once its record stopped counting, and
        # its task counts that file once among the card's twelve files (UC-50 main.2).
        assert len(laptop.store.copies) == 12
        assert len(set(fingerprints_recorded(laptop.outbox.appended))) == 12
        [task] = laptop.tasks()
        assert (task.state, task.progress.units_done, task.progress.units_total) == (
            TaskState.FINISHED,
            12,
            12,
        )
        for world in (office, laptop):
            assert _one_medium_per_file(world, 12)
        assert _grouping(office) == _grouping(laptop)


class _ImportStoppedError(Exception):
    """PACHA stops at a chosen record, as a power cut does (IFR-1, QA-4)."""


def _stop() -> None:
    raise _ImportStoppedError


def _kinds(records: list[Record]) -> list[str]:
    """List the types of some records, in order."""
    return [record.type for record in records]


def test_a_failed_copy_of_the_cards_last_file_still_groups_the_card(tmp_path: Path) -> None:
    # Arrange: three photos 10 s apart, and the card comes loose while its third file copies.
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 10]))

        def comes_loose(copied: int) -> None:
            if copied == 3:
                message = "the card reader came loose"
                raise OSError(message)

        world.store.after_copy = comes_loose
        # Act
        with pytest.raises(OSError, match="came loose"):
            world.import_card(CARD)
        world.store.after_copy = None
        # Assert: the third medium is recorded unverified, and the import grouped the card before
        # it stopped, so a second import only copies the third file again (UC-14 E3.1, V1.2).
        assert _one_medium_per_file(world, 3)
        assert len(world.sequences()) == 1
        before = len(world.outbox.appended)
        world.import_card(CARD)
        [again] = world.outbox.appended[before:]
        assert (again.type, again.body["file_state"]) == ("CardMedium", "available")
        assert _one_medium_per_file(world, 3)


def test_an_import_stopped_before_its_grouping_leaves_the_grouping_to_the_next_import(
    tmp_path: Path,
) -> None:
    # Arrange: three photos 10 s apart; PACHA stops right after the third medium's record.
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 10]))
        TwoComputers.after_appends(world, 4, _stop)
        with pytest.raises(_ImportStoppedError):
            world.import_card(CARD)
        assert not world.sequences()
        made = len(world.outbox.appended)
        # Act: the coordinator imports the card again after the restart.
        world.import_card(CARD)
        # Assert: the import found no new file and wrote the card's one sequence (IFR-1).
        assert _kinds(world.outbox.appended[made:]) == ["Sequence", "CardMedium", "CardMedium"]
        assert _one_medium_per_file(world, 3)


@pytest.mark.parametrize(
    "laptop_sends_first",
    [True, False],
    ids=["grouping stamped first", "discarded card stamped first"],
)
def test_a_cancel_after_the_other_computer_grouped_keeps_the_card_for_a_later_import(
    tmp_path: Path, *, laptop_sends_first: bool
) -> None:
    # Arrange: twelve photos in two bursts. The office records the card and four files, which
    # a synchronise carries; the laptop then imports the eight others and groups the card, and
    # the coordinator cancels the office's import. The laptop's record file reaches both
    # computers before the office's discarded card or after it, since either file may take the
    # earlier notary stamp (D-1091). In the second order, the laptop's grouping records of the
    # four files arrive after the discarded card that withdrew their recordings.
    with TwoComputers.open(tmp_path, real_outbox=True) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        office, laptop = computers.office, computers.laptop

        def laptop_imports_then_cancel(copied: int) -> None:
            if copied != 5:
                return
            computers.synchronise(office)
            laptop.import_card(CARD)
            if laptop_sends_first:
                computers.synchronise(laptop)
            [running] = [task for task in office.tasks() if task.state is TaskState.RUNNING]
            office.shell.service.cancel_task(office.coordinator, running.task)

        office.store.after_copy = laptop_imports_then_cancel
        # Act: the office's discarded card reaches both computers, then any record that the
        # laptop still keeps waiting.
        office.import_card(CARD)
        office.store.after_copy = None
        computers.synchronise(office)
        computers.synchronise(laptop)
        # Assert: the four files have no medium left on either computer, since only the office
        # recorded them and a grouping's record gives no medium back (UC-14 V15.2). The card
        # keeps its row through the laptop's own card record.
        assert _kinds(laptop.outbox.appended)[0] == "Card"
        for world in (office, laptop):
            assert (len(world.cards()), len(world.card_media())) == (1, 8)
        assert (len(office.store.copies), len(laptop.store.copies)) == (0, 8)
        assert [task.state for task in laptop.tasks()] == [TaskState.FINISHED]
        # Act: the coordinator gives the card to the laptop again (UC-14 V1).
        made = len(laptop.outbox.appended)
        laptop.import_card(CARD)
        computers.synchronise(laptop)
        # Assert: the laptop copies the four files once and groups the card again.
        assert len(fingerprints_recorded(laptop.outbox.appended[made:])) == 4
        assert len(laptop.store.copies) == 12
        for world in (office, laptop):
            assert _one_medium_per_file(world, 12)
        assert _grouping(office) == _grouping(laptop)


def _correct_clock(laptop: MediaWorld) -> None:
    """Correct the card's clock on the laptop: it ran an hour fast, as IMG_0001 shows."""
    laptop.reads.visits = {RETRIEVAL: retrieval(HOUR)}
    control = ControlPhotoTime(control_photo=CONTROL, real_time=FIRST_PHOTO - HOUR)
    laptop.service.correct_clock(laptop.coordinator, Card.id_of(LABEL), [control])


def _move_held_sequence(laptop: MediaWorld) -> None:
    """Move IMG_0005 on the laptop; a batch holds its sequence, so the move takes it whole."""
    medium = {row.file_name: row for row in laptop.card_media()}["IMG_0005.JPG"]
    laptop.hold("BatchMembership", SequenceId(uuid.UUID(medium.sequence)), batch=str(uuid.uuid4()))
    laptop.service.move_media(laptop.coordinator, {MediaId(uuid.UUID(medium.id))}, TARGET)


def _bin_first_photo(laptop: MediaWorld) -> None:
    """Send IMG_0001 to «Papelera» on the laptop; the photo opened the first burst's sequence."""
    change_photo(laptop, "IMG_0001.JPG", FileState.IN_THE_RECYCLE_BIN, "shows a face")


def _restore_first_photo(laptop: MediaWorld) -> None:
    _bin_first_photo(laptop)
    change_photo(laptop, "IMG_0001.JPG", FileState.AVAILABLE)


def _repair_first_burst(laptop: MediaWorld) -> None:
    """Send the first burst's sequence to repair, since IMG_0001 does not open (UC-02 E1.2)."""
    first = _by_name(laptop)["IMG_0001.JPG"]
    laptop.store.copies[PurePosixPath(first.store_path)] = b"not a photo"
    laptop.service.send_sequence_to_repair(
        laptop.shell.member, SequenceId(uuid.UUID(first.sequence)), None
    )
    assert _states(laptop)["IMG_0001.JPG"] == FileState.UNREADABLE.value


def _repair_gone_photo(laptop: MediaWorld) -> None:
    """Send the first burst's sequence to repair, whose record names the gone IMG_0001 (RP14)."""
    _bin_first_photo(laptop)
    sequence = SequenceId(uuid.UUID(_by_name(laptop)["IMG_0001.JPG"].sequence))
    laptop.service.send_sequence_to_repair(laptop.shell.member, sequence, None)


def _decide_on_gone_photo(laptop: MediaWorld) -> None:
    """Have the first burst's sequence answered without the gone IMG_0001 (GF10)."""
    _bin_first_photo(laptop)
    [medium] = _media_of(laptop, ["IMG_0001.JPG"])
    decision = LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA
    laptop.service.mark_medium_lost(laptop.coordinator, medium, "shows a face", decision)


@pytest.mark.parametrize(
    "act",
    [
        _correct_clock,
        _move_held_sequence,
        _bin_first_photo,
        _restore_first_photo,
        _repair_first_burst,
        _repair_gone_photo,
        _decide_on_gone_photo,
    ],
    ids=[
        "clock correction",
        "move of a held sequence",
        "move to Papelera",
        "restore from Papelera",
        "repair of a photo that does not open",
        "repair that names a gone photo",
        "decision on a gone photo",
    ],
)
def test_an_act_between_the_grouping_and_a_cancel_keeps_no_cancelled_file(
    tmp_path: Path, act: "Callable[[MediaWorld], None]"
) -> None:
    # Arrange: as in the test above, the office records the card and four files and the laptop
    # groups the card. The laptop then writes IMG_0001 again, in the sequence that the photo
    # opened, before the coordinator cancels the office's import (MC9, MI18).
    with TwoComputers.open(tmp_path, real_outbox=True) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        office, laptop = computers.office, computers.laptop

        def laptop_acts_then_cancel(copied: int) -> None:
            if copied != 5:
                return
            computers.synchronise(office)
            laptop.import_card(CARD)
            laptop.shell.later()
            act(laptop)
            computers.synchronise(laptop)
            [running] = [task for task in office.tasks() if task.state is TaskState.RUNNING]
            office.shell.service.cancel_task(office.coordinator, running.task)

        office.store.after_copy = laptop_acts_then_cancel
        # Act: the office's discarded card reaches both computers.
        office.import_card(CARD)
        office.store.after_copy = None
        computers.synchronise(office)
        computers.synchronise(laptop)
        # Assert: the act's record of IMG_0001 keeps no medium, so the four files that only the
        # office recorded have none left on either computer (UC-14 E16.1, V15.2).
        for world in (office, laptop):
            assert len(world.card_media()) == 8
        # Act: the coordinator gives the card to the laptop again (UC-14 V1).
        made = len(laptop.outbox.appended)
        laptop.import_card(CARD)
        computers.synchronise(laptop)
        # Assert: the laptop copies the four files again, so the store holds all twelve.
        assert len(fingerprints_recorded(laptop.outbox.appended[made:])) == 4
        assert len(laptop.store.copies) == 12


def test_a_clock_correction_that_missed_the_second_import_undoes_no_whole_copy(
    tmp_path: Path,
) -> None:
    # Arrange: the office's copy of the last photo fails its check, and the laptop receives the
    # card. The office then imports the card again, and the photo becomes available (UC-14 V1).
    with TwoComputers.open(tmp_path) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, [10, 10]))
        office, laptop = computers.office, computers.laptop
        office.store.spoiled.add("DCIM/100MEDIA/IMG_0003.JPG")
        office.import_card(CARD)
        computers.synchronise(office)
        assert _states(laptop)["IMG_0003.JPG"] == FileState.UNVERIFIED.value
        office.store.spoiled.clear()
        office.shell.later()
        office.import_card(CARD)
        # Act: the laptop corrects the clock before the second import reaches it (UC-14 E19).
        laptop.shell.later(2)
        _correct_clock(laptop)
        computers.synchronise(office)
        computers.synchronise(laptop)
        # Assert: the laptop's record only repeats the state of the failed copy (GF9).
        for world in (office, laptop):
            assert _states(world)["IMG_0003.JPG"] == FileState.AVAILABLE.value


def _states(world: MediaWorld) -> dict[str, str]:
    """Read the state of each photo by the name of its file."""
    return {name: row.file_state for name, row in world.media_by_name().items()}


def _by_name(world: MediaWorld) -> dict[str, CardMediumRow]:
    """Read the card media rows by the name of their file."""
    return {row.file_name: row for row in world.card_media()}


def _media_of(world: MediaWorld, names: "Iterable[str]") -> set[MediaId]:
    """Give the identifiers of the media with the given file names."""
    rows = _by_name(world)
    return {MediaId(uuid.UUID(rows[name].id)) for name in names}


def _move_two_photos(laptop: MediaWorld) -> None:
    """Move IMG_0001 and IMG_0002 to the target deployment, which cuts the first burst."""
    names = ("IMG_0001.JPG", "IMG_0002.JPG")
    laptop.service.move_media(laptop.coordinator, _media_of(laptop, names), TARGET)


def _move_whole_card(laptop: MediaWorld) -> None:
    """Move every medium of the card, so the card moves too (UC-14 V3.2)."""
    laptop.service.move_media(laptop.coordinator, _media_of(laptop, _by_name(laptop)), TARGET)


def _regroup_by_the_hour(laptop: MediaWorld) -> None:
    """Regroup the card with an interval of one hour, which joins its two bursts."""
    laptop.service.regroup_sequences(laptop.coordinator, Card.id_of(LABEL), HOUR)


def _first_photo_time(world: MediaWorld) -> object:
    return dt.datetime.fromisoformat(_by_name(world)["IMG_0001.JPG"].timestamp)


def _two_photos_deployments(world: MediaWorld) -> object:
    rows = _by_name(world)
    return {rows["IMG_0001.JPG"].deployment, rows["IMG_0002.JPG"].deployment}


def _card_deployment(world: MediaWorld) -> object:
    [card] = world.cards()
    return card.deployment


def _card_interval(world: MediaWorld) -> object:
    [card] = world.cards()
    assert card.grouping_interval is not None
    return dt.timedelta(microseconds=card.grouping_interval)


def _rows(world: MediaWorld) -> tuple[object, ...]:
    """Read what an act may change: each medium's time, deployment and sequence, and the card."""
    media = sorted((r.file_name, r.timestamp, r.deployment, r.sequence) for r in world.card_media())
    cards = [(r.deployment, r.grouping_interval) for r in world.cards()]
    return media, cards, sorted(row.id for row in world.sequences())


@pytest.mark.parametrize(
    ("act", "read", "expected"),
    [
        (_correct_clock, _first_photo_time, CORRECTED_FIRST_PHOTO),
        (_move_two_photos, _two_photos_deployments, {str(TARGET)}),
        (_move_whole_card, _card_deployment, str(TARGET)),
        (_regroup_by_the_hour, _card_interval, HOUR),
    ],
    ids=["clock correction", "move of two photos", "move of the card", "regrouping"],
)
def test_an_import_that_arrives_after_an_act_leaves_the_act_on_both_computers(
    tmp_path: Path,
    act: "Callable[[MediaWorld], None]",
    read: "Callable[[MediaWorld], object]",
    expected: object,
) -> None:
    # Arrange: the office and the laptop each import the whole card before they exchange
    # records, as when the office works offline (UC-14 E16). The laptop then acts on the card.
    with TwoComputers.open(tmp_path, real_outbox=True) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        office, laptop = computers.office, computers.laptop
        office.import_card(CARD)
        laptop.import_card(CARD)
        laptop.shell.later()
        act(laptop)
        acted = _rows(laptop)
        # Act: the act's records reach the office, then the office's import reaches the laptop.
        computers.synchronise(laptop)
        computers.synchronise(office)
        # Assert: a row keeps the body of its latest record, so the act's time, deployment and
        # interval stay on both computers, whatever the order of arrival (MC10, D-694).
        for world in (office, laptop):
            assert read(world) == expected
            assert _rows(world) == acted


def test_a_discarded_card_that_arrives_while_the_laptop_copies_keeps_the_card_met_at_its_read(
    tmp_path: Path,
) -> None:
    # Arrange: twelve photos in two bursts. The office records the card and four files, which
    # a synchronise carries to the laptop, and the coordinator cancels the office's import at its
    # seventh copy. The laptop then reads the card, so it meets the card and the four files.
    with TwoComputers.open(tmp_path, real_outbox=True) as computers:
        computers.add_card(CARD, burst(FIRST_PHOTO, TWO_BURSTS))
        office, laptop = computers.office, computers.laptop
        computers.after_appends(office, 5, lambda: computers.synchronise(office))
        office.cancel_import_at(7)
        office.import_card(CARD)
        office.store.after_copy = None
        # Act: the office's discarded card reaches the laptop after its card and first file.
        computers.after_appends(laptop, 2, lambda: computers.synchronise(office))
        laptop.import_card(CARD)
        computers.synchronise(laptop)
        # Assert: the laptop's own card record keeps the card's row, and the laptop copied the
        # four files that the discarded card took back, so its task counts twelve files.
        assert _kinds(laptop.outbox.appended)[:2] == ["Card", "CardMedium"]
        assert len(laptop.store.copies) == 12
        [task] = laptop.tasks()
        assert (task.state, task.progress.units_done, task.progress.units_total) == (
            TaskState.FINISHED,
            12,
            12,
        )
        for world in (office, laptop):
            assert len(world.cards()) == 1
            assert _one_medium_per_file(world, 12)
        assert _grouping(office) == _grouping(laptop)


@settings(
    max_examples=12,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(
    gaps=st.lists(st.sampled_from([5, 29, 30, 31, 120]), min_size=1, max_size=5),
    office_files=st.integers(min_value=0, max_value=6),
    shared=st.booleans(),
)
def test_any_split_of_one_card_leaves_each_file_one_medium_and_the_card_one_grouping(
    tmp_path_factory: pytest.TempPathFactory, gaps: list[int], office_files: int, *, shared: bool
) -> None:
    # Arrange: the office records any number of files before the laptop starts, and its records
    # reach the laptop before the laptop copies, or only after both imports end.
    files = burst(FIRST_PHOTO, gaps)
    with TwoComputers.open(tmp_path_factory.mktemp("split")) as computers:
        computers.add_card(CARD, files)
        # Act
        computers.import_at_once(CARD, office_files=office_files, shared=shared)
        office, laptop = computers.office, computers.laptop
        # Assert: one medium per file and the same sequences on both computers, and every
        # computer that grouped wrote those sequences, so a second grouping changed nothing.
        for world in (office, laptop):
            assert _one_medium_per_file(world, len(files))
        assert _grouping(office) == _grouping(laptop)
        written = Counter(_sequences_written(office) + _sequences_written(laptop))
        assert written
        assert set(written) == {row.id for row in laptop.sequences()}
