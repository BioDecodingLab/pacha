"""Service test of get_pending_work through the composed core: an annotator's batch on her home.

The annotator's batch comes from the unit scene of UC-02 (tests/support/answers.py). Annotation's
own command and subscriber wrote its take, so the home reads the assignment as PACHA keeps it. Her
role comes from Synchronisation's file, as in a running PACHA.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from fastapi.testclient import TestClient

from pacha.annotation.adapters import ExpertsInForceView
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.bus import ArrivedRecords
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import OneFolder
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

LAUNCH_KEY: Final = "a-launch-key-for-the-home-test-0123456789"


@contextmanager
def _local_api(folder: Path, arrived: ArrivedRecords) -> Iterator[TestClient]:
    # The core reads the same history of arrivals as the scene, so it keeps the scene's rows.
    ports = KernelPorts(arrived, NoRecordFileRead(), OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    changes = ChangeFeed()
    with CoreThread(lambda: Core.open(folder, ports, changes)) as core:
        app = create_app(LaunchKey(LAUNCH_KEY), core, changes)
        with TestClient(app) as api:
            yield api


def _taken_batch(files: ModuleFiles) -> tuple[PersonId, str, ArrivedRecords]:
    # An annotator who took a batch of three sequences and answered none, the batch's code, and
    # the arrived records from which her rows came.
    files.create(Module.SYNCHRONISATION)
    people = PeopleView(files.owner_file(Module.SYNCHRONISATION), FakeClock())
    with PartitionWorld.open(files.folder, experts=ExpertsInForceView(people)) as world:
        scene = AnswerScene.take(world, sequences=3)
        world.arrive(*(record for act in world.outbox.appended for record in act))
        ((code,),) = world.own.connection.execute(
            "SELECT code FROM batch WHERE id = ?", (str(scene.offer.batch),)
        ).fetchall()
    person = {"id": scene.holder, "status": PersonStatus.ACTIVE}
    files.arrange(Module.SYNCHRONISATION, "person", person)
    files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(scene.holder, Role.ANNOTATOR))
    return scene.holder, str(code), world.history


def test_the_home_of_an_annotator_names_her_batch_as_her_next_thing(
    module_files: ModuleFiles,
) -> None:
    annotator, code, history = _taken_batch(module_files)

    with _local_api(module_files.folder, history) as api:
        answer = api.post(
            "/desktop_shell/get_pending_work",
            json={"member": str(annotator)},
            headers={"Authorization": f"Bearer {LAUNCH_KEY}"},
        )

    assert answer.status_code == 200, answer.text
    (role,) = answer.json()["roles"]
    assert role["role"] == "annotator"
    assert (role["next_thing"]["kind"], role["next_thing"]["subject"]) == (
        "BatchSequencesLeft",
        code,
    )
    assert role["next_thing"]["remaining"] == 3
