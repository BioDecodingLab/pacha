"""Service test of get_pending_work through the composed core: the home of two people.

An annotator's home names her batch, and a coordinator's home lists the member who awaits a role
(UC-44 E2). The annotator's batch comes from the unit scene of UC-02 (tests/support/answers.py).
Annotation's own command and subscriber wrote its take, so the home reads the assignment as PACHA
keeps it. The roles come from Synchronisation's file, as in a running PACHA.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Final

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
from pacha.synchronisation.records import PERSON
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.bus import History
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.waiting_membership import WaitingMembership
from tests.support.waiting_work import WaitingWork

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


def _home_of(member: PersonId, folder: Path, arrived: ArrivedRecords) -> dict[str, Any]:
    # The one role of a person's home, as the window receives it from the local API.
    with _local_api(folder, arrived) as api:
        answer = api.post(
            "/desktop_shell/get_pending_work",
            json={"member": str(member)},
            headers={"Authorization": f"Bearer {LAUNCH_KEY}"},
        )
    assert answer.status_code == 200, answer.text
    (role,) = answer.json()["roles"]
    return dict(role)


def test_the_home_of_an_annotator_names_her_batch_as_her_next_thing(
    module_files: ModuleFiles,
) -> None:
    annotator, code, history = _taken_batch(module_files)

    role = _home_of(annotator, module_files.folder, history)

    assert role["role"] == "annotator"
    assert (role["next_thing"]["kind"], role["next_thing"]["subject"]) == (
        "BatchSequencesLeft",
        code,
    )
    assert role["next_thing"]["remaining"] == 3


def test_the_home_of_a_coordinator_lists_the_member_who_awaits_a_role(
    module_files: ModuleFiles,
) -> None:
    work = WaitingWork(module_files)
    coordinator = work.person("Beatriz Lozano", Role.COORDINATOR)
    member = work.person("Celso Rivas")
    # Her own Person record is the first about her, so no coordinator recorded her.
    WaitingMembership(work).arrived(PERSON, member, 1, person=str(member), language="Spanish")

    role = _home_of(coordinator, module_files.folder, History())

    assert role["role"] == "coordinator"
    awaiting = [item for item in role["items"] if item["kind"] == "MemberAwaitingRole"]
    assert [(item["subject"], item["waited_days"]) for item in awaiting] == [("Celso Rivas", 1)]
