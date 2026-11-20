"""The rules that shape the backup screens' reads, checked without a file (UC-15)."""

# pylint: disable=duplicate-code  # Each test module of the backup builds its media the same way.

import datetime as dt
import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.media.backup_queries import (
    ErasedCopy,
    PlacedMedium,
    before_latest_run,
    chosen_deployments,
    holds_erased,
    left_without_copy,
    mode_of,
    not_yet_cleaned,
    plan_rows,
    progress_of,
)
from pacha.media.backups import BackupMedium, Step
from pacha.media.domain import VerifiedCopy
from pacha.shared_kernel.dtos import BackupRequest, DeploymentCopyPlan
from pacha.shared_kernel.enumerations import BackupMode
from pacha.shared_kernel.identifiers import BackupPlaceId, CardId, DeploymentId, MediaId
from pacha.shared_kernel.values import Fingerprint

PLACE = BackupPlaceId(uuid.UUID(int=1))
OTHER = BackupPlaceId(uuid.UUID(int=2))
DEPLOYMENT = DeploymentId(uuid.UUID(int=3))
SECOND = DeploymentId(uuid.UUID(int=4))
CARD = CardId(uuid.UUID(int=5))
OTHER_CARD = CardId(uuid.UUID(int=6))
RUN = dt.datetime(2026, 10, 22, 15, 0, tzinfo=dt.UTC)


def _request(**changes: object) -> BackupRequest:
    fields: dict[str, object] = {
        "deployments": frozenset(),
        "cards": frozenset(),
        "every_card_not_backed_up": False,
        "backup_place": PLACE,
        "verify_again": False,
        "only_what_the_place_lacks": False,
    }
    fields.update(changes)
    return BackupRequest.model_validate(fields)


def _medium(
    number: int,
    *,
    card: CardId = CARD,
    deployment: DeploymentId = DEPLOYMENT,
    copy: bool | None = None,
    erased: bool = False,
) -> BackupMedium:
    medium = MediaId(uuid.UUID(int=100 + number))
    held = None
    if copy is not None:
        held = VerifiedCopy(
            id=VerifiedCopy.id_of(medium, PLACE),
            verified_at=RUN,
            counts_as_verified=copy,
            media=medium,
            backup_place=PLACE,
        )
    return BackupMedium(
        id=medium,
        fingerprint=Fingerprint("a" * 64),
        size_bytes=1_000 * number,
        erased=erased,
        carries_gps=False,
        shared_copy_fingerprint=None,
        file_name=f"IMG_{number:04}.JPG",
        card=card,
        deployment=deployment,
        copy=held,
    )


def test_the_mode_follows_the_request() -> None:
    modes = [
        mode_of(_request(verify_again=True)),
        mode_of(_request(only_what_the_place_lacks=True)),
        mode_of(_request()),
    ]

    assert modes == [
        BackupMode.VERIFY_AGAIN,
        BackupMode.BRING_PLACE_UP_TO_DATE,
        BackupMode.COPY_MEDIA,
    ]


def test_a_named_deployment_shows_even_with_nothing_chosen_and_a_card_brings_its_own() -> None:
    request = _request(deployments=frozenset({SECOND}), cards=frozenset({CARD}))
    media = [(_medium(1), True), (_medium(2, deployment=SECOND), False)]

    found = chosen_deployments(request, media)

    assert found == [SECOND, DEPLOYMENT]


def test_the_plan_counts_copies_and_checks_again_but_never_a_drop() -> None:
    steps = [
        (_medium(1), Step.COPY),
        (_medium(2), Step.CHECK_AGAIN),
        (_medium(3, erased=True, copy=True), Step.DROP),
    ]

    rows = plan_rows([DEPLOYMENT, SECOND], {DEPLOYMENT: "CAM 205", SECOND: "CAM 206"}, steps)

    assert rows == (
        DeploymentCopyPlan(deployment=DEPLOYMENT, code="CAM 205", file_count=2, total_size=3_000),
        DeploymentCopyPlan(deployment=SECOND, code="CAM 206", file_count=0, total_size=0),
    )


def test_a_stopped_run_counts_only_the_cards_whose_files_all_verified() -> None:
    media = [
        (_medium(1, copy=True), True),
        (_medium(2, copy=True), True),
        (_medium(3, card=OTHER_CARD, copy=True), True),
        (_medium(4, card=OTHER_CARD), True),
        (_medium(5, copy=False), True),
    ]

    progress = progress_of(media[:4], place_lost=False)
    with_failed = progress_of(media, place_lost=False)

    assert (progress.files_verified, progress.files_missing) == (3, 1)
    assert progress.cards_that_may_be_erased == {CARD}
    assert with_failed.cards_that_may_be_erased == frozenset()


def test_a_lost_place_counts_nothing_verified() -> None:
    media = [(_medium(1, copy=True), True)]

    progress = progress_of(media, place_lost=True)

    assert (progress.files_verified, progress.files_missing) == (0, 1)
    assert progress.cards_that_may_be_erased == frozenset()


@given(st.lists(st.tuples(st.booleans(), st.sampled_from([None, True, False]), st.booleans())))
def test_progress_splits_each_chosen_file_that_still_exists_once(
    flags: list[tuple[bool, bool | None, bool]],
) -> None:
    media = [
        (_medium(n, copy=copy, erased=erased), chosen)
        for n, (chosen, copy, erased) in enumerate(flags, start=1)
    ]

    progress = progress_of(media, place_lost=False)

    existing = sum(chosen and not erased for chosen, _, erased in flags)
    assert progress.files_verified + progress.files_missing == existing


def test_a_place_holds_an_erased_file_until_a_run_follows_the_erasure() -> None:
    erased = dt.datetime(2026, 10, 24, tzinfo=dt.UTC)

    answers = [
        holds_erased(RUN, erased),
        holds_erased(erased + dt.timedelta(days=1), erased),
        holds_erased(None, erased),
        holds_erased(RUN, None),
    ]

    assert answers == [True, False, True, True]


def test_a_lost_place_stays_not_yet_cleaned_and_a_cleaned_one_leaves() -> None:
    erased = dt.datetime(2026, 11, 4, tzinfo=dt.UTC)
    copies = [
        ErasedCopy(PLACE, "ST07_R4_0233", erased),
        ErasedCopy(PLACE, "ST03_R2_0815", erased),
        ErasedCopy(OTHER, "ST03_R2_0815", erased),
    ]

    places = not_yet_cleaned(
        copies, {PLACE: RUN, OTHER: erased + dt.timedelta(days=6)}, {PLACE: True, OTHER: False}
    )

    assert list(places) == [PLACE]
    assert places[PLACE].lost
    assert [item.label for item in places[PLACE].still_holds] == ["ST03_R2_0815", "ST07_R4_0233"]


def test_losing_a_place_undoes_only_what_no_other_place_holds_whole() -> None:
    media = [
        PlacedMedium(CARD, DEPLOYMENT, on_place=True, held_elsewhere=True),
        PlacedMedium(CARD, DEPLOYMENT, on_place=True, held_elsewhere=True),
        PlacedMedium(OTHER_CARD, SECOND, on_place=True, held_elsewhere=False),
        PlacedMedium(OTHER_CARD, SECOND, on_place=False, held_elsewhere=True),
    ]

    cards, deployments = left_without_copy(media)

    assert cards == {OTHER_CARD}
    assert deployments == {SECOND}


def test_a_card_never_on_the_place_is_no_loss_of_the_place() -> None:
    media = [PlacedMedium(OTHER_CARD, DEPLOYMENT, on_place=False, held_elsewhere=False)]

    cards, deployments = left_without_copy(media)

    assert (cards, deployments) == (set(), set())


_HOUR = dt.timedelta(hours=1)


@pytest.mark.parametrize(
    ("ends", "latest_copy", "bound"),
    [
        ([], None, None),
        ([], RUN, None),
        ([RUN], RUN - _HOUR, None),
        ([RUN], RUN, None),
        ([RUN], RUN + _HOUR, RUN),
        ([RUN + _HOUR, RUN], RUN + _HOUR, RUN),
        ([RUN + _HOUR, RUN], RUN + 2 * _HOUR, RUN + _HOUR),
        ([RUN, RUN + _HOUR], RUN + 2 * _HOUR, RUN + _HOUR),
    ],
)
def test_the_latest_run_copies_after_the_run_before_it_ended(
    ends: list[dt.datetime], latest_copy: dt.datetime | None, bound: dt.datetime | None
) -> None:
    # A copy later than the last finished run belongs to a run that stopped or still goes, and
    # the runs come in any order.
    found = before_latest_run(ends, latest_copy)

    assert found == bound
