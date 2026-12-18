"""Service tests of list_job_values through the composed core and the local API.

The address answers only a request that carries the key of the launch (S9 of D-1061), and the one
enforcement point of the role matrix admits ML practitioners alone (D-190). The job's field and its
values come from the unit scene of tests/support/job_values.py, written into the data folder before
the core opens it, and the practitioner's role comes from Synchronisation's file, as in a running
PACHA.
"""

# pylint: disable=duplicate-code  # Every test of the running core opens it in the same few lines.

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import pytest
from fastapi.testclient import TestClient

from pacha.annotation.adapters import ExpertsInForceView
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ObservationFieldId, PersonId
from pacha.shared_kernel.services import OneFolder
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.clock import FakeClock
from tests.support.job_values import MOUNTAIN_TAPIR, TAPIR_TAXON, JobField
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

LAUNCH_KEY: Final = "a-launch-key-for-the-job-values-tests-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}
ADDRESS: Final = "/annotation/list_job_values"


@contextmanager
def _local_api(folder: Path) -> Iterator[TestClient]:
    # The core composes its modules over the test's data folder, as at a launch (S9 of D-1061).
    changes = ChangeFeed()
    nothing_to_read = NoRecordFileRead()
    shared = OneFolder(SHARED_FOLDER)
    ports = KernelPorts(nothing_to_read, nothing_to_read, shared, FakeClock(), KEY)
    with CoreThread(lambda: Core.open(folder, ports, changes)) as core:
        app = create_app(LaunchKey(LAUNCH_KEY), core, changes)
        with TestClient(app) as api:
            yield api


def _person(files: ModuleFiles, person: PersonId, *roles: Role) -> None:
    files.arrange(Module.SYNCHRONISATION, "person", {"id": person, "status": PersonStatus.ACTIVE})
    files.arrange(Module.SYNCHRONISATION, "role_grant", *(grant_row(person, r) for r in roles))


@pytest.fixture(name="job")
def _job(module_files: ModuleFiles) -> tuple[PersonId, ObservationFieldId]:
    # The scene adds a field of a species and a retired value; the world closes its files before
    # the core opens them. The world's rule reads the experts through the people view, as the
    # core's does, so the core's start keeps the rows that the scene wrote (C13 of D-1066).
    module_files.create(Module.SYNCHRONISATION)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    with PartitionWorld.open(module_files.folder, experts=ExpertsInForceView(people)) as world:
        scene = JobField.open(world)
        scene.add(MOUNTAIN_TAPIR, taxon=TAPIR_TAXON)
        scene.add("Venado", retired=True)
        practitioner, field = scene.practitioner, scene.field
    _person(module_files, practitioner, Role.ML_PRACTITIONER)
    return practitioner, field


def _ask(
    api: TestClient, person: PersonId, field: ObservationFieldId, *, headers: dict[str, str]
) -> tuple[int, object]:
    body = {"ml_practitioner": str(person), "job": str(field)}
    answer = api.post(ADDRESS, json=body, headers=headers)
    return answer.status_code, answer.json() if answer.content else None


def test_the_address_lists_the_values_for_a_request_with_the_launch_key(
    module_files: ModuleFiles, job: tuple[PersonId, ObservationFieldId]
) -> None:
    practitioner, field = job

    with _local_api(module_files.folder) as api:
        status, listed = _ask(api, practitioner, field, headers=AUTHORIZED)

    assert status == 200
    assert isinstance(listed, list)
    assert [(each["name"], each["status"]) for each in listed] == [
        ("Tapir de montaña", "Current"),
        ("Venado", "Retired"),
    ]
    assert listed[0]["scientific_name"] == "Tapirus pinchaque"
    assert listed[0]["rank"] == "species"
    assert listed[0]["name_translations"] == [{"language": "English", "text": "Mountain tapir"}]


def test_the_address_refuses_a_request_without_the_key_of_the_launch(
    module_files: ModuleFiles, job: tuple[PersonId, ObservationFieldId]
) -> None:
    practitioner, field = job

    with _local_api(module_files.folder) as api:
        without_key = _ask(api, practitioner, field, headers={})
        wrong_key = _ask(api, practitioner, field, headers={"Authorization": "Bearer another-key"})

    assert (without_key[0], wrong_key[0]) == (401, 401)


@pytest.mark.parametrize("role", [Role.ANNOTATOR, Role.EXPERT, Role.COORDINATOR])
def test_the_role_matrix_refuses_a_person_who_holds_no_ml_practitioner_role(
    module_files: ModuleFiles, job: tuple[PersonId, ObservationFieldId], role: Role
) -> None:
    _, field = job
    other = PersonId(uuid.uuid4())
    _person(module_files, other, role)

    with _local_api(module_files.folder) as api:
        refused = _ask(api, other, field, headers=AUTHORIZED)

    assert refused == (403, {"exception": "ActOutsideRole"})


def test_a_field_that_the_file_does_not_hold_answers_not_found(
    module_files: ModuleFiles, job: tuple[PersonId, ObservationFieldId]
) -> None:
    practitioner, _ = job

    with _local_api(module_files.folder) as api:
        answer = _ask(api, practitioner, ObservationFieldId(uuid.uuid4()), headers=AUTHORIZED)

    assert answer[0] == 404
