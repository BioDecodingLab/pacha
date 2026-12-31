"""Tests of a deployment's annotation work, joined from two modules' files (UC-13 Retrieve, E3)."""

import uuid
from typing import Final

from pacha.field_register.adapters import AnnotationWork
from pacha.shared_kernel.dtos import OpenBatchHold, SequenceStateCount
from pacha.shared_kernel.enumerations import AnswerState, BatchState, FieldState, SequenceState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchCode, DeploymentId
from pacha.shared_kernel.views import AnswerView, BatchView, FieldOfASequenceView, SequenceView
from tests.support.clock import START
from tests.support.module_files import ModuleFiles

DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600204"))
ELSEWHERE: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600205"))


def _annotated_sequence(files: ModuleFiles, deployment: DeploymentId, batch: str) -> None:
    """Write a sequence of two photos that a batch holds, with one answer to one open field."""
    [sequence] = files.arrange(Module.MEDIA, "sequence", {})
    photo = {"sequence": sequence, "deployment": deployment}
    files.arrange(Module.MEDIA, "card_medium", photo, photo)
    [field] = files.arrange(
        Module.ANNOTATION,
        "field_of_a_sequence",
        {
            "sequence": sequence,
            "field": uuid.uuid4(),
            "state": FieldState.OPEN,
            "arrived_at": START,
        },
    )
    [answer] = files.arrange(
        Module.ANNOTATION, "observation", {"field_of_a_sequence": field, "arrived_at": START}
    )
    given = {"id": answer, "state": AnswerState.CURRENT, "counted": True}
    files.arrange(Module.ANNOTATION, "answer", given)
    stay = {"batch": batch, "sequence": sequence, "held": True}
    files.arrange(Module.ANNOTATION, "batch_membership", stay)


def test_each_count_reads_the_sequences_whose_photos_lie_in_the_deployment(
    module_files: ModuleFiles,
) -> None:
    open_batch = {"code": "B26-0903-4f2a", "state": BatchState.OPEN}
    [batch] = module_files.arrange(Module.ANNOTATION, "batch", open_batch)
    for deployment in (DEPLOYMENT, DEPLOYMENT, ELSEWHERE):
        _annotated_sequence(module_files, deployment, batch)
    annotation = module_files.owner_file(Module.ANNOTATION)
    work = AnnotationWork(
        sequences=SequenceView(module_files.owner_file(Module.MEDIA)),
        fields=FieldOfASequenceView(annotation),
        answers=AnswerView(annotation),
        batches=BatchView(annotation),
    )

    assert work.sequence_counts(DEPLOYMENT) == [
        SequenceStateCount(state=SequenceState.OPEN, count=2)
    ]
    assert work.answer_count(DEPLOYMENT) == 2
    assert work.open_batch_holds(DEPLOYMENT) == [
        OpenBatchHold(batch=BatchCode("B26-0903-4f2a"), sequence_count=2)
    ]
