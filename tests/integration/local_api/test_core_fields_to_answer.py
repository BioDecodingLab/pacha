"""Service tests of list_fields_to_answer through the composed core and the local API.

The address answers only a request that carries the key of the launch (S9 of D-1061), and the one
enforcement point of the role matrix refuses a person whose roles the matrix excludes (D-190). The
annotator's batch comes from the unit scene of UC-02 (tests/support/answers.py), written into the
data folder before the core opens it, and her roles come from Synchronisation's file, as in a
running PACHA.
"""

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
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from pacha.shared_kernel.services import OneFolder
from pacha.shared_kernel.views import PeopleView
from tests.support.annotation import KEY, SHARED_FOLDER, PartitionWorld
from tests.support.answers import AnswerScene
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row

LAUNCH_KEY: Final = "a-launch-key-for-the-fields-tests-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}
ADDRESS: Final = "/annotation/list_fields_to_answer"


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


@pytest.fixture(name="batch")
def _batch(module_files: ModuleFiles) -> tuple[PersonId, AssignmentId]:
    # The scene takes a batch of one sequence that asks a list field and a number field; the
    # world closes its files before the core opens them. The world's rule reads the experts
    # through the people view, as the core's does, so the core's start finds the same
    # declaration of Annotation's reactions and keeps the batch's rows. Another declaration
    # would clear them and replay the folder's record files, which hold none (C13 of D-1066).
    module_files.create(Module.SYNCHRONISATION)
    people = PeopleView(module_files.owner_file(Module.SYNCHRONISATION), FakeClock())
    with PartitionWorld.open(module_files.folder, experts=ExpertsInForceView(people)) as world:
        scene = AnswerScene.take(world)
        holder, assignment = scene.holder, scene.assignment
    _person(module_files, holder, Role.ANNOTATOR)
    return holder, assignment


def _ask(
    api: TestClient, annotator: PersonId, assignment: AssignmentId, *, headers: dict[str, str]
) -> tuple[int, object]:
    body = {"annotator": str(annotator), "assignment": str(assignment)}
    answer = api.post(ADDRESS, json=body, headers=headers)
    return answer.status_code, answer.json() if answer.content else None


def test_the_address_lists_the_fields_and_choices_for_a_request_with_the_launch_key(
    module_files: ModuleFiles, batch: tuple[PersonId, AssignmentId]
) -> None:
    holder, assignment = batch

    with _local_api(module_files.folder) as api:
        status, shown = _ask(api, holder, assignment, headers=AUTHORIZED)

    assert status == 200
    assert isinstance(shown, list)
    by_kind = {each["kind"]: each for each in shown}
    assert sorted(by_kind) == ["list of values", "number"]
    assert by_kind["list of values"]["name"] == "an invented field"
    assert by_kind["list of values"]["several_values"] is True
    assert [c["name"] for c in by_kind["list of values"]["choices"]] == ["an invented value"] * 3
    assert by_kind["number"]["choices"] == []
    assert by_kind["number"]["range"] is None


def test_the_address_refuses_a_request_without_the_key_of_the_launch(
    module_files: ModuleFiles, batch: tuple[PersonId, AssignmentId]
) -> None:
    holder, assignment = batch

    with _local_api(module_files.folder) as api:
        without_key = _ask(api, holder, assignment, headers={})
        wrong_key = _ask(api, holder, assignment, headers={"Authorization": "Bearer another-key"})

    assert (without_key[0], wrong_key[0]) == (401, 401)


@pytest.mark.parametrize("role", [Role.EXPERT, Role.COORDINATOR, Role.SPECIALIST])
def test_the_role_matrix_refuses_a_person_who_holds_no_annotator_role(
    module_files: ModuleFiles, batch: tuple[PersonId, AssignmentId], role: Role
) -> None:
    _, assignment = batch
    other = PersonId(uuid.uuid4())
    _person(module_files, other, role)

    with _local_api(module_files.folder) as api:
        refused = _ask(api, other, assignment, headers=AUTHORIZED)

    assert refused == (403, {"exception": "ActOutsideRole"})


def test_a_person_the_organisation_does_not_hold_is_refused_at_the_enforcement_point(
    module_files: ModuleFiles, batch: tuple[PersonId, AssignmentId]
) -> None:
    _, assignment = batch

    with _local_api(module_files.folder) as api:
        refused = _ask(api, PersonId(uuid.uuid4()), assignment, headers=AUTHORIZED)

    assert refused == (403, {"exception": "ActOutsideRole"})


def test_an_assignment_that_the_store_does_not_hold_answers_not_found(
    module_files: ModuleFiles, batch: tuple[PersonId, AssignmentId]
) -> None:
    holder, _ = batch

    with _local_api(module_files.folder) as api:
        answer = _ask(api, holder, AssignmentId(uuid.uuid4()), headers=AUTHORIZED)

    assert answer[0] == 404
