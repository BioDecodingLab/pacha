"""Integration test of an expert's unsaved work on a field in Annotation's real file (UC-16 E3).

The world holds a review batch that an expert took. Its outbox keeps the records that wait in
Synchronisation's real file and writes them into a signed record file, as an exchange does.
"""

import datetime as dt
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Final

import pytest

from pacha.annotation.local_work import LocalWorkTables
from pacha.annotation.service import Annotation
from pacha.annotation.tables import open_own_file
from pacha.shared_kernel.dtos import SequenceUnderReview, UnsavedWork
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from pacha.shared_kernel.record_files import Ed25519Signer
from tests.support.annotation import PartitionWorld
from tests.support.annotation_records import write_and_check
from tests.support.record_check import FileVerdict
from tests.support.records import signer_for_test
from tests.support.review_queries import ReviewQueue

_ONLY_IN_THE_WORK = "a-value-that-only-the-kept-work-holds"
_A_MINUTE: Final = dt.timedelta(minutes=1)


@pytest.fixture(name="signer")
def _signer() -> Ed25519Signer:
    return signer_for_test()


@pytest.fixture(name="queue")
def _queue(tmp_path: Path, signer: Ed25519Signer) -> Iterator[ReviewQueue]:
    with PartitionWorld.open(tmp_path / "world", key=signer.key) as world:
        yield ReviewQueue.take(world, doubts=2)


def _work(queue: ReviewQueue, chosen: str) -> UnsavedWork:
    drawn = queue.scene.drawn()
    return UnsavedWork(tracks=(drawn,), track_answers=(), chosen_value=chosen)


def _chosen(field: FieldOfASequenceId) -> UnsavedWork:
    """Give work that names its field, so a test tells the work on one field from another's."""
    return UnsavedWork(tracks=(), track_answers=(), chosen_value=f"the value of {field}")


def _next_after_a_restart(queue: ReviewQueue) -> SequenceUnderReview | None:
    """Ask for the next field over a new connection, as PACHA's next start does."""
    with open_own_file(queue.world.folder) as own:
        service = queue.world.wired(queue.world.media, LocalWorkTables(own))
        return service.get_next_doubtful_field(queue.scene.expert, None, local_media_only=False)


def _session(queue: ReviewQueue, own: LocalWorkTables) -> Annotation:
    return queue.world.wired(queue.world.media, own)


def test_the_last_work_that_she_kept_comes_back_whole_after_a_restart(queue: ReviewQueue) -> None:
    scene, last = queue.scene, _work(queue, "oncilla")
    with open_own_file(queue.world.folder) as own:
        service = _session(queue, LocalWorkTables(own))
        service.keep_partial_work(scene.expert, scene.field, _work(queue, "tigrillo"))
        service.keep_partial_work(scene.expert, scene.field, last)

    shown = _next_after_a_restart(queue)

    assert shown is not None
    assert (shown.fields[0].field, shown.kept_work, shown.recovered) == (scene.field, last, True)


def test_a_saved_answer_leaves_no_unsaved_work_after_a_restart(queue: ReviewQueue) -> None:
    scene = queue.scene
    with open_own_file(queue.world.folder) as own:
        service = _session(queue, LocalWorkTables(own))
        service.keep_partial_work(scene.expert, scene.field, _work(queue, "oncilla"))
        service.record_answer(scene.expert, scene.field, scene.value_answer())

    with open_own_file(queue.world.folder) as own:
        kept = LocalWorkTables(own).open_work(scene.assignment)
    assert (dict(kept.fields), dict(kept.fields_left_open)) == ({}, {})


def test_of_the_fields_left_open_in_two_assignments_the_one_she_changed_last_comes_first(
    queue: ReviewQueue,
) -> None:
    # Two escalations name one expert, and no review batch of hers holds either field, so each
    # assignment gives the work on one field alone (UC-16 E3.1). The service reads the assignments
    # in the order of their random identifiers. The later change therefore falls on the second field
    # and then on the first, and a join that ignored its time would give one of the two wrong.
    scene, clock = queue.scene, queue.world.clock
    first, second = scene.fields
    turns = (first, second, first)
    expert = scene.another_expert()
    for field in scene.fields:
        scene.escalate_to(expert, field)
    shown: list[tuple[FieldOfASequenceId, UnsavedWork | None]] = []

    with open_own_file(queue.world.folder) as own:
        service = _session(queue, LocalWorkTables(own))
        for field in turns:
            clock.advance(_A_MINUTE)
            service.keep_partial_work(expert, field, _chosen(field))
            following = service.get_next_doubtful_field(expert, None, local_media_only=False)
            assert following is not None
            shown.append((following.fields[0].field, following.kept_work))

    assert shown == [(field, _chosen(field)) for field in turns]


def test_no_record_file_and_no_outbox_entry_holds_the_kept_work(
    queue: ReviewQueue, signer: Ed25519Signer, tmp_path: Path
) -> None:
    # Nothing leaves her computer before she saves (UC-16 E3, D-455). Her answer on the other field
    # leaves, so the record file holds an answer, and only the kept work must be missing from it.
    scene, path = queue.scene, tmp_path / "0001.jsonl"
    first, second = scene.fields
    with open_own_file(queue.world.folder) as own:
        service = _session(queue, LocalWorkTables(own))
        service.keep_partial_work(scene.expert, first, _work(queue, _ONLY_IN_THE_WORK))
        service.record_answer(scene.expert, second, scene.value_answer())

    checked = write_and_check(queue.world, signer, path)

    assert checked.verdict is FileVerdict.ACCEPTED
    assert "Answer" in [record.type for record in checked.waiting]
    assert all(_ONLY_IN_THE_WORK not in json.dumps(each.body) for each in checked.waiting)
    assert _ONLY_IN_THE_WORK.encode() not in path.read_bytes()
    ((held,),) = queue.world.rows("SELECT work FROM unsaved_field_work")
    assert _ONLY_IN_THE_WORK in str(held)
