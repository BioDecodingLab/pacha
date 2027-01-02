"""Unit tests of the run after a card's import, with records that each test arranges (D-833).

Each test arranges a current detector and the records of a card in its own folder, acts through
the subscriber's bus and ``CardClassifications``, and asserts on the records, the job sheets and
the list of background work. The worker is a fake, so no model runs.
"""

import json
import logging
import uuid
from pathlib import Path
from typing import Final

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.field_register import reactions
from pacha.models.run_bodies import InferenceRunBody, ProposalBody
from pacha.models.worker_messages import (
    Detected,
    DetectedBox,
    Ended,
    JobKind,
    JobOutcome,
    MediumUnread,
    Timed,
)
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.enumerations import (
    InferenceRunState,
    ModelUseRole,
    StopReason,
    TaskKind,
    TaskState,
    TrackKind,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    CardId,
    FieldValueId,
    InferenceRunId,
    MediaId,
    PersonId,
    RecordId,
    SequenceId,
    TaskId,
)
from pacha.shared_kernel.records import Verdict, sequence_opened_by
from pacha.shared_kernel.values import Fingerprint
from tests.support.bus import arrival
from tests.support.classification import (
    ANIMAL,
    DETECTOR,
    KEY,
    OBSERVATION_TYPE,
    OTHER_KEY,
    ImportedCard,
    ModelsWorld,
    add_current_detector,
    card_records,
)

_BOX = Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4)


def _path(
    world: ModelsWorld, imported: ImportedCard, sequence: int, medium: int, sheet_at: int = 0
) -> Path:
    sheet = world.fake_worker.submitted[sheet_at]
    media = imported.media[imported.sequences[sequence]]
    found = [path for path in sheet.media_paths if str(media[medium]) in _medium_of(world, path)]
    return found[0]


def _medium_of(world: ModelsWorld, path: Path) -> str:
    row = world.own.connection.execute(
        "SELECT id FROM imported_medium WHERE store_path = ?",
        (path.relative_to(world.store).as_posix(),),
    ).fetchone()
    return str(row[0])


def _detect(world: ModelsWorld, path: Path, *boxes: tuple[int, float], sheet_at: int = 0) -> None:
    subject = world.fake_worker.submitted[sheet_at].subject
    found = tuple(
        DetectedBox(box=_BOX, category=category, score=score) for category, score in boxes
    )
    world.classifications.receive(Detected(subject=subject, medium=path, boxes=found))


def _end(
    world: ModelsWorld, outcome: JobOutcome, reason: str | None = None, sheet_at: int = 0
) -> None:
    subject = world.fake_worker.submitted[sheet_at].subject
    world.classifications.receive(Ended(subject=subject, outcome=outcome, reason=reason))
    world.classifications.deliver()


def _runs(world: ModelsWorld) -> list[InferenceRunBody]:
    return [
        InferenceRunBody.model_validate_json(json.dumps(record.body))
        for record in world.made("InferenceRun")
    ]


def _proposals(world: ModelsWorld) -> list[ProposalBody]:
    return [
        ProposalBody.model_validate_json(json.dumps(record.body))
        for record in world.made("Proposal")
    ]


def test_import_on_this_computer_starts_one_run_over_the_cards_media(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own, threshold=0.2, untested=True)
        imported = world.import_here([2, 1])

        started = world.classifications.start_owed()

        sheets = world.fake_worker.submitted
        assert len(started) == 1
        assert len(sheets) == 1
        assert sheets[0].kind is JobKind.INFERENCE
        assert sheets[0].subject == str(started[0])
        assert sheets[0].weights == (world.files.weights[DETECTOR],)
        assert len(sheets[0].media_paths) == 3
        assert all(path.is_file() for path in sheets[0].media_paths)
        (run,) = _runs(world)
        assert run.state is InferenceRunState.RUNNING
        assert run.cards == (imported.card,)
        assert set(run.sent_sequences) == set(imported.sequences)
        assert run.started_by is None
        (use,) = run.model_uses
        assert (use.model, use.role, use.untested_when_run, use.detection_threshold) == (
            DETECTOR,
            ModelUseRole.CURRENT,
            True,
            0.2,
        )
        (task,) = world.tasks()
        assert (task.kind, task.state, task.person) == (
            TaskKind.INFERENCE,
            TaskState.RUNNING,
            world.author,
        )
        assert task.progress.units_total == 3


def test_a_second_start_starts_no_second_run(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        world.import_here([1])
        world.classifications.start_owed()

        again = world.classifications.start_owed()

        assert not again
        assert len(world.fake_worker.submitted) == 1


def test_sequences_grouped_on_another_computer_start_no_run_here(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = card_records(world, [2], key=OTHER_KEY)
        world.land(imported.records, minute=5)

        started = world.classifications.start_owed()

        assert not started
        assert not world.fake_worker.submitted
        assert not world.tasks()


def test_without_a_current_detector_no_run_starts_and_the_import_stays_unrun(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.import_here([1])
        none_started = world.classifications.start_owed()
        add_current_detector(world.own)

        later = world.classifications.start_owed()

        assert not none_started
        assert not later
        assert not world.fake_worker.submitted
        assert not world.made("InferenceRun")


def test_media_without_a_copy_are_left_out_and_a_card_without_copies_gets_no_run(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = card_records(world, [1])
        for path in world.store.rglob("*.JPG"):
            path.unlink()
        world.outbox.append(*imported.records)

        started = world.classifications.start_owed()

        assert not started
        assert not world.fake_worker.submitted
        # The sequence owes no run, so no later look asks the disk for its files again (QA-6).
        taken = world.own.connection.execute("SELECT taken FROM classification_owed").fetchall()
        assert [tuple(row) for row in taken] == [(1,)]


def test_a_finished_run_writes_one_detection_for_each_track(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = world.import_here([2, 1])
        world.classifications.start_owed()
        first, second, third = (_path(world, imported, s, m) for s, m in ((0, 0), (0, 1), (1, 0)))
        _detect(world, first, (0, 0.42), (1, 0.07))
        _detect(world, second, (0, 0.91))
        _detect(world, third)
        world.classifications.deliver()

        _end(world, JobOutcome.FINISHED)

        proposals = _proposals(world)
        by_category = {(p.sequence, p.model_category): p for p in proposals}
        assert set(by_category) == {
            (imported.sequences[0], "animal"),
            (imported.sequences[0], "person"),
        }
        animal = by_category[imported.sequences[0], "animal"]
        assert animal.classification_probability == pytest.approx(0.91)
        assert [box.score for box in animal.boxes] == [0.91, 0.42]
        assert (animal.value, animal.field, animal.proposed_by) == (
            ANIMAL,
            OBSERVATION_TYPE,
            DETECTOR,
        )
        assert by_category[imported.sequences[0], "person"].value is None
        assert not any(p.names_sensitive_species for p in proposals)
        start, end = world.made("InferenceRun")
        closing = _runs(world)[1]
        assert end.superseded_record == start.identifier
        assert closing.state is InferenceRunState.FINISHED
        assert set(closing.covered_sequences) == set(imported.sequences)
        assert closing.ended_at is not None
        (task,) = world.tasks()
        assert (task.state, task.progress.units_done) == (TaskState.FINISHED, 3)
        assert world.runs()[0][1] == InferenceRunState.FINISHED.value


def test_a_card_imported_before_the_detectors_files_arrive_gets_its_run_afterwards(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # The cloud store may bring the weights after the card, first missing and then half-written.
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        weights = world.files.weights.pop(DETECTOR)
        world.import_here([1])

        with caplog.at_level(logging.INFO, logger="pacha.models.classification"):
            waiting = [world.classifications.start_owed()]
            world.files.weights[DETECTOR] = weights
            world.files.damaged.add(DETECTOR)
            waiting.append(world.classifications.start_owed())
        assert waiting == [[], []]
        assert not world.tasks()
        # A look follows every call of the window, so the log hears of the wait once (QA-5).
        assert len(caplog.records) == 1

        world.files.damaged.clear()
        (run,) = world.classifications.start_owed()
        assert [sheet.subject for sheet in world.fake_worker.submitted] == [str(run)]

        # A later loss of the files is a new wait, so the log hears of it too.
        del world.files.weights[DETECTOR]
        world.import_here([1])
        with caplog.at_level(logging.INFO, logger="pacha.models.classification"):
            world.classifications.start_owed()
        assert len(caplog.records) == 2


def test_each_card_that_waited_gets_a_run_signed_by_the_person_who_grouped_it(
    tmp_path: Path,
) -> None:
    # The cards of two people may wait for the weights together (IR16).
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        weights = world.files.weights.pop(DETECTOR)
        grouped_by = {}
        for author in (PersonId(uuid.UUID(int=number)) for number in (1, 2)):
            world.author = author
            grouped_by[(world.import_here([1]).card,)] = author
        world.files.weights[DETECTOR] = weights

        world.classifications.start_owed()

        signed_by = {
            run.cards: record.author
            for record, run in zip(world.made("InferenceRun"), _runs(world), strict=True)
        }
        assert signed_by == grouped_by


def test_unread_media_count_and_leave_their_sequence_uncovered(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = world.import_here([1, 1])
        world.classifications.start_owed()
        subject = world.fake_worker.submitted[0].subject
        world.classifications.receive(
            MediumUnread(subject=subject, medium=_path(world, imported, 0, 0), reason="corrupt")
        )
        _detect(world, _path(world, imported, 1, 0), (0, 0.6))

        _end(world, JobOutcome.FINISHED)

        closing = _runs(world)[1]
        assert closing.media_not_read == 1
        assert closing.covered_sequences == (imported.sequences[1],)


def test_a_cancel_stops_the_worker_once_and_writes_no_proposal(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = world.import_here([3])
        (run,) = world.classifications.start_owed()
        (task,) = world.tasks()
        world.shell.service.cancel_task(world.author, task.task)
        _detect(world, _path(world, imported, 0, 0), (0, 0.8))
        _detect(world, _path(world, imported, 0, 1), (0, 0.8))
        world.classifications.deliver()

        _end(world, JobOutcome.STOPPED)

        assert world.fake_worker.stopped == [run]
        assert not world.made("Proposal")
        closing = _runs(world)[1]
        assert (closing.state, closing.stop_reason) == (
            InferenceRunState.FAILED,
            StopReason.CANCELLED,
        )
        assert world.tasks()[0].state is TaskState.CANCELLED


def test_a_worker_that_finishes_after_a_cancel_leaves_the_run_cancelled(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = world.import_here([1])
        world.classifications.start_owed()
        (task,) = world.tasks()
        world.shell.service.cancel_task(world.author, task.task)
        _detect(world, _path(world, imported, 0, 0), (0, 0.8))
        world.classifications.deliver()

        _end(world, JobOutcome.FINISHED)

        assert not world.made("Proposal")
        closing = _runs(world)[1]
        assert (closing.state, closing.stop_reason) == (
            InferenceRunState.FAILED,
            StopReason.CANCELLED,
        )
        assert world.tasks()[0].state is TaskState.CANCELLED


def test_a_failed_job_records_a_stop_reason_and_lists_the_workers_words(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        world.import_here([1])
        world.classifications.start_owed()

        _end(world, JobOutcome.FAILED, "the models worker stopped with exit code 1")

        closing = _runs(world)[1]
        assert (closing.state, closing.stop_reason) == (
            InferenceRunState.FAILED,
            StopReason.CANNOT_CONTINUE,
        )
        assert world.runs()[0][2] == StopReason.CANNOT_CONTINUE.value
        assert not world.made("Proposal")
        (task,) = world.tasks()
        assert (task.state, task.failure) == (
            TaskState.FAILED,
            "the models worker stopped with exit code 1",
        )


def test_results_of_another_subject_change_no_run(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        world.import_here([1])
        world.classifications.start_owed()

        world.classifications.receive(Timed(subject=str(DETECTOR), minutes_per_1000_media=3.0))
        world.classifications.receive(Ended(subject=str(DETECTOR), outcome=JobOutcome.FINISHED))
        world.classifications.deliver()

        assert len(world.made("InferenceRun")) == 1
        assert world.tasks()[0].state is TaskState.RUNNING


def test_each_record_handed_twice_changes_no_row(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        world.import_here([2])
        world.classifications.start_owed()
        before = database_digest(world.own.connection)

        world.outbox.bus.hand_on_waiting(world.outbox.waiting.made)

        assert database_digest(world.own.connection) == before


def test_after_a_restart_the_subscriber_resumes_from_its_checkpoint_and_starts_no_run(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = world.import_here([1])
        world.classifications.start_owed()
        world.land(imported.records, minute=3)
        reads, checkpoint = world.history.reads, _checkpoint(world)
        before = database_digest(world.own.connection)

        world.outbox.bus.catch_up()

        assert _checkpoint(world) == checkpoint
        assert world.history.reads == reads + 1
        assert database_digest(world.own.connection) == before
        assert not world.classifications.start_owed()


def _checkpoint(world: ModelsWorld) -> tuple[object, ...]:
    row: tuple[object, ...] = world.own.connection.execute(
        "SELECT stamp, record, arrived FROM subscriber_checkpoint"
    ).fetchone()
    return row


def test_the_later_record_of_a_run_keeps_its_row_whatever_order_they_arrive_in(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        world.import_here([1])
        world.classifications.start_owed()
        _end(world, JobOutcome.FINISHED)
        start, end = world.made("InferenceRun")
        finished = world.runs()

        world.land([end], minute=2)
        world.land([start], minute=1)

        assert world.runs() == finished
        assert finished[0][1] == InferenceRunState.FINISHED.value


@pytest.mark.parametrize(("score", "marked"), [(0.2, True), (0.19, False)])
def test_a_persons_box_at_the_threshold_keeps_its_photo_from_the_public(
    tmp_path: Path, score: float, *, marked: bool
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        person = FieldValueId(uuid.uuid4())
        add_current_detector(world.own, threshold=0.2, person=person)
        world.run_fields.kinds[person] = TrackKind.PERSON
        imported = world.import_here([2])
        world.classifications.start_owed()
        first, second = (_path(world, imported, 0, medium) for medium in (0, 1))
        _detect(world, first, (0, 0.9))
        # Two people stand on the second photo, which takes one mark all the same.
        _detect(world, second, (1, score), (1, score))

        _end(world, JobOutcome.FINISHED)

        people = [found for found in _proposals(world) if found.model_category == "person"]
        first_person = min(people, key=lambda found: found.track.number)
        marks = world.made("NotPublicMark")
        assert [mark.body["medium"] for mark in marks] == (
            [str(imported.media[imported.sequences[0]][1])] if marked else []
        )
        for mark in marks:
            assert mark.body["set_by"] == str(first_person.id)
            assert mark.body["inference_run"] == str(first_person.inference_run)


def test_a_track_starts_on_the_photo_that_the_camera_took_first(tmp_path: Path) -> None:
    """The file names of a card may run against the camera's clock, as after a reset counter."""
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = world.import_here([2])
        (sequence,) = imported.sequences
        by_path, last = imported.media[sequence]
        world.camera.extend((last, by_path))
        world.classifications.start_owed()
        for medium in (0, 1):
            _detect(world, _path(world, imported, 0, medium), (0, 0.9))

        _end(world, JobOutcome.FINISHED)

        (found,) = _proposals(world)
        # A change of this text would part the answers that people gave from their animals.
        start = f"models: {DETECTOR} found animal, 1 on {last}"
        assert found.track.id == uuid.uuid5(sequence, start)


@settings(max_examples=25, deadline=None)
@given(
    scores=st.lists(st.tuples(st.integers(0, 1), st.floats(0.05, 1.0, allow_nan=False)), max_size=6)
)
def test_each_box_of_a_lone_photo_is_an_animal_of_its_own(
    tmp_path_factory: pytest.TempPathFactory, scores: list[tuple[int, float]]
) -> None:
    with ModelsWorld.open(tmp_path_factory.mktemp("world")) as world:
        add_current_detector(world.own)
        imported = world.import_here([1])
        world.classifications.start_owed()
        _detect(world, _path(world, imported, 0, 0), *scores)

        _end(world, JobOutcome.FINISHED)

        proposals = _proposals(world)
        assert sorted(
            (("animal", "person").index(p.model_category), p.classification_probability)
            for p in proposals
        ) == sorted(scores)


def _of_run(world: ModelsWorld, run: InferenceRunId) -> list[InferenceRunBody]:
    return [body for body in _runs(world) if body.id == run]


def _task_states(world: ModelsWorld) -> list[TaskState]:
    return sorted((task.state for task in world.tasks()), key=str)


def test_a_second_cards_run_waits_queued_until_the_first_run_ends(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        world.import_here([1])
        world.import_here([1])
        first, second = world.classifications.start_owed()
        assert len(world.fake_worker.submitted) == 1
        (waiting,) = _of_run(world, second)
        assert (waiting.state, waiting.started_at) == (InferenceRunState.QUEUED, None)
        period = world.own.connection.execute(
            "SELECT period FROM inference_run WHERE id = ?", (str(second),)
        ).fetchone()
        assert tuple(period) == (None,)
        assert _task_states(world) == sorted([TaskState.QUEUED, TaskState.RUNNING], key=str)

        _end(world, JobOutcome.FINISHED)

        assert [sheet.subject for sheet in world.fake_worker.submitted] == [str(first), str(second)]
        queued, running = _of_run(world, second)
        assert (running.state, queued.state) == (
            InferenceRunState.RUNNING,
            InferenceRunState.QUEUED,
        )
        assert running.started_at is not None
        queued_record, running_record = [
            record for record in world.made("InferenceRun") if record.body["id"] == str(second)
        ]
        assert running_record.superseded_record == queued_record.identifier
        assert _task_states(world) == sorted([TaskState.FINISHED, TaskState.RUNNING], key=str)
        assert {row[0]: row[1] for row in world.runs()}[str(second)] == "Running"

        _end(world, JobOutcome.FINISHED, sheet_at=1)

        # The report of UC-40 gives a run's duration from the start that its end record keeps.
        assert _of_run(world, second)[-1].started_at == running.started_at


def test_a_run_cancelled_while_it_waits_ends_without_reaching_the_worker(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        world.import_here([1])
        world.import_here([1])
        _, second = world.classifications.start_owed()
        (waiting,) = [task for task in world.tasks() if task.state is TaskState.QUEUED]
        world.shell.service.cancel_task(world.author, waiting.task)

        _end(world, JobOutcome.FINISHED)

        assert len(world.fake_worker.submitted) == 1
        assert not world.fake_worker.stopped
        queued, closing = _of_run(world, second)
        assert queued.state is InferenceRunState.QUEUED
        assert (closing.state, closing.stop_reason, closing.started_at) == (
            InferenceRunState.FAILED,
            StopReason.CANCELLED,
            None,
        )
        assert _task_states(world) == sorted([TaskState.CANCELLED, TaskState.FINISHED], key=str)


def _start_one_card_at_a_time(
    world: ModelsWorld, cards: int
) -> list[tuple[InferenceRunId, TaskId]]:
    # The list orders tasks by their start, which the fake clock may give to all of them, so
    # each run's task is the one that its own start adds.
    started: list[tuple[InferenceRunId, TaskId]] = []
    for _ in range(cards):
        listed = {task.task for task in world.tasks()}
        world.import_here([1])
        (run,) = world.classifications.start_owed()
        (task,) = [task.task for task in world.tasks() if task.task not in listed]
        started.append((run, task))
    return started


def _subjects(world: ModelsWorld) -> list[str]:
    return [sheet.subject for sheet in world.fake_worker.submitted]


@pytest.mark.parametrize("in_one_act", [True, False])
def test_waiting_runs_reach_the_worker_one_at_a_time_in_their_order_of_arrival(
    tmp_path: Path, *, in_one_act: bool
) -> None:
    # An archive import brings many cards in one act (UC-14 V10), so three cards give two
    # waiting runs, the fewest that tell the run that waited longest from the newest one.
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        if in_one_act:
            for _ in range(3):
                world.import_here([1])
            first, second, third = world.classifications.start_owed()
        else:
            first, second, third = (run for run, _ in _start_one_card_at_a_time(world, 3))
        assert _subjects(world) == [str(first)]

        _end(world, JobOutcome.FINISHED)

        assert _subjects(world) == [str(first), str(second)]
        assert [body.state for body in _of_run(world, third)] == [InferenceRunState.QUEUED]
        assert {row[0]: row[1] for row in world.runs()}[str(third)] == "Queued"
        assert _task_states(world) == sorted(
            [TaskState.FINISHED, TaskState.QUEUED, TaskState.RUNNING], key=str
        )

        _end(world, JobOutcome.FINISHED, sheet_at=1)

        assert _subjects(world) == [str(first), str(second), str(third)]
        assert [body.state for body in _of_run(world, third)] == [
            InferenceRunState.QUEUED,
            InferenceRunState.RUNNING,
        ]
        assert _task_states(world) == sorted(
            [TaskState.FINISHED, TaskState.FINISHED, TaskState.RUNNING], key=str
        )


def test_a_run_cancelled_while_it_waits_lets_the_run_behind_it_reach_the_worker(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        started = _start_one_card_at_a_time(world, 3)
        first, second, third = (run for run, _ in started)
        world.shell.service.cancel_task(world.author, started[1][1])

        _end(world, JobOutcome.FINISHED)

        assert _subjects(world) == [str(first), str(third)]
        assert [(body.state, body.stop_reason) for body in _of_run(world, second)] == [
            (InferenceRunState.QUEUED, None),
            (InferenceRunState.FAILED, StopReason.CANCELLED),
        ]
        assert [body.state for body in _of_run(world, third)] == [
            InferenceRunState.QUEUED,
            InferenceRunState.RUNNING,
        ]
        assert _task_states(world) == sorted(
            [TaskState.CANCELLED, TaskState.FINISHED, TaskState.RUNNING], key=str
        )


def test_a_replaced_file_starts_no_second_run_over_a_card_already_run(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = world.import_here([2])
        world.classifications.start_owed()
        _end(world, JobOutcome.FINISHED)

        with world.replaced_file() as (own, classifications, worker):
            add_current_detector(own)
            started = classifications.start_owed()
            owed = own.connection.execute(
                "SELECT sequence FROM classification_owed WHERE taken = 0"
            ).fetchall()
            listed = own.connection.execute("SELECT sequence FROM run_sequence").fetchall()

        assert not started
        assert not worker.submitted
        # The replay owed the sequence again, and the first look took it back, or every later look
        # would read it (D-1114).
        assert owed == []
        assert [str(row[0]) for row in listed] == [str(imported.sequences[0])]


def test_the_field_register_reads_each_proposal_that_a_run_writes(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        add_current_detector(world.own)
        imported = world.import_here([1])
        world.classifications.start_owed()
        _detect(world, _path(world, imported, 0, 0), (0, 0.7))

        _end(world, JobOutcome.FINISHED)

        guesses = [
            reactions.ProposalBody.model_validate_json(json.dumps(record.body))
            for record in world.made("Proposal")
        ]
        assert [(each.sequence, each.names_sensitive_species) for each in guesses] == [
            (imported.sequences[0], 0)
        ]


def test_a_mediums_later_record_keeps_its_row_when_an_older_one_comes_after(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        medium, card = MediaId(uuid.uuid4()), CardId(uuid.uuid4())
        before, after = SequenceId(uuid.uuid4()), SequenceId(uuid.uuid4())
        older, newer = (
            world.record(
                "CardMedium",
                {
                    "id": str(medium),
                    "card": str(card),
                    "sequence": str(sequence),
                    "store_path": f"{card}/IMG_{number:04d}.JPG",
                    "fingerprint": "f" * 64,
                },
            )
            for sequence, number in ((before, 1), (after, 2))
        )

        world.outbox.append(newer)
        world.outbox.append(older)

        row = world.own.connection.execute(
            "SELECT sequence, store_path FROM imported_medium WHERE id = ?", (str(medium),)
        ).fetchone()
        assert tuple(row) == (str(after), f"{card}/IMG_0002.JPG")


@pytest.mark.parametrize("grouping_first", [True, False], ids=["grouping first", "late first"])
def test_the_groupings_record_keeps_a_medium_in_its_sequence_after_a_later_first_record(
    tmp_path: Path, *, grouping_first: bool
) -> None:
    # Arrange: the laptop records file m and its grouping places m in the sequence that another
    # medium opened; the office, which has not met those records, records m a second later. Its
    # first record names the sequence that m would open, which no grouping writes (MI19).
    with ModelsWorld.open(tmp_path) as world:
        medium, card, fingerprint = MediaId(uuid.uuid4()), CardId(uuid.uuid4()), "e" * 64
        joined = SequenceId(uuid.uuid4())
        opened = sequence_opened_by(card, Fingerprint(fingerprint))
        grouping, late_first = (
            world.record(
                "CardMedium",
                {
                    "id": str(medium),
                    "card": str(card),
                    "sequence": str(sequence),
                    "store_path": f"{card}/IMG_0002.JPG",
                    "fingerprint": fingerprint,
                },
                key=key,
            )
            for sequence, key in ((joined, KEY), (opened, OTHER_KEY))
        )
        # Act: the two records arrive in either order.
        for minute, record in enumerate(
            (grouping, late_first) if grouping_first else (late_first, grouping), start=3
        ):
            world.land([record], minute)
        # Assert: m stays in the sequence that the grouping gave it, so its run includes it.
        row = world.own.connection.execute(
            "SELECT sequence FROM imported_medium WHERE id = ?", (str(medium),)
        ).fetchone()
        assert tuple(row) == (str(joined),)


def test_a_record_refused_at_arrival_changes_no_row(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        imported = card_records(world, [2], key=OTHER_KEY)

        world.history.land(
            *(arrival(record, 5, Verdict.NOT_COUNTED) for record in imported.records)
        )
        world.outbox.bus.catch_up()

        assert not world.own.connection.execute("SELECT id FROM imported_medium").fetchall()


# The start takes the greater identifier, so only the step of the run's life can rank the end.
_HIGH: Final = RecordId(uuid.UUID("ffffffff-ffff-4fff-bfff-ffffffffffff"))
_LOW: Final = RecordId(uuid.UUID("00000000-0000-4000-8000-000000000000"))


@pytest.mark.parametrize("end_first", [True, False])
def test_a_runs_end_outranks_its_start_in_the_same_millisecond(
    tmp_path: Path, *, end_first: bool
) -> None:
    with ModelsWorld.open(tmp_path / "made") as made:
        add_current_detector(made.own)
        made.import_here([1])
        made.classifications.start_owed()
        _end(made, JobOutcome.FINISHED)
        made_start, made_end = made.made("InferenceRun")
    start = made_start.model_copy(update={"identifier": _HIGH})
    end = made_end.model_copy(update={"identifier": _LOW, "time": start.time})
    with ModelsWorld.open(tmp_path / "here") as world:
        first, second = (end, start) if end_first else (start, end)

        world.land([first], minute=1)
        world.land([second], minute=2)

        assert world.runs()[0][1] == InferenceRunState.FINISHED.value


@pytest.mark.parametrize("greater_first", [True, False])
def test_two_working_states_of_one_millisecond_show_the_one_of_the_greater_identifier(
    tmp_path: Path, *, greater_first: bool
) -> None:
    # Every computer then shows the same state, in whatever order the records arrive (D-1091).
    with ModelsWorld.open(tmp_path / "made") as made:
        add_current_detector(made.own)
        made.import_here([1])
        made.classifications.start_owed()
        (made_start,) = made.made("InferenceRun")
    start = made_start.model_copy(update={"identifier": _HIGH})
    stopped = {**made_start.body, "state": InferenceRunState.INTERRUPTED.value}
    interruption = made_start.model_copy(update={"identifier": _LOW, "body": stopped})
    with ModelsWorld.open(tmp_path / "here") as world:
        first, second = (start, interruption) if greater_first else (interruption, start)

        world.land([first], minute=1)
        world.land([second], minute=2)

        assert world.runs()[0][1] == InferenceRunState.RUNNING.value
