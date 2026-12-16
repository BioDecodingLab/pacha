"""A coordinator's act on a marked medium writes its record with the state before the mark.

The check of the cloud store marks a medium unverified on one computer and writes no record
(UC-10 E20.2). A regrouping, a clock correction, a move and the grouping that resumes an import
load the card's media from their rows and write them again, so each record must carry the state
that the records gave and never the mark. Otherwise the mark would reach every computer and end
the finding, and no run could verify the medium again by itself. Every card, person and photo is
invented.
"""

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import peewee
import pytest

from pacha.media.domain import Card, Sequence
from pacha.media.tables import CardMediumRow, MediaRow, SequenceRow
from pacha.shared_kernel.dtos import ControlPhotoTime
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import DeploymentId, MediaId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Fingerprint
from tests.contract_bindings.media.correct_clock import CONTROL, retrieval
from tests.support.media_world import FIRST_PHOTO, RETRIEVAL, MediaWorld, burst
from tests.support.store_check import SHARED, StoreScene

CARD = "/cards/CAM03_R4"
PLAIN = "IMG_0002.JPG"
TARGET = DeploymentId(uuid.UUID(int=32))
HOUR = dt.timedelta(hours=1)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[StoreScene]:
    """Import one invented card of five photos, upload its files and record it whole."""
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 50, 10, 10]))
        world.import_card(CARD)
        world.shell.later()
        made = StoreScene.over(world)
        made.upload()
        made.record_whole()
        yield made


def _mark_the_plain_photo(scene: StoreScene) -> tuple[MediaId, str | None, str | None]:
    """Spoil the photo's file, run the check, and give the photo and the state it held before."""
    before = scene.world.media_by_name()[PLAIN]
    scene.spoil(PLAIN)
    scene.run()
    assert scene.state(PLAIN) is FileState.UNVERIFIED
    return scene.medium(PLAIN), before.file_state_reason, before.file_state_since


def _regroup(scene: StoreScene) -> None:
    world = scene.world
    world.service.regroup_sequences(world.coordinator, Card.id_of("CAM03_R4"), dt.timedelta(60))


def _correct_clock(scene: StoreScene) -> None:
    world = scene.world
    world.reads.visits = {RETRIEVAL: retrieval(HOUR)}
    control = ControlPhotoTime(control_photo=CONTROL, real_time=FIRST_PHOTO - HOUR)
    world.service.correct_clock(world.coordinator, Card.id_of("CAM03_R4"), [control])


def _move(scene: StoreScene) -> None:
    world = scene.world
    world.service.move_media(world.coordinator, {scene.medium(PLAIN)}, TARGET)


def _group_again(scene: StoreScene) -> None:
    """Group a card whose import recorded every file and stopped before it grouped them (MI19).

    The rows go back to what an import leaves before its grouping: each medium names the sequence
    that it alone would open, and no sequence row exists. The grouping that the next import runs
    in the stopped import's place then moves each medium to its sequence. The test calls that
    grouping itself, because a full import would also copy the marked medium again, and that
    ends the mark by another rule (UC-14 V1.2).
    """
    world = scene.world
    card_id = Card.id_of("CAM03_R4")
    with world.own.transaction():
        prints = {row.id: row.fingerprint for row in MediaRow.select()}
        for medium, fingerprint in prints.items():
            alone = Sequence.id_of(card_id, Fingerprint(fingerprint))
            # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's update as a function.
            CardMediumRow.update(sequence=str(alone)).where(CardMediumRow.id == medium).execute()
        # The published Peewee stubs declare Model.delete through Self, which mypy refuses to read
        # on the class; ModelDelete builds the same DELETE query and passes mypy strict (D-1105).
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        peewee.ModelDelete(SequenceRow).execute()
    service = world.service
    card = service._find_card(card_id)  # noqa: SLF001  # pylint: disable=protected-access  # The grouping has no operation, so the test calls it.
    assert card is not None  # nosec B101 # The scene imported the card.
    service._group_card(card, world.coordinator)  # noqa: SLF001  # pylint: disable=protected-access  # The same grouping, which the card's import calls.


def _records_of(scene: StoreScene, since: int, medium: MediaId) -> list[Record]:
    """Give the CardMedium records of a medium that the act appended after the first ones."""
    return [
        record
        for record in scene.world.outbox.appended[since:]
        if record.type == "CardMedium" and record.body["id"] == str(medium)
    ]


@pytest.mark.parametrize(
    "act", [_regroup, _correct_clock, _move, _group_again], ids=lambda act: act.__name__
)
def test_the_record_of_an_act_on_a_marked_medium_carries_the_state_before_the_mark(
    scene: StoreScene, act: Callable[[StoreScene], None]
) -> None:
    medium, reason, since = _mark_the_plain_photo(scene)
    scene.world.shell.later()
    made = len(scene.world.outbox.appended)

    act(scene)

    written = _records_of(scene, made, medium)
    assert written, "the act must write the marked medium again"
    for record in written:
        assert record.body["file_state"] == FileState.AVAILABLE.value
        assert record.body["file_state_reason"] == reason
        assert record.body["file_state_since"] == since


@pytest.mark.parametrize(
    "act", [_regroup, _correct_clock, _move, _group_again], ids=lambda act: act.__name__
)
def test_the_mark_stays_after_an_act_and_lifts_at_the_next_run_that_finds_the_file(
    scene: StoreScene, act: Callable[[StoreScene], None]
) -> None:
    medium, _, _ = _mark_the_plain_photo(scene)
    scene.world.shell.later()

    act(scene)

    assert scene.state(PLAIN) is FileState.UNVERIFIED
    assert scene.reason(PLAIN) == "Altered"
    assert scene.findings() == [("Altered", str(medium))]
    scene.world.cloud.restored[medium, SHARED] = scene.files[PLAIN]
    scene.run()
    assert scene.state(PLAIN) is FileState.AVAILABLE
    assert scene.reason(PLAIN) is None
    assert scene.findings() == []
