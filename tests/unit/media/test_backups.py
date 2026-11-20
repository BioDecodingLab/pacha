"""The rules of a backup run: the step of each medium and the room the run needs (UC-15)."""

import dataclasses
import datetime as dt
import uuid

from hypothesis import given
from hypothesis import strategies as st

from pacha.media.backups import (
    BackupMedium,
    RunOutcome,
    Step,
    backup_steps,
    bytes_needed,
    is_chosen,
    medium_parts,
    step_for,
)
from pacha.media.domain import BackupPlace, ProtectedPassword, VerifiedCopy
from pacha.shared_kernel.dtos import BackupRequest
from pacha.shared_kernel.enumerations import BackupPlaceKind
from pacha.shared_kernel.identifiers import (
    BackupPlaceId,
    CardId,
    DeploymentId,
    MediaId,
    OrganisationId,
    PersonId,
)
from pacha.shared_kernel.values import Fingerprint

PLACE = BackupPlaceId(uuid.UUID(int=1))
CARD = CardId(uuid.UUID(int=2))
OTHER_CARD = CardId(uuid.UUID(int=3))
DEPLOYMENT = DeploymentId(uuid.UUID(int=4))
AT = dt.datetime(2026, 1, 15, 9, 0, tzinfo=dt.UTC)
LOCKED = ProtectedPassword("an invented obscured form")
OLDER = ProtectedPassword("an older invented obscured form")
FINGERPRINT = Fingerprint("a" * 64)
MEMBERS_COPY = Fingerprint("b" * 64)


def _medium(
    number: int = 1,
    *,
    erased: bool = False,
    copy: bool | None = None,
    card: CardId = CARD,
    size: int = 100,
) -> BackupMedium:
    """Make a medium; copy is None for no copy, True for a counting one, False for a dropped one."""
    medium = MediaId(uuid.UUID(int=100 + number))
    held = None
    if copy is not None:
        made = VerifiedCopy.create(medium, PLACE, AT)
        held = made if copy else made.drop()
    return BackupMedium(
        id=medium,
        fingerprint=FINGERPRINT,
        size_bytes=size,
        erased=erased,
        carries_gps=False,
        shared_copy_fingerprint=None,
        file_name=f"IMG_{number:04}.JPG",
        card=card,
        deployment=DEPLOYMENT,
        copy=held,
    )


def _with_gps(medium: BackupMedium, *, members_copy: bool = True) -> BackupMedium:
    """Make the medium a photo with GPS, with or without a members' copy (MI13)."""
    shared = MEMBERS_COPY if members_copy else None
    return dataclasses.replace(medium, carries_gps=True, shared_copy_fingerprint=shared)


def _request(**changes: object) -> BackupRequest:
    fields: dict[str, object] = {
        "deployments": frozenset(),
        "cards": frozenset({CARD}),
        "every_card_not_backed_up": False,
        "backup_place": PLACE,
        "verify_again": False,
        "only_what_the_place_lacks": False,
    }
    fields.update(changes)
    return BackupRequest.model_validate(fields)


def test_a_named_medium_without_a_copy_is_copied() -> None:
    assert step_for(_medium(), _request(), chosen=True) is Step.COPY


def test_a_copy_that_failed_its_check_is_copied_again() -> None:
    assert step_for(_medium(copy=False), _request(), chosen=True) is Step.COPY


def test_a_held_copy_stays_unless_the_request_checks_it_again() -> None:
    held = _medium(copy=True)

    assert step_for(held, _request(), chosen=True) is Step.KEEP
    assert step_for(held, _request(verify_again=True), chosen=True) is Step.CHECK_AGAIN


def test_bringing_a_place_up_to_date_copies_no_media() -> None:
    assert step_for(_medium(), _request(only_what_the_place_lacks=True), chosen=True) is Step.KEEP


def test_a_held_copy_of_an_erased_file_leaves_the_place_even_when_not_named() -> None:
    assert step_for(_medium(erased=True, copy=True), _request(), chosen=False) is Step.DROP


def test_an_erased_file_without_a_copy_is_neither_copied_nor_dropped() -> None:
    assert step_for(_medium(erased=True), _request(), chosen=True) is Step.KEEP


def test_an_erased_file_whose_copy_failed_its_check_leaves_the_place() -> None:
    assert step_for(_medium(erased=True, copy=False), _request(), chosen=False) is Step.DROP


def test_a_medium_that_the_request_does_not_name_stays() -> None:
    assert step_for(_medium(), _request(), chosen=False) is Step.KEEP


def test_a_request_names_media_by_card_or_by_deployment() -> None:
    other = _medium(card=OTHER_CARD)

    assert is_chosen(_medium(), _request(), card_backed_up=False)
    assert not is_chosen(other, _request(), card_backed_up=False)
    by_deployment = _request(cards=frozenset(), deployments=frozenset({DEPLOYMENT}))
    assert is_chosen(other, by_deployment, card_backed_up=True)


def test_every_card_not_backed_up_names_only_such_cards() -> None:
    request = _request(cards=frozenset(), every_card_not_backed_up=True)

    assert is_chosen(_medium(card=OTHER_CARD), request, card_backed_up=False)
    assert not is_chosen(_medium(), request, card_backed_up=True)


def test_only_copies_need_room() -> None:
    steps = backup_steps(
        [
            (_medium(1, size=300), True),
            (_medium(2, size=50, copy=True), True),
            (_medium(3, size=70, erased=True, copy=True), False),
            (_medium(4, size=9), False),
        ],
        _request(verify_again=True),
    )

    assert [step for _, step in steps] == [Step.COPY, Step.CHECK_AGAIN, Step.DROP]
    assert bytes_needed(steps) == 300


def test_a_photo_with_gps_needs_room_for_its_original_and_its_members_copy() -> None:
    steps = [
        (_with_gps(_medium(1, size=300)), Step.COPY),
        (_with_gps(_medium(2, size=40), members_copy=False), Step.COPY),
        (_medium(3, size=7), Step.COPY),
    ]

    assert bytes_needed(steps) == 600 + 40 + 7


def test_a_photo_with_gps_keeps_a_locked_original_and_a_plain_members_copy() -> None:
    with_copy = _with_gps(_medium())
    without_copy = _with_gps(_medium(), members_copy=False)
    passwords = (LOCKED, OLDER)

    assert medium_parts(with_copy, passwords) == [
        (FINGERPRINT, (LOCKED, OLDER)),
        (MEMBERS_COPY, (None,)),
    ]
    assert medium_parts(without_copy, passwords) == [(FINGERPRINT, (LOCKED, OLDER))]
    assert medium_parts(_medium(), passwords) == [(FINGERPRINT, (None,))]


def test_a_failed_run_names_each_failed_file() -> None:
    outcome = RunOutcome(cancelled=False, failed=("IMG_0001.JPG", "IMG_0007.JPG"))

    assert outcome.failure().startswith("2 files failed")
    assert outcome.failure().endswith("IMG_0001.JPG, IMG_0007.JPG")


def test_a_failed_run_of_one_file_names_it_in_the_singular() -> None:
    outcome = RunOutcome(cancelled=False, failed=("IMG_0003.JPG",))

    assert outcome.failure() == "1 file failed its check or could not be read: IMG_0003.JPG"


@given(
    shapes=st.lists(
        st.tuples(
            st.integers(min_value=0, max_value=10**10),
            st.booleans(),
            st.sampled_from([None, True, False]),
            st.booleans(),
        ),
        max_size=12,
    ),
    verify_again=st.booleans(),
    lacking_only=st.booleans(),
)
def test_the_room_needed_is_the_size_of_the_files_without_a_counting_copy(
    shapes: list[tuple[int, bool, bool | None, bool]], *, verify_again: bool, lacking_only: bool
) -> None:
    media = [
        (_medium(n, size=size, erased=erased, copy=copy), chosen)
        for n, (size, erased, copy, chosen) in enumerate(shapes)
    ]
    request = _request(verify_again=verify_again, only_what_the_place_lacks=lacking_only)

    steps = backup_steps(media, request)

    expected = 0
    if not lacking_only:
        expected = sum(
            m.size_bytes for m, chosen in media if chosen and not m.erased and not m.held
        )
    assert bytes_needed(steps) == expected
    assert all(step is not Step.KEEP for _, step in steps)
    assert all((step is Step.DROP) == (m.erased and m.copy is not None) for m, step in steps)


def test_a_place_is_created_unlost_and_stays_lost_once_recorded() -> None:
    place = BackupPlace.create(
        "Disco A",
        BackupPlaceKind.DISK,
        PersonId(uuid.UUID(int=5)),
        OrganisationId(uuid.UUID(int=6)),
    )

    lost = place.mark_lost()

    assert (place.lost, place.last_run_at) == (False, None)
    assert lost.lost
    assert lost.record_run_at(AT).lost
    assert lost.record_run_at(AT).last_run_at == AT


def test_a_copy_keeps_one_identifier_per_medium_and_place() -> None:
    medium = MediaId(uuid.UUID(int=7))
    other = BackupPlaceId(uuid.UUID(int=8))

    first = VerifiedCopy.create(medium, PLACE, AT)
    again = VerifiedCopy.create(medium, PLACE, AT + dt.timedelta(days=1))

    assert first.id == again.id
    assert first.id != VerifiedCopy.create(medium, other, AT).id
    assert first.counts_as_verified
    assert not first.drop().counts_as_verified
    assert first.drop().id == first.id
