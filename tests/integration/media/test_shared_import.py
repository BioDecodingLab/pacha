"""Two computers that import one card at once, over their real SQLite files and their real buses.

Each computer keeps its own data folder, and the records of one reach the other only through a
synchronise, as UC-14 E16 tells: the computer that records the card's last file alone groups the
card, and a cancel on one computer lets the other copy the files it skipped (UC-14 E16.1, V15).
An import that fails or stops after the card's last file leaves the grouping to the next import
of the card (UC-14 E3.1, IFR-1).
"""

from collections import Counter
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import TaskState
from pacha.shared_kernel.records import Record
from tests.support.media_exchange import TwoComputers, fingerprints_recorded
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst

CARD = "/cards/CAM03_R5"
TWO_BURSTS = [10] * 5 + [90] + [10] * 5
"""The gaps of twelve photos in two bursts of six, in seconds."""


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
        # it stopped, so a second import finds nothing to do (UC-14 E3.1).
        assert _one_medium_per_file(world, 3)
        assert len(world.sequences()) == 1
        before = len(world.outbox.appended)
        world.import_card(CARD)
        assert len(world.outbox.appended) == before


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
