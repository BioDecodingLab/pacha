"""Integration tests of the later-change queries against Media's real SQLite file (UC-14)."""

import dataclasses
import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.media.adapters import ADAPTERS
from pacha.media.card_files import CameraTags
from pacha.media.domain import Card
from pacha.media.service import MediaService
from pacha.media.tables import CardMediumRow, MediaRow
from pacha.shared_kernel.dtos import ControlPhotoTime, TimeCorrectionResult
from pacha.shared_kernel.enumerations import (
    CopyProblem,
    TaskState,
    VisitAction,
    WaitingReason,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import DeploymentId, MediaId, StationId, VisitId
from pacha.shared_kernel.views import Visit
from tests.contract_bindings.media.correct_clock import CONTROL, retrieval
from tests.support.media_archive import (
    FOLDERS,
    PATTERNED,
    REVISED_AT,
    REVISION,
    SOURCE,
    arrange_archive,
    confirmation,
    patterned_card,
    revision_visit,
)
from tests.support.media_exchange import TwoComputers
from tests.support.media_samples import MAKE, MODEL, SERIAL_NUMBER
from tests.support.media_world import (
    DEPLOYMENT,
    FIRST_PHOTO,
    PERIOD,
    RETRIEVAL,
    UTC_MINUS_5,
    MediaWorld,
    burst,
    deployment_view,
    jpeg,
    local,
)
from tests.support.module_files import ModuleFiles

CARD = "/cards/CAM03_R4"
TARGET = DeploymentId(uuid.UUID(int=32))
_HOUR = dt.timedelta(hours=1)


def test_a_moved_medium_keeps_the_deployment_it_left_through_a_regrouping(tmp_path: Path) -> None:
    """The row of a moved medium keeps its source, and a later regrouping carries it (MQ8)."""
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 50, 10]))
        world.import_card(CARD)
        world.shell.later()
        world.reads.deployments[TARGET] = deployment_view()
        world.reads.taking[TARGET, Card.id_of("CAM03_R4")] = VisitId(uuid.UUID(int=52))
        media = {MediaId(uuid.UUID(row.id)) for row in world.card_media()}

        world.service.move_media(world.coordinator, media, TARGET)
        world.shell.later()
        world.service.regroup_sequences(
            world.coordinator, Card.id_of("CAM03_R4"), dt.timedelta(seconds=60)
        )
        result = world.service.get_media_move_result(world.coordinator, media, TARGET)

        with world.own.bound():
            sources = {row.moved_from for row in CardMediumRow.select()}
        assert sources == {str(DEPLOYMENT)}
        assert (result.source.deployment, result.source.media_count) == (DEPLOYMENT, 0)
        assert (result.target.media_count, result.target.sequence_count) == (4, 1)


def test_rows_that_the_test_marks_unverified_show_as_failed_checks(tmp_path: Path) -> None:
    """A medium row left unverified asks for its file again, and the others do not (V1.1)."""
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 10]))
        world.import_card(CARD)
        with world.own.bound():
            first = MediaRow.select().order_by(MediaRow.id).first()
            MediaRow.update(file_state="unverified").where(MediaRow.id == first.id).execute()

        found = world.service.list_files_to_copy_again(world.coordinator, CARD)
        count = world.service.count_files_already_imported(world.coordinator, CARD)

        assert [item.problem for item in found] == [CopyProblem.FAILED_CHECK]
        assert count == 3


def _cancel_at(world: MediaWorld, copied: int, *, sending: bool) -> None:
    """Cancel the archive's task once the store copied a number of files.

    The archive's second card is ODD_7 of two photos. When ``sending`` holds, a synchronise sends
    every waiting record first, so the records of its card and its first photo leave this
    computer. The cancel then names them in a discarded card and takes the rest back from the
    outbox (UC-14 V10).
    """

    def cancel(count: int) -> None:
        if count != copied:
            return
        if sending:
            world.outbox.send(len(world.outbox.waiting.made))
        (task,) = [t for t in world.tasks() if t.state is TaskState.RUNNING]
        world.shell.service.cancel_task(world.coordinator, task.task)

    world.store.after_copy = cancel


@pytest.mark.parametrize("sending", [True, False], ids=["after a send", "before any send"])
def test_a_cancelled_archive_names_its_discarded_card_and_the_files_it_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, sending: bool
) -> None:
    """The cancel removes both copies of ODD_7, and the result counts both, sent or not (MQ12)."""
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        _cancel_at(world, len(patterned_card()) + 2, sending=sending)
        removed: list[MediaId] = []
        remove = world.store.remove_file

        def spy(medium: MediaId) -> None:
            removed.append(medium)
            remove(medium)

        monkeypatch.setattr(world.store, "remove_file", spy)
        world.service.import_archive(world.coordinator, confirmation())
        discarded = [r for r in world.outbox.waiting.made if r.type == "DiscardedCard"]

        result = world.service.get_archive_import_result(world.coordinator, SOURCE)

        assert len(discarded) == int(sending)
        assert [card.card for card in result.imported_cards] == [Card.id_of("CAM03_R4")]
        assert len(removed) == 2
        assert (result.discarded_card, result.removed_files) == ("ODD_7", 2)
        assert {str(card.label) for card in world.cards()} == {"CAM03_R4"}


def test_a_card_that_a_later_import_made_again_is_no_longer_discarded(tmp_path: Path) -> None:
    """Importing the archive again after the cancel makes ODD_7, so nothing shows discarded.

    The second import skips CAM03_R4, which the cancelled import finished, and the result still
    shows that card, under the cancelled import's task (UC-14 V10.2; MQ20).
    """
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        _cancel_at(world, len(patterned_card()) + 2, sending=False)
        world.service.import_archive(world.coordinator, confirmation())
        world.store.after_copy = None
        world.shell.later()
        world.service.import_archive(world.coordinator, confirmation())

        result = world.service.get_archive_import_result(world.coordinator, SOURCE)

        cancelled, finished = sorted(world.tasks(), key=lambda task: task.started_at)
        assert {(c.card, c.import_task) for c in result.imported_cards} == {
            (Card.id_of("CAM03_R4"), cancelled.task),
            (Card.id_of("ODD_7"), finished.task),
        }
        assert (result.discarded_card, result.removed_files) == (None, 0)
        assert {str(card.label) for card in world.cards()} == {"CAM03_R4", "ODD_7"}


def test_an_archive_s_result_shows_the_card_that_this_computer_imported_alone_before(
    tmp_path: Path,
) -> None:
    """The archive skips CAM03_R4, imported alone a minute before, and its result still shows it.

    The photos of both cards carry another camera's serial, so each card waits in «Tarjetas por
    resolver» until the coordinator resolves it, whichever import made it (UC-14 V9.4; MQ20).
    """
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world)
        world.reads.cameras[DEPLOYMENT] = CameraTags(serial_number="SN0007")
        world.import_card(PATTERNED, visit=REVISION)
        world.shell.later()
        world.service.import_archive(world.coordinator, confirmation())

        result = world.service.get_archive_import_result(world.coordinator, SOURCE)

        alone, archive = sorted(world.tasks(), key=lambda task: task.started_at)
        assert {(c.card, c.import_task) for c in result.imported_cards} == {
            (Card.id_of("CAM03_R4"), alone.task),
            (Card.id_of("ODD_7"), archive.task),
        }
        assert {card.card_label for card in result.waiting_cards} == {"CAM03_R4", "ODD_7"}
        assert result.task == archive.task


def test_an_archive_s_result_leaves_out_the_card_that_another_computer_imported(
    tmp_path: Path,
) -> None:
    """The office imported CAM03_R4 alone, so the laptop's archive imports and shows ODD_7 only.

    The laptop reads its import tasks through the real views of its shell's file. The photos of
    both cards carry another camera's serial, so CAM03_R4 waits for an answer too, and it stays
    out of both lists (UC-14 V9.2, V9.4; MQ20).
    """
    with TwoComputers.open(tmp_path) as computers:
        office, laptop = computers.office, computers.laptop
        cards = arrange_archive(laptop)
        arrange_archive(office, add_cards=False)
        office.source.add_card(PATTERNED, cards[PATTERNED])
        office.import_card(PATTERNED, visit=REVISION)
        computers.synchronise(office)
        laptop.reads.cameras[DEPLOYMENT] = CameraTags(serial_number="SN0007")
        shell = laptop.folder / "shell"
        # The file of Models and datasets sits beside the shell's file and holds no run.
        ModuleFiles(shell).create(Module.MODELS)
        ports = dataclasses.replace(
            laptop.ports, changes=ADAPTERS.changes(shell), card_work=ADAPTERS.card_work(shell)
        )
        service = MediaService(laptop.own, ports)
        service.import_archive(laptop.coordinator, confirmation())

        result = service.get_archive_import_result(laptop.coordinator, SOURCE)

        [archive] = laptop.tasks()
        assert {str(card.label) for card in laptop.cards()} == {"CAM03_R4", "ODD_7"}
        assert [(c.card, c.import_task) for c in result.imported_cards] == [
            (Card.id_of("ODD_7"), archive.task)
        ]
        assert [card.card_label for card in result.waiting_cards] == ["ODD_7"]
        assert (result.task, result.discarded_card) == (archive.task, None)


def _waiting_card(world: MediaWorld, reason: WaitingReason) -> dict[str, bytes]:
    """Arrange what makes the archive's card CAM03_R5 wait with a reason, and give its photos."""
    if reason is WaitingReason.OTHER_CAMERA_FILES:
        # The photos carry the invented camera's serial, and the record names another one.
        world.reads.cameras[DEPLOYMENT] = CameraTags(serial_number="SN0007")
    if reason is WaitingReason.FILES_OUTSIDE_PERIOD:
        # The deployment ends 15 seconds after the first photo, so the third lies after it.
        end = FIRST_PHOTO.replace(tzinfo=dt.timezone(UTC_MINUS_5)) + dt.timedelta(seconds=15)
        world.reads.deployment = deployment_view(dataclasses.replace(PERIOD, end=end))
    if reason is not WaitingReason.CLOCK_FAILED:
        return burst(FIRST_PHOTO, [10, 10])
    # UC-14 E4 in small: the revision's answer says the clock was wrong, so no later time is
    # confirmed, and two photos of 1 January 2019 sit between two runs of November.
    world.reads.visits = {REVISION: _wrong_clock()}
    stopped = local(2019, 1, 1)
    return {
        "DCIM/100MEDIA/IMG_0001.JPG": jpeg(FIRST_PHOTO),
        "DCIM/100MEDIA/IMG_0002.JPG": jpeg(stopped),
        "DCIM/100MEDIA/IMG_0003.JPG": jpeg(stopped),
        "DCIM/100MEDIA/IMG_0004.JPG": jpeg(FIRST_PHOTO + dt.timedelta(minutes=5)),
    }


def _wrong_clock() -> Visit:
    """Make the revision's answer that the camera's clock was found wrong (D-1036)."""
    found = {"clock_disagrees": True, "clock_offset_on_arrival": None}
    return retrieval(_HOUR).model_copy(
        update={"moment": REVISED_AT, "action": VisitAction.REVISION, **found}
    )


@pytest.mark.parametrize("reason", list(WaitingReason), ids=str)
def test_an_archive_card_waits_with_the_reason_that_its_media_give(
    tmp_path: Path, reason: WaitingReason
) -> None:
    """Each reason of MQ11 shows in the archive's result, with the card's label (UC-14 V9.4)."""
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world, add_cards=False)
        world.source.add_card(f"{FOLDERS}/CAM03_R5", _waiting_card(world, reason))
        world.service.import_archive(world.coordinator, confirmation())

        result = world.service.get_archive_import_result(world.coordinator, SOURCE)

        assert [card.card for card in result.imported_cards] == [Card.id_of("CAM03_R5")]
        assert [(c.card_label, c.reason) for c in result.waiting_cards] == [("CAM03_R5", reason)]


def _partly_waiting(world: MediaWorld, reason: WaitingReason) -> tuple[dict[str, bytes], str]:
    """Arrange CAM03_R5, two of whose photos make it wait, and name the first of those two.

    The two photos carry the second camera's serial (E7), or fall after the period's end (E2).
    """
    if reason is WaitingReason.OTHER_CAMERA_FILES:
        world.reads.cameras[DEPLOYMENT] = CameraTags(MAKE, MODEL, SERIAL_NUMBER)
        later = FIRST_PHOTO + dt.timedelta(minutes=5)
        files = burst(FIRST_PHOTO, [10])
        files["DCIM/100MEDIA/IMG_0003.JPG"] = jpeg(later, serial="SN0007")
        files["DCIM/100MEDIA/IMG_0004.JPG"] = jpeg(
            later + dt.timedelta(seconds=10), serial="SN0007"
        )
        return files, "IMG_0003.JPG"
    # The deployment ends 15 seconds after the first photo, so the third and fourth lie after it.
    end = FIRST_PHOTO.replace(tzinfo=dt.timezone(UTC_MINUS_5)) + dt.timedelta(seconds=15)
    world.reads.deployment = deployment_view(dataclasses.replace(PERIOD, end=end))
    return burst(FIRST_PHOTO, [10, 10, 10]), "IMG_0003.JPG"


@pytest.mark.parametrize(
    "reason", [WaitingReason.OTHER_CAMERA_FILES, WaitingReason.FILES_OUTSIDE_PERIOD], ids=str
)
def test_a_card_leaves_the_waiting_list_once_she_moves_the_files_that_held_it(
    tmp_path: Path, reason: WaitingReason
) -> None:
    """She moves the two photos to the deployment they belong to, and the card waits no more.

    The card's deployment then holds no photo that makes it wait, so the card leaves the list as
    a single card would (UC-14 V9.4, E7.2, E2.2).
    """
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world, add_cards=False)
        files, first_held = _partly_waiting(world, reason)
        world.source.add_card(f"{FOLDERS}/CAM03_R5", files)
        world.service.import_archive(world.coordinator, confirmation())
        world.shell.later()
        before = world.service.get_archive_import_result(world.coordinator, SOURCE)
        world.reads.deployments[TARGET] = deployment_view()
        held = {
            MediaId(uuid.UUID(row.id)) for row in world.card_media() if row.file_name >= first_held
        }

        world.service.move_media(world.coordinator, held, TARGET)
        world.shell.later()

        after = world.service.get_archive_import_result(world.coordinator, SOURCE)
        assert len(held) == 2
        assert [(c.card_label, c.reason) for c in before.waiting_cards] == [("CAM03_R5", reason)]
        assert after.waiting_cards == ()


def _import_and_correct_an_hour_fast(world: MediaWorld) -> TimeCorrectionResult:
    """Import four photos of 2 November at 15:00 UTC, then correct a clock an hour fast.

    Returns:
        The result of the correction before it, which serves as the baseline.
    """
    world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 50, 10]))
    world.import_card(CARD)
    world.shell.later()
    before = world.service.get_time_correction_result(world.coordinator, Card.id_of("CAM03_R4"))
    world.reads.visits = {RETRIEVAL: retrieval(_HOUR)}
    control = ControlPhotoTime(control_photo=CONTROL, real_time=FIRST_PHOTO - _HOUR)
    world.service.correct_clock(world.coordinator, Card.id_of("CAM03_R4"), [control])
    return before


def test_a_correction_that_moves_the_first_photo_before_a_revision_points_to_it(
    tmp_path: Path,
) -> None:
    """The corrected first photo falls before a revision at 14:30 UTC, so the visit changes.

    Each of the four photos moves back an hour, so each differs from its camera time (UC-14
    V14.3; D-683).
    """
    with MediaWorld.open(tmp_path) as world:
        world.reads.moments[REVISION] = revision_visit().model_copy(
            update={"moment": dt.datetime(2025, 11, 2, 14, 30, tzinfo=dt.UTC)}
        )
        before = _import_and_correct_an_hour_fast(world)

        after = world.service.get_time_correction_result(world.coordinator, Card.id_of("CAM03_R4"))

        assert (before.media_redated, before.visit_changed) == (0, False)
        assert (after.media_redated, after.visit_changed) == (4, True)
        assert after.card_visit.visit == RETRIEVAL


def test_a_corrected_confirmed_time_before_the_start_counts_outside_the_period(
    tmp_path: Path,
) -> None:
    """The deployment starts at 14:30 UTC, so the four photos moved to 14:00 fall before it."""
    with MediaWorld.open(tmp_path) as world:
        start = dt.datetime(2025, 11, 2, 14, 30, tzinfo=dt.UTC)
        world.reads.deployment = deployment_view(dataclasses.replace(PERIOD, start=start))
        before = _import_and_correct_an_hour_fast(world)

        after = world.service.get_time_correction_result(world.coordinator, Card.id_of("CAM03_R4"))

        assert (before.files_outside_period, after.files_outside_period) == (0, 4)


def test_the_proposal_builds_a_new_deployment_and_leaves_a_late_card_without_a_visit(
    tmp_path: Path,
) -> None:
    """A station without visits gets a deployment; a card after every visit gets none (MQ10).

    The estimate counts the whole tree, the card imported before included (UC-14 V9.4).
    """
    new_station = StationId(uuid.UUID(int=22))
    with MediaWorld.open(tmp_path) as world:
        arrange_archive(world, add_cards=False)
        world.reads.stations["CAM08"] = new_station
        world.reads.station_visits[new_station] = []
        world.source.add_card(f"{FOLDERS}/CAM03_R4", burst(FIRST_PHOTO, [10]))
        world.import_card(f"{FOLDERS}/CAM03_R4")
        world.source.add_card(f"{FOLDERS}/CAM08_R1", burst(FIRST_PHOTO, [10]))
        world.source.add_card(f"{FOLDERS}/CAM03_R9", burst(local(2025, 11, 5, 9, 0), [10]))
        sizes = sum(f.size_bytes for f in world.source.read_tree(SOURCE).folders)

        proposal = world.service.get_archive_proposal(world.coordinator, SOURCE)

        [new] = proposal.new_deployments
        assert (new.deployment, new.station, new.survey_name) == (None, new_station, "Survey 2025")
        assert [card.card_label for card in new.cards] == ["CAM08_R1"]
        assert [card.card_label for card in proposal.cards_without_visit] == ["CAM03_R9"]
        assert (proposal.registered_deployments, proposal.unmatched_folders) == ((), ())
        assert proposal.estimate.total_size == sizes


def test_a_repeated_import_copies_the_unverified_file_again_and_adds_the_missing_one(
    tmp_path: Path,
) -> None:
    """The second import copies two files, replaces one and adds one, and duplicates nothing.

    The first photo's copy failed its check, and the fourth was not on the card yet. The fourth
    joins the second sequence, and both sequences changed (UC-14 V1.2 to V1.4; MQ9).
    """
    files = burst(FIRST_PHOTO, [10, 50, 10])
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(CARD, {path: files[path] for path in sorted(files)[:3]})
        world.store.spoiled.add("DCIM/100MEDIA/IMG_0001.JPG")
        world.import_card(CARD)
        world.shell.later()
        world.store.spoiled.clear()
        world.source.add_card(CARD, files)
        listed = world.service.list_files_to_copy_again(world.coordinator, CARD)
        copied = world.store.copied

        world.import_card(CARD)

        result = world.service.get_card_import_result(world.coordinator, CARD, RETRIEVAL)
        changed = world.service.list_changed_sequences(world.coordinator, CARD, RETRIEVAL)
        assert [item.problem for item in listed] == [
            CopyProblem.FAILED_CHECK,
            CopyProblem.NEVER_COPIED,
        ]
        assert world.store.copied - copied == len(listed)
        assert (result.replaced_files, result.added_files) == (1, 1)
        assert {row.file_state for row in world.media()} == {"available"}
        assert (len(world.card_media()), len(world.sequences())) == (4, 2)
        assert [item.is_new for item in changed] == [False, False]
