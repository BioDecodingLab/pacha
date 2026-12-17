"""Integration tests of what Media serves the annotation screen, over Media's real file (UC-02).

Each test imports an invented card of four photos, which a gap of 50 s cuts into two sequences of
two photos (D-260). A test then changes a file's state, or takes media off this computer, and
reads the result through the query.
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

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


def test_a_file_in_the_recycle_bin_shows_nothing_to_an_annotator(world: MediaWorld) -> None:
    annotator = _people(world).give(PersonId(uuid.uuid4()), Role.ANNOTATOR)
    medium = _first_photo(world)
    _put_in_state(world, medium, FileState.IN_THE_RECYCLE_BIN)

    shown = world.service.get_medium(annotator, medium)

    assert shown == _hidden(medium)


def test_a_file_in_the_recycle_bin_shows_to_a_coordinator_who_may_restore_it(
    world: MediaWorld,
) -> None:
    _people(world).give(world.coordinator, Role.COORDINATOR)
    medium = _first_photo(world)
    _put_in_state(world, medium, FileState.IN_THE_RECYCLE_BIN)

    shown = world.service.get_medium(world.coordinator, medium)

    assert (shown.kind, shown.opens) == (MediaKind.STILL, True)
    assert shown.content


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
