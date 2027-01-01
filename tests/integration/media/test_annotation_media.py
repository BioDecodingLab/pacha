"""Integration tests of what Media serves the annotation screen, over Media's real file (UC-02).

Each test imports an invented card of four photos, which a gap of 50 s cuts into two sequences of
two photos (D-260). A test then changes a file's state, or takes media off this computer, and
reads the result through the query.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import pytest

from pacha.media.card_files import MediaDigests
from pacha.media.tables import MediaRow
from pacha.shared_kernel.dtos import MediaFile
from pacha.shared_kernel.enumerations import FileState, MediaKind, Role
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldOfASequenceId,
    MediaId,
    PersonId,
    SequenceId,
)
from tests.support.change_queries import CARD
from tests.support.fake_people import FakePeople
from tests.support.media import FakeAssignments
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst


@pytest.fixture(name="world")
def _world(tmp_path: Path) -> Iterator[MediaWorld]:
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 50, 10]))
        world.import_card(CARD)
        yield world


def _people(world: MediaWorld) -> FakePeople:
    people = world.ports.people
    assert isinstance(people, FakePeople)
    return people


def _assignments(world: MediaWorld) -> FakeAssignments:
    assignments = world.ports.assignments
    assert isinstance(assignments, FakeAssignments)
    return assignments


def _first_photo(world: MediaWorld) -> MediaId:
    return MediaId(uuid.UUID(min(world.card_media(), key=lambda r: r.file_name).id))


def _damage_copy_here(world: MediaWorld, medium: MediaId) -> None:
    """Make the photo's copy on this computer fail to decode."""
    (row,) = [found for found in world.card_media() if found.id == str(medium)]
    world.store.copies[PurePosixPath(row.store_path)] = b"not a photo"


def _put_in_state(world: MediaWorld, medium: MediaId, state: FileState) -> None:
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        MediaRow.update(file_state=state.value).where(MediaRow.id == str(medium)).execute()


def _sequences_by_time(world: MediaWorld) -> list[SequenceId]:
    return [
        SequenceId(uuid.UUID(row.id))
        for row in sorted(world.sequences(), key=lambda r: r.captured_at)
    ]


def _hidden(medium: MediaId) -> MediaFile:
    return MediaFile(medium=medium, kind=None, content=None, opens=False)


def test_an_erased_file_shows_nothing_even_to_a_coordinator(world: MediaWorld) -> None:
    _people(world).give(world.coordinator, Role.COORDINATOR)
    medium = _first_photo(world)
    _put_in_state(world, medium, FileState.ERASED)

    shown = world.service.get_medium(world.coordinator, medium)

    assert shown == _hidden(medium)


@pytest.mark.parametrize("state", [FileState.IN_THE_RECYCLE_BIN, FileState.RETAINED])
def test_a_file_that_only_coordinators_open_shows_nothing_to_an_annotator(
    world: MediaWorld, state: FileState
) -> None:
    annotator = _people(world).give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    medium = _first_photo(world)
    _put_in_state(world, medium, state)

    shown = world.service.get_medium(annotator, medium)

    assert shown == _hidden(medium)


@pytest.mark.parametrize("state", [FileState.IN_THE_RECYCLE_BIN, FileState.RETAINED])
def test_a_file_that_only_coordinators_open_shows_to_a_coordinator(
    world: MediaWorld, state: FileState
) -> None:
    _people(world).give(world.coordinator, Role.COORDINATOR)
    medium = _first_photo(world)
    _put_in_state(world, medium, state)

    shown = world.service.get_medium(world.coordinator, medium)

    assert (shown.kind, shown.opens) == (MediaKind.STILL, True)
    assert shown.content


@pytest.mark.parametrize("copy_here", [b"not a photo", None], ids=["damaged", "missing"])
def test_a_file_in_the_recycle_bin_comes_only_from_this_computer(
    world: MediaWorld, *, copy_here: bytes | None
) -> None:
    _people(world).give(world.coordinator, Role.COORDINATOR)
    medium = _first_photo(world)
    # A whole copy waits in the cloud store, so a fetch would show the photo.
    world.cloud.files[medium] = world.store.read(medium)
    if copy_here is None:
        world.store.remove_file(medium)
    else:
        _damage_copy_here(world, medium)
    _put_in_state(world, medium, FileState.IN_THE_RECYCLE_BIN)

    shown = world.service.get_medium(world.coordinator, medium)

    assert shown == MediaFile(medium=medium, kind=MediaKind.STILL, content=copy_here, opens=False)
    assert medium not in world.cloud.fetched


@pytest.mark.parametrize("store_answers", [True, False])
def test_a_photo_that_no_store_gives_does_not_open_and_carries_no_content(
    world: MediaWorld, *, store_answers: bool
) -> None:
    annotator = _people(world).give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    medium = _first_photo(world)
    world.store.remove_file(medium)
    # The cloud store lacks the file while it answers, and gives nothing while it is out of reach.
    world.cloud.answers = store_answers

    shown = world.service.get_medium(annotator, medium)

    # The window marks a photo that does not open, whatever kept its file away (UC-02 E1.1).
    assert shown == MediaFile(medium=medium, kind=MediaKind.STILL, content=None, opens=False)


def test_a_damaged_copy_here_comes_again_from_the_cloud_store_and_shows(world: MediaWorld) -> None:
    annotator = _people(world).give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    medium = _first_photo(world)
    whole = world.store.read(medium)
    world.cloud.files[medium] = whole
    _damage_copy_here(world, medium)

    shown = world.service.get_medium(annotator, medium)

    assert shown == MediaFile(medium=medium, kind=MediaKind.STILL, content=whole, opens=True)


@pytest.mark.parametrize("store_answers", [True, False])
def test_a_damaged_copy_that_no_store_replaces_does_not_open(
    world: MediaWorld, *, store_answers: bool
) -> None:
    annotator = _people(world).give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    medium = _first_photo(world)
    _damage_copy_here(world, medium)
    world.cloud.answers = store_answers

    shown = world.service.get_medium(annotator, medium)

    # The contract of get_medium gives the file read from this computer, whether or not it opens.
    assert shown == MediaFile(
        medium=medium, kind=MediaKind.STILL, content=b"not a photo", opens=False
    )


def test_a_photo_that_its_card_already_held_broken_does_not_open_from_the_cloud_store(
    world: MediaWorld,
) -> None:
    annotator = _people(world).give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    medium, broken = _first_photo(world), b"cut short on the card"
    with world.own.transaction():
        # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
        MediaRow.update(fingerprint=str(MediaDigests.of(broken).fingerprint)).where(
            MediaRow.id == str(medium)
        ).execute()
    world.store.remove_file(medium)
    world.cloud.files[medium] = broken

    shown = world.service.get_medium(annotator, medium)

    # The file is the one imported, so its fingerprint fits, and only a reader finds the fault.
    assert shown == MediaFile(medium=medium, kind=MediaKind.STILL, content=broken, opens=False)


def test_the_room_needed_adds_up_every_medium_that_has_not_arrived(world: MediaWorld) -> None:
    later = _sequences_by_time(world)[-1]
    assignment = AssignmentId(uuid.uuid4())
    _assignments(world).assignment_batches[assignment] = BatchId(uuid.uuid4())
    _assignments(world).batches[_assignments(world).assignment_batches[assignment]] = {later}
    late = [row for row in world.card_media() if row.sequence == str(later)]
    sizes = {row.id: row.size_bytes for row in world.media()}
    for row in late:
        world.store.remove_file(MediaId(uuid.UUID(row.id)))

    wait = world.service.get_media_wait(world.coordinator, assignment)

    assert len(late) == 2
    assert (wait.sequences_waiting, wait.room_needed) == (1, sum(sizes[row.id] for row in late))


def test_only_the_review_fields_whose_media_have_not_arrived_wait(world: MediaWorld) -> None:
    earlier, later = _sequences_by_time(world)
    _assignments(world).review_fields[world.coordinator] = {
        FieldOfASequenceId(uuid.uuid4()): earlier,
        FieldOfASequenceId(uuid.uuid4()): later,
    }
    for row in world.card_media():
        if row.sequence == str(later):
            world.store.remove_file(MediaId(uuid.UUID(row.id)))

    waiting = world.service.count_fields_waiting_for_media(world.coordinator)

    assert waiting == 1
