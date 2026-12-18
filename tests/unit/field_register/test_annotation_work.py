"""Tests of the register's reading of Annotation's counts for a deployment (UC-13 Retrieve, E3)."""

import uuid
from typing import Final

from pacha.field_register.adapters import AnnotationWork
from pacha.shared_kernel.dtos import OpenBatchHold, SequenceStateCount
from pacha.shared_kernel.enumerations import SequenceState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import BatchCode, DeploymentId
from pacha.shared_kernel.views import AnswerView, BatchView, SequenceView
from tests.support.module_files import ModuleFiles

DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600204"))
_COUNTS: Final = [SequenceStateCount(state=SequenceState.OPEN, count=4)]
_HOLDS: Final = [OpenBatchHold(batch=BatchCode("B-0007"), sequence_count=3)]


# pylint: disable=abstract-method  # Each stand-in gives the one method that the register reads.


class _Sequences(SequenceView):
    """The view of sequences, with the one count that the test gives."""

    def state_counts(self, deployment: DeploymentId) -> list[SequenceStateCount]:
        """Give the counts of the deployment that the test names, and none for another."""
        return _COUNTS if deployment == DEPLOYMENT else []


class _Answers(AnswerView):
    """The view of answers, with the one count that the test gives."""

    def answer_count(self, deployment: DeploymentId) -> int:
        """Give 9 answers for the deployment that the test names, and none for another."""
        return 9 if deployment == DEPLOYMENT else 0


class _Batches(BatchView):
    """The view of batches, with the one hold that the test gives."""

    def open_batch_holds(self, deployment: DeploymentId) -> list[OpenBatchHold]:
        """Give the hold of the deployment that the test names, and none for another."""
        return _HOLDS if deployment == DEPLOYMENT else []


def test_each_count_comes_from_the_view_that_gives_it(module_files: ModuleFiles) -> None:
    annotation = module_files.owner_file(Module.ANNOTATION)
    work = AnnotationWork(_Sequences(annotation), _Answers(annotation), _Batches(annotation))

    read = (
        work.sequence_counts(DEPLOYMENT),
        work.answer_count(DEPLOYMENT),
        work.open_batch_holds(DEPLOYMENT),
    )

    assert read == (_COUNTS, 9, _HOLDS)
