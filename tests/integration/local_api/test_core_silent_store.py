"""Service tests of the acts of an annotator while the cloud store does not answer (CE-4, D-370).

A silent store is a cloud store that does not answer. The enforcement point reads in
Synchronisation's file that the last exchange of this computer's key met one, and refuses an act
that needs the store before the act saves anything. The tests keep that finding in the file and
call the local API over a composed core. The exchange that finds a silence is tested in
tests/integration/synchronisation/test_store_silence.py and in test_running_core.py.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Final

import pytest
from pydantic import TypeAdapter

from pacha.annotation.adapters import ExpertsInForceView
from pacha.local_api.enforcement import ThisComputersStore
from pacha.local_api.key_in_force import KeyRead, KeyUnread
from pacha.shared_kernel.dtos import SequenceAnswer
from pacha.shared_kernel.enumerations import BatchFilter, PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import AssignmentId, BatchId, ComputerKeyId, PersonId
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.shared_kernel.views import PeopleView, StoreRoomView
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.clock import FakeClock
from tests.support.models_api import local_api
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.store_room import keep_silence
from tests.support.take import Scene

LAUNCH_KEY: Final = "a-launch-key-for-the-silent-store-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}
STORE_UNAVAILABLE: Final = (503, {"exception": "CloudStoreUnavailable"})


@dataclass(frozen=True, slots=True)
class _Working:
    """An annotator at work on a batch when the connection drops, with another batch on offer.

    Attributes:
        folder: The data folder of her computer.
        annotator: The annotator.
        assignment: Her assignment.
        answer: Her answer to the batch's sequence, which no one saved yet.
        offered: A second batch, which she may take.
    """

    folder: Path
    annotator: PersonId
    assignment: AssignmentId
    answer: SequenceAnswer
    offered: BatchId

    def waiting(self) -> list[str]:
        """Give the type of each record that waits in the outbox, in the order she made them."""
        with RecordOutbox(self.folder / OUTBOX_FILE, OneFolder(SHARED_FOLDER)) as outbox:
            return [record.type for record in outbox.records_for(SHARED_FOLDER)]


@pytest.fixture(name="working")
def _working(module_files: ModuleFiles) -> _Working:
    # The world reads the experts as the core does, so the core's start keeps the batch's rows,
    # as tests/integration/local_api/test_core_fields_to_answer.py explains.
    module_files.create(Module.SYNCHRONISATION)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    with PartitionWorld.open(module_files.folder, experts=ExpertsInForceView(people)) as world:
        scene = AnswerScene.take(world)
        offered = Scene(world).annotation_batch(sequences=1).batch
        answer = scene.answer(number="2")
        working = _Working(module_files.folder, scene.holder, scene.assignment, answer, offered)
    active = {"id": working.annotator, "status": PersonStatus.ACTIVE}
    module_files.arrange(Module.SYNCHRONISATION, "person", active)
    grant = grant_row(working.annotator, Role.ANNOTATOR)
    module_files.arrange(Module.SYNCHRONISATION, "role_grant", grant)
    keep_silence(module_files.folder, KEY)
    return working


@pytest.mark.parametrize(
    ("key", "answers"),
    [
        (KEY, False),
        (ComputerKeyId("b" * 64), True),
        (None, True),
        (KeyUnread.SECURE_STORE_SILENT, True),
    ],
    ids=["same key", "new key", "no key", "key unread"],
)
def test_a_silence_counts_only_for_the_key_whose_exchange_met_it(
    module_files: ModuleFiles, key: KeyRead, *, answers: bool
) -> None:
    module_files.create(Module.SYNCHRONISATION)
    keep_silence(module_files.folder, KEY)
    room = StoreRoomView(module_files.owner_file(Module.SYNCHRONISATION))

    assert ThisComputersStore(room, lambda: key).answers() is answers


def _call(working: _Working, operation: str, **body: object) -> tuple[int, object]:
    with local_api(working.folder, LAUNCH_KEY) as api:
        answer = api.post(f"/annotation/{operation}", json=body, headers=AUTHORIZED)
    return answer.status_code, answer.json() if answer.content else None


def test_a_take_answers_503_and_writes_no_record(working: _Working) -> None:
    before = working.waiting()

    answer = _call(working, "take_batch", holder=str(working.annotator), batch=str(working.offered))

    assert answer == STORE_UNAVAILABLE
    assert working.waiting() == before


def test_the_batches_on_offer_answer_503(working: _Working) -> None:
    answer = _call(
        working,
        "list_offered_batches",
        annotator=str(working.annotator),
        filter=BatchFilter.ALL.value,
    )

    assert answer == STORE_UNAVAILABLE


def test_her_answers_save_and_their_records_wait_in_the_outbox(working: _Working) -> None:
    before = working.waiting()

    answer = _call(
        working,
        "record_sequence_answers",
        annotator=str(working.annotator),
        assignment=str(working.assignment),
        sequence=str(working.answer.sequence),
        answer=TypeAdapter(SequenceAnswer).dump_python(working.answer, mode="json"),
    )

    assert answer == (204, None)
    # She answered two fields of the sequence, and each answer is a record of its own (D-265).
    new = working.waiting()[len(before) :]
    assert new.count("Answer") == 2


def test_a_query_outside_the_table_still_answers(working: _Working) -> None:
    status, fields = _call(
        working,
        "list_fields_to_answer",
        annotator=str(working.annotator),
        assignment=str(working.assignment),
    )

    assert status == 200
    assert isinstance(fields, list)
    assert len(fields) == 2
