"""Tests of the clips of a run: their results, and the stride of their sheets (UC-33)."""

import datetime as dt
import json
import uuid
from collections.abc import Sequence
from pathlib import Path

from pacha.models.run_bodies import InferenceRunBody, ProposalBody
from pacha.models.worker_messages import Detected, DetectedBox, Ended, JobOutcome, JobSheet
from pacha.shared_kernel.dtos import Box
from pacha.shared_kernel.identifiers import MediaId
from tests.support.classification import ImportedCard, card_records
from tests.support.inference import current_detector, interrupt, only_run, request_over
from tests.support.models import PRACTITIONER, ModelsWorld
from tests.support.run_line import cut_and_open, end, start_runs

_BOX = DetectedBox(
    box=Box(bbox_x=0.1, bbox_y=0.2, bbox_width=0.3, bbox_height=0.4), category=0, score=0.9
)


def _import_photos_and_a_clip(world: ModelsWorld) -> ImportedCard:
    """Import a card with two photos in one sequence and one clip in another."""
    imported = card_records(world, [2, 0])
    _, clip_sequence = imported.sequences
    clip = MediaId(uuid.uuid4())
    path = f"{imported.card}/IMG_9999.AVI"
    (world.store / path).write_bytes(b"invented clip")
    imported.media[clip_sequence].append(clip)
    imported.records.append(
        world.record(
            "CardMedium",
            {
                "id": str(clip),
                "card": str(imported.card),
                "sequence": str(clip_sequence),
                "store_path": path,
                "file_name": "IMG_9999.AVI",
                "fingerprint": str(clip).replace("-", "") * 2,
            },
        )
    )
    world.outbox.append(*imported.records)
    world.scopes.cards[imported.card] = tuple(imported.sequences)
    return imported


def _finished_over(world: ModelsWorld, sheet: JobSheet, media: Sequence[Path]) -> None:
    """Let the worker give a box on each medium, one of a clip's read frame on the clip."""
    in_clip = _BOX.model_copy(update={"instant": dt.timedelta(seconds=1)})
    for medium in media:
        box = in_clip if medium.suffix == ".AVI" else _BOX
        world.runs.receive(Detected(subject=sheet.subject, medium=medium, boxes=(box,)))
    world.runs.deliver()


def _bodies_of(world: ModelsWorld, record_type: str) -> list[str]:
    return [
        json.dumps(record.body)
        for record in world.outbox.waiting.made
        if record.type == record_type
    ]


def test_a_run_cut_after_a_clip_reads_it_no_further_and_proposes_nothing_from_it(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        current_detector(world)
        imported = _import_photos_and_a_clip(world)
        world.service.start_inference_run(PRACTITIONER, request_over(imported))
        (first,) = world.worker.submitted
        clips = [medium for medium in first.media_paths if medium.suffix == ".AVI"]
        _finished_over(world, first, clips)
        run = only_run(world)
        interrupt(world, run)
        world.restart()

        world.service.retry_inference_run(PRACTITIONER, run)
        resumed = world.worker.submitted[-1]
        _finished_over(world, resumed, resumed.media_paths)
        world.runs.receive(Ended(subject=resumed.subject, outcome=JobOutcome.FINISHED))
        world.runs.deliver()

        photos, _ = imported.sequences
        assert [medium.suffix for medium in resumed.media_paths] == [".JPG", ".JPG"]
        assert {
            box.medium
            for body in _bodies_of(world, "Proposal")
            for box in ProposalBody.model_validate_json(body).boxes
        } == set(imported.media[photos])
        ended = InferenceRunBody.model_validate_json(_bodies_of(world, "InferenceRun")[-1])
        assert ended.media_not_read == 0
        assert set(ended.covered_sequences) == set(imported.sequences)


def test_a_run_that_waited_reads_its_clips_at_the_stride_that_holds_when_it_starts(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.stride.frames = 15
        start_runs(world, [1], [1])
        world.stride.frames = 7

        end(world, world.worker.submitted[0])

        assert [sheet.settings.frame_stride for sheet in world.worker.submitted] == [15, 7]


def test_a_retried_run_reads_its_clips_at_the_stride_that_holds_at_the_retry(
    tmp_path: Path,
) -> None:
    with ModelsWorld.open(tmp_path) as world:
        (run,) = start_runs(world, [1])
        cut_and_open(world)
        world.stride.frames = 7

        world.service.retry_inference_run(PRACTITIONER, run)

        assert world.worker.submitted[-1].settings.frame_stride == 7
