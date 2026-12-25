"""The check of a reference photo for a person: the job it sends and the mark it writes (D-966).

The worker is a fake that keeps each sheet, and the test answers with the boxes that the real
detector would send (C12 of D-1066).
"""

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlcipher3 import dbapi2 as sqlcipher

from pacha.models.ports import ModelFilesPort, RunnableModel
from pacha.models.reference_photos import PhotoPorts, ReferencePhotoChecks
from pacha.models.worker_messages import (
    Detected,
    DetectedBox,
    Ended,
    JobKind,
    JobOutcome,
    JobSheet,
)
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.identifiers import ModelId
from pacha.shared_kernel.records import Record
from tests.support.classification import DETECTOR, FakeModelFiles, add_current_detector
from tests.support.file_lock import locked
from tests.support.following import photo_record
from tests.support.models import KEY, ModelsWorld

_BOX = Box(bbox_x=0.1, bbox_y=0.1, bbox_width=0.5, bbox_height=0.5)
_ANIMAL, _PERSON = 0, 1


@pytest.fixture
def world(tmp_path: Path) -> Iterator[ModelsWorld]:
    with ModelsWorld.open(tmp_path) as opened:
        yield opened


class _ArrivingWeights:
    """Serves the detector's weights only once the cloud store's copy has reached the computer.

    The copy may also be half-written for a while, which its reader refuses (``half_written``).
    """

    def __init__(self) -> None:
        self.arrived = False
        self.half_written = False

    def runnable(self, model: ModelId) -> RunnableModel:
        if self.half_written:
            message = "the detector's description is damaged"
            raise ValueError(message)
        if not self.arrived:
            message = "this computer holds no weights file of the detector"
            raise FileNotFoundError(message)
        return FakeModelFiles(weights={model: Path("detector.onnx")}).runnable(model)


def _checks(world: ModelsWorld, files: ModelFilesPort | None = None) -> ReferencePhotoChecks:
    return ReferencePhotoChecks(
        world.own,
        PhotoPorts(
            outbox=world.outbox,
            clock=world.clock,
            key=lambda: KEY,
            worker=world.worker,
            model_files=files or FakeModelFiles(weights={DETECTOR: Path("detector.onnx")}),
        ),
    )


def _answer(
    checks: ReferencePhotoChecks,
    sheet: JobSheet,
    found: list[tuple[int, float]],
    outcome: JobOutcome = JobOutcome.FINISHED,
) -> None:
    boxes = tuple(DetectedBox(box=_BOX, category=each, score=score) for each, score in found)
    checks.receive(Detected(subject=sheet.subject, medium=sheet.media_paths[0], boxes=boxes))
    reason = None if outcome in {JobOutcome.FINISHED, JobOutcome.STOPPED} else "failed"
    checks.receive(Ended(subject=sheet.subject, outcome=outcome, reason=reason))
    checks.deliver()


def _given(world: ModelsWorld) -> Record:
    add_current_detector(world.own, threshold=0.2)
    photo = photo_record(world, file="/home/expert/left-flank.jpg")
    world.outbox.append(photo)
    return photo


def test_a_photo_that_an_expert_gave_sends_the_detector_one_job_on_her_file(
    world: ModelsWorld,
) -> None:
    photo = _given(world)

    sent = _checks(world).start_owed()

    (sheet,) = world.worker.submitted
    assert sent == 1
    assert sheet.kind is JobKind.CHECK_PHOTO
    assert sheet.media_paths == (Path("/home/expert/left-flank.jpg"),)
    assert sheet.weights == (Path("detector.onnx"),)
    owed = ("SELECT taken FROM photo_owed WHERE record = ?", str(photo.identifier))
    assert world.rows(*owed) == [(0,)]


def test_a_photo_is_taken_once_its_check_finished(world: ModelsWorld) -> None:
    _given(world)
    checks = _checks(world)
    checks.start_owed()

    _answer(checks, world.worker.submitted[0], [(_ANIMAL, 0.9)])

    assert world.rows("SELECT taken FROM photo_owed") == [(1,)]
    assert _checks(world).start_owed() == 0


@pytest.mark.parametrize("ending", [None, JobOutcome.FAILED], ids=["a cut", "a failed job"])
def test_a_photo_whose_check_did_not_finish_is_checked_again_at_the_next_launch(
    world: ModelsWorld, ending: JobOutcome | None
) -> None:
    # The expert hears nothing of a check that was lost, so the photo stays owed (D-965, D-966).
    _given(world)
    checks = _checks(world)
    checks.start_owed()
    if ending is not None:
        _answer(checks, world.worker.submitted[0], [], ending)
    assert checks.start_owed() == 0

    after_the_launch = _checks(world)
    after_the_launch.start_owed()
    before = len(world.outbox.waiting.made)
    _answer(after_the_launch, world.worker.submitted[1], [(_PERSON, 0.9)])

    assert [each.type for each in world.outbox.waiting.made[before:]] == ["NotPublicMark"]


def test_a_photo_whose_mark_is_refused_is_checked_again_at_the_next_look(
    world: ModelsWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _given(world)
    checks = _checks(world)
    checks.start_owed()

    def refuse(*_: Record) -> None:
        message = "database or disk is full"
        raise sqlcipher.OperationalError(message)

    with monkeypatch.context() as disk:
        disk.setattr(world.outbox, "append", refuse)
        with pytest.raises(sqlcipher.OperationalError):
            _answer(checks, world.worker.submitted[0], [(_PERSON, 0.9)])

    assert checks.start_owed() == 1


def _marks(world: ModelsWorld) -> int:
    return sum(record.type == "NotPublicMark" for record in world.outbox.waiting.made)


def test_a_photo_whose_mark_a_subscriber_does_not_take_gets_one_check_and_one_mark(
    world: ModelsWorld, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    # The outbox holds the mark before the bus hands it on. A second mark, signed after a
    # coordinator's lift, would keep the photo out of the packages again (D-966, UC-11 V5).
    _given(world)
    checks = _checks(world)
    checks.start_owed()
    keep = world.outbox.append

    def fail_at_a_subscriber(*records: Record) -> None:
        keep(*records)
        message = "subscribers failed to handle their records"
        raise ExceptionGroup(message, [sqlcipher.OperationalError("the file is locked")])

    monkeypatch.setattr(world.outbox, "append", fail_at_a_subscriber)
    _answer(checks, world.worker.submitted[0], [(_PERSON, 0.9)])

    assert checks.start_owed() == 0
    assert (_marks(world), len(world.worker.submitted)) == (1, 1)
    assert world.rows("SELECT taken FROM photo_owed") == [(1,)]
    assert "did not take the records of a reference photo: OperationalError" in caplog.text


def test_a_photo_that_the_file_refuses_to_take_gets_one_check_and_one_mark(
    world: ModelsWorld,
) -> None:
    _given(world)
    checks = _checks(world)
    checks.start_owed()
    with locked(world.own):
        with pytest.raises(sqlcipher.OperationalError):
            _answer(checks, world.worker.submitted[0], [(_PERSON, 0.9)])
        with pytest.raises(sqlcipher.OperationalError):
            checks.start_owed()

    assert checks.start_owed() == 0
    assert (_marks(world), len(world.worker.submitted)) == (1, 1)
    assert world.rows("SELECT taken FROM photo_owed") == [(1,)]


def test_the_photos_stay_owed_while_the_workers_program_cannot_start(
    world: ModelsWorld, caplog: pytest.LogCaptureFixture
) -> None:
    # A virus scanner may take the program away while PACHA is open (UC-49 main-create.2).
    _given(world)
    world.outbox.append(photo_record(world, file="/home/expert/right-flank.jpg"))
    checks = _checks(world)
    world.worker.refusal = FileNotFoundError()

    assert checks.start_owed() == 0
    assert checks.start_owed() == 0
    assert world.rows("SELECT DISTINCT taken FROM photo_owed") == [(0,)]
    assert len(caplog.records) == 1

    world.worker.refusal = None
    assert checks.start_owed() == 2
    # A later loss of the program is a new wait, so the log hears of it too.
    world.outbox.append(photo_record(world, file="/home/expert/head.jpg"))
    world.worker.refusal = PermissionError()
    assert checks.start_owed() == 0
    assert len(caplog.records) == 2


def test_a_photo_stays_owed_while_the_detectors_weights_have_not_arrived(
    world: ModelsWorld, caplog: pytest.LogCaptureFixture
) -> None:
    """The port names the missing copy a normal case, so the photo waits and is checked later."""
    photo = _given(world)
    files = _ArrivingWeights()
    checks = _checks(world, files)
    owed = ("SELECT taken FROM photo_owed WHERE record = ?", str(photo.identifier))

    with caplog.at_level(logging.INFO, logger="pacha.models.reference_photos"):
        assert checks.start_owed() == 0
        files.half_written = True
        assert checks.start_owed() == 0
        files.half_written = False
    assert world.rows(*owed) == [(0,)]
    assert world.worker.submitted == []
    assert len(caplog.records) == 1

    files.arrived = True
    assert checks.start_owed() == 1


def test_a_second_loss_of_the_weights_is_told_again_once_the_first_ended(
    world: ModelsWorld, caplog: pytest.LogCaptureFixture
) -> None:
    _given(world)
    files = _ArrivingWeights()
    checks = _checks(world, files)

    with caplog.at_level(logging.INFO, logger="pacha.models.reference_photos"):
        checks.start_owed()
        files.arrived = True
        checks.start_owed()
        world.outbox.append(photo_record(world, file="/home/expert/right-flank.jpg"))
        files.arrived = False
        checks.start_owed()

    assert len(caplog.records) == 2


def test_a_missing_program_is_told_after_the_weights_arrived(
    world: ModelsWorld, caplog: pytest.LogCaptureFixture
) -> None:
    _given(world)
    files = _ArrivingWeights()
    checks = _checks(world, files)

    with caplog.at_level(logging.INFO, logger="pacha.models.reference_photos"):
        checks.start_owed()
        files.arrived = True
        world.worker.refusal = FileNotFoundError()
        checks.start_owed()

    assert caplog.messages[1:] == ["The photos wait for the models worker: FileNotFoundError"]


def test_the_job_asks_for_boxes_down_to_the_lower_of_the_threshold_and_the_models_floor(
    world: ModelsWorld,
) -> None:
    _given(world)
    _checks(world).start_owed()

    # The detector's threshold of 0.2 lies above the model's floor of 0.05, which the job keeps.
    assert world.worker.submitted[0].settings.lowest_score == 0.05


def test_a_threshold_below_the_models_floor_lowers_what_the_job_returns(
    world: ModelsWorld,
) -> None:
    add_current_detector(world.own, threshold=0.02)
    world.outbox.append(photo_record(world, file="/home/expert/left-flank.jpg"))
    checks = _checks(world)
    checks.start_owed()
    before = len(world.outbox.waiting.made)

    _answer(checks, world.worker.submitted[0], [(_PERSON, 0.03)])

    assert world.worker.submitted[0].settings.lowest_score == 0.02
    assert [each.type for each in world.outbox.waiting.made[before:]] == ["NotPublicMark"]


def test_a_person_that_scores_exactly_the_threshold_counts(world: ModelsWorld) -> None:
    _given(world)
    checks = _checks(world)
    checks.start_owed()
    before = len(world.outbox.waiting.made)

    _answer(checks, world.worker.submitted[0], [(_PERSON, 0.2)])

    assert [each.type for each in world.outbox.waiting.made[before:]] == ["NotPublicMark"]


def test_a_photo_in_the_workers_hands_sends_no_second_job(world: ModelsWorld) -> None:
    _given(world)
    checks = _checks(world)
    checks.start_owed()

    assert checks.start_owed() == 0


def test_after_a_restart_the_subscriber_resumes_from_its_checkpoint_and_checks_no_photo_twice(
    world: ModelsWorld,
) -> None:
    _given(world)
    checks = _checks(world)
    checks.start_owed()
    world.arrive()
    before = world.snapshot()

    world.outbox.bus.catch_up()

    assert world.snapshot() == before
    assert checks.start_owed() == 0
    assert len(world.worker.submitted) == 1


def test_a_result_of_another_subject_leaves_the_results_behind_it_to_their_own_photo(
    world: ModelsWorld,
) -> None:
    _given(world)
    checks = _checks(world)
    checks.start_owed()
    (sheet,) = world.worker.submitted
    before = len(world.outbox.waiting.made)
    checks.receive(Ended(subject="another", outcome=JobOutcome.FINISHED, reason=None))

    _answer(checks, sheet, [(_PERSON, 0.9)])

    assert [each.type for each in world.outbox.waiting.made[before:]] == ["NotPublicMark"]


def test_a_photo_that_shows_a_person_gets_the_mark_not_public_in_the_experts_name(
    world: ModelsWorld,
) -> None:
    photo = _given(world)
    checks = _checks(world)
    checks.start_owed()
    before = len(world.outbox.waiting.made)

    _answer(checks, world.worker.submitted[0], [(_ANIMAL, 0.9), (_PERSON, 0.4)])

    (mark,) = world.outbox.waiting.made[before:]
    assert mark.type == "NotPublicMark"
    assert mark.author == photo.author
    # No answer set the mark, so its record names none (A61, UC-49 main-create.2).
    assert mark.body == {"medium": photo.body["medium"], "set_by": None}


@pytest.mark.parametrize(
    "found",
    [[(_PERSON, 0.19)], [(_ANIMAL, 0.9)], []],
    ids=["a person below the threshold", "an animal alone", "nothing"],
)
def test_a_photo_without_a_person_gets_no_mark(
    world: ModelsWorld, found: list[tuple[int, float]]
) -> None:
    _given(world)
    checks = _checks(world)
    checks.start_owed()
    before = len(world.outbox.waiting.made)

    _answer(checks, world.worker.submitted[0], found)

    assert world.outbox.waiting.made[before:] == []


@pytest.mark.parametrize("outcome", [JobOutcome.FAILED, JobOutcome.STOPPED])
def test_a_job_that_did_not_finish_leaves_the_photo_unmarked(
    world: ModelsWorld, outcome: JobOutcome
) -> None:
    _given(world)
    checks = _checks(world)
    checks.start_owed()
    before = len(world.outbox.waiting.made)

    _answer(checks, world.worker.submitted[0], [(_PERSON, 0.9)], outcome)

    assert world.outbox.waiting.made[before:] == []


def test_without_a_current_detector_the_photo_is_taken_and_no_job_goes_out(
    world: ModelsWorld,
) -> None:
    world.outbox.append(photo_record(world, file="/home/expert/left-flank.jpg"))
    checks = _checks(world)

    assert checks.start_owed() == 0
    add_current_detector(world.own)
    assert checks.start_owed() == 0
    assert world.worker.submitted == []
