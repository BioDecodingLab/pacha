"""Unit tests of the views that a take reads: the person, and the size of a batch's media.

Each test arranges rows in the owners' files of its own data folder, as the owners' commands
would write them, and reads them back through the kernel's read-only views (D-1038, D-1057). A
take refuses a person who is inactive or lacks the role in force (UC-01 E4), and compares the
size of the batch's media with the room above the 2 GB the disk keeps free (UC-01 E5, D-593).
"""

import uuid
from collections.abc import Sequence
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.enumerations import PersonStatus, Role, RoleGrantState
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchId, PersonId, SequenceId
from pacha.shared_kernel.values import PersonReading
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView, PeopleView
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

# A season's video reaches a few gigabytes, so sizes up to 1 TiB cover every real medium.
_SIZES: Final = st.integers(min_value=0, max_value=2**40)


def _person(
    files: ModuleFiles, status: PersonStatus, *grants: tuple[Role, RoleGrantState]
) -> PersonId:
    person = PersonId(uuid.uuid4())
    files.arrange(Module.SYNCHRONISATION, "person", {"id": person, "status": status})
    for role, state in grants:
        files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(person, role, state))
    return person


def _people(files: ModuleFiles) -> PeopleView:
    # The fake clock stands at START, so each arranged grant stands in its state (D-371).
    return PeopleView(files.owner_file(Module.SYNCHRONISATION), FakeClock())


def _member(files: ModuleFiles, batch: BatchId, sequence: SequenceId, *, held: bool = True) -> None:
    row = {"batch": batch, "sequence": sequence, "held": held}
    files.arrange(Module.ANNOTATION, "batch_membership", row)


def _doubt(files: ModuleFiles, batch: BatchId, sequence: SequenceId, *, held: bool = True) -> None:
    # A review batch holds a doubtful field of the sequence, never the sequence itself (UC-06 V5).
    [field] = files.arrange(Module.ANNOTATION, "field_of_a_sequence", {"sequence": sequence})
    row = {"review_batch": batch, "field_of_a_sequence": field, "held": held}
    files.arrange(Module.ANNOTATION, "held_field", row)


def _media(files: ModuleFiles, *media: tuple[SequenceId, int]) -> None:
    # Each medium of a card is a row of «media» with its size and a row of «card_medium» with
    # the same identifier that names its sequence.
    identifiers = [str(uuid.uuid4()) for _ in media]
    sized = (
        {"id": medium, "size_bytes": size}
        for medium, (_, size) in zip(identifiers, media, strict=True)
    )
    placed = (
        {"id": medium, "sequence": at} for medium, (at, _) in zip(identifiers, media, strict=True)
    )
    files.arrange(Module.MEDIA, "media", *sized)
    files.arrange(Module.MEDIA, "card_medium", *placed)


def _media_view(files: ModuleFiles) -> MediaView:
    batches = BatchView(files.owner_file(Module.ANNOTATION))
    deployments = DeploymentView(files.owner_file(Module.FIELD_REGISTER))
    return MediaView(files.owner_file(Module.MEDIA), batches, deployments)


def _new_sequences(count: int) -> list[SequenceId]:
    return [SequenceId(uuid.uuid4()) for _ in range(count)]


def test_an_active_person_reads_her_granted_roles_and_no_one_else_s(
    module_files: ModuleFiles,
) -> None:
    granted = (Role.ANNOTATOR, RoleGrantState.GRANTED)
    holder = _person(module_files, PersonStatus.ACTIVE, granted)
    _person(module_files, PersonStatus.ACTIVE, (Role.COORDINATOR, RoleGrantState.GRANTED))

    reading = _people(module_files).get_person(holder)

    assert reading == PersonReading(
        status=PersonStatus.ACTIVE, roles_in_force=frozenset({Role.ANNOTATOR})
    )


def test_a_person_whose_grants_expired_or_were_withdrawn_holds_no_role_in_force(
    module_files: ModuleFiles,
) -> None:
    holder = _person(
        module_files,
        PersonStatus.ACTIVE,
        (Role.ANNOTATOR, RoleGrantState.EXPIRED),
        (Role.EXPERT, RoleGrantState.WITHDRAWN),
    )

    reading = _people(module_files).get_person(holder)

    assert reading.roles_in_force == frozenset()


def test_an_inactive_person_reads_inactive_beside_the_grants_she_keeps(
    module_files: ModuleFiles,
) -> None:
    holder = _person(module_files, PersonStatus.INACTIVE, (Role.ANNOTATOR, RoleGrantState.GRANTED))

    reading = _people(module_files).get_person(holder)

    # The take refuses her for her status, so the view gives the status as the file keeps it.
    assert reading == PersonReading(
        status=PersonStatus.INACTIVE, roles_in_force=frozenset({Role.ANNOTATOR})
    )


def test_a_person_that_the_file_does_not_hold_is_an_unknown_identifier(
    module_files: ModuleFiles,
) -> None:
    _person(module_files, PersonStatus.ACTIVE, (Role.ANNOTATOR, RoleGrantState.GRANTED))
    stranger = PersonId(uuid.uuid4())

    with pytest.raises(UnknownIdentifierError, match=str(stranger)):
        _people(module_files).get_person(stranger)


def test_an_annotation_batch_holds_its_member_sequences_but_not_one_that_left(
    module_files: ModuleFiles,
) -> None:
    batch = BatchId(uuid.uuid4())
    first, second, freed = _new_sequences(3)
    _member(module_files, batch, first)
    _member(module_files, batch, second)
    _member(module_files, batch, freed, held=False)
    _member(module_files, BatchId(uuid.uuid4()), SequenceId(uuid.uuid4()))

    sequences = BatchView(module_files.owner_file(Module.ANNOTATION)).sequences_of(batch)

    assert sequences == {first, second}


def test_a_review_batch_holds_the_sequences_of_its_held_doubtful_fields(
    module_files: ModuleFiles,
) -> None:
    batch = BatchId(uuid.uuid4())
    doubted, released = _new_sequences(2)
    _doubt(module_files, batch, doubted)
    _doubt(module_files, batch, released, held=False)

    sequences = BatchView(module_files.owner_file(Module.ANNOTATION)).sequences_of(batch)

    assert sequences == {doubted}


def test_a_batch_that_the_file_lacks_holds_no_sequence(module_files: ModuleFiles) -> None:
    _member(module_files, BatchId(uuid.uuid4()), SequenceId(uuid.uuid4()))

    sequences = BatchView(module_files.owner_file(Module.ANNOTATION)).sequences_of(
        BatchId(uuid.uuid4())
    )

    assert sequences == set()


def test_the_media_size_of_a_batch_of_one_sequence_adds_its_own_media(
    module_files: ModuleFiles,
) -> None:
    batch = BatchId(uuid.uuid4())
    held, other = _new_sequences(2)
    _member(module_files, batch, held)
    _media(module_files, (held, 300), (held, 700), (other, 5_000))

    size = _media_view(module_files).total_size(batch)

    assert size == 1_000


def test_the_media_size_of_a_batch_of_several_sequences_leaves_out_a_sequence_that_left(
    module_files: ModuleFiles,
) -> None:
    batch = BatchId(uuid.uuid4())
    first, second, freed = _new_sequences(3)
    for sequence in (first, second):
        _member(module_files, batch, sequence)
    _member(module_files, batch, freed, held=False)
    _media(module_files, (first, 100), (second, 200), (second, 300), (freed, 4_000))

    size = _media_view(module_files).total_size(batch)

    assert size == 600


def test_the_media_size_of_a_review_batch_adds_the_media_of_its_doubted_sequences(
    module_files: ModuleFiles,
) -> None:
    batch = BatchId(uuid.uuid4())
    doubted, released = _new_sequences(2)
    _doubt(module_files, batch, doubted)
    _doubt(module_files, batch, released, held=False)
    _media(module_files, (doubted, 2_048), (doubted, 1_024), (released, 9_999))

    size = _media_view(module_files).total_size(batch)

    assert size == 3_072


def test_a_batch_whose_sequences_have_no_media_needs_no_room(module_files: ModuleFiles) -> None:
    batch = BatchId(uuid.uuid4())
    _member(module_files, batch, SequenceId(uuid.uuid4()))
    _media(module_files, (SequenceId(uuid.uuid4()), 512))

    size = _media_view(module_files).total_size(batch)

    assert size == 0


@pytest.fixture(scope="module")
def shared_files(tmp_path_factory: pytest.TempPathFactory) -> ModuleFiles:
    # The examples of one property share this folder: each draws new batches and sequences, so
    # an earlier example's rows only add media that no later batch holds.
    return ModuleFiles(tmp_path_factory.mktemp("take-views"))


@given(
    held=st.lists(st.lists(_SIZES, max_size=4), max_size=6),
    outside=st.lists(st.lists(_SIZES, max_size=4), max_size=3),
)
def test_the_media_size_is_the_sum_over_the_held_sequences_alone(
    shared_files: ModuleFiles, held: Sequence[Sequence[int]], outside: Sequence[Sequence[int]]
) -> None:
    batch = BatchId(uuid.uuid4())
    members = _new_sequences(len(held))
    strangers = _new_sequences(len(outside))
    rows = ({"batch": batch, "sequence": sequence, "held": True} for sequence in members)
    shared_files.arrange(Module.ANNOTATION, "batch_membership", *rows)
    _media(
        shared_files,
        *(
            (sequence, size)
            for sequence, sizes in zip([*members, *strangers], [*held, *outside], strict=True)
            for size in sizes
        ),
    )

    size = _media_view(shared_files).total_size(batch)

    assert size == sum(sum(sizes) for sizes in held)
