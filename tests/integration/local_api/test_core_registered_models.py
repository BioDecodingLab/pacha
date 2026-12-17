"""Service tests of list_registered_models through the composed core and the local API.

The address answers only a request that carries the key of the launch (S9 of D-1061), and the one
enforcement point of the role matrix admits an expert or an ML practitioner and refuses any other
role (D-190). The models are rows in Models' own file, written before the core opens it, and the
roles come from Synchronisation's file, as in a running PACHA.
"""

import json
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.enumerations import ModelState, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import OneFolder
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring

LAUNCH_KEY: Final = "a-launch-key-for-the-list-of-models-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}
ADDRESS: Final = "/models/list_registered_models"
ORGANISATION: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f60f0b0"
JOB: Final = "00000000-0000-0000-0000-000000000041"
PRACTITIONER: Final = PersonId(uuid.UUID(int=31))
EXPERT: Final = PersonId(uuid.UUID(int=32))
ANNOTATOR: Final = PersonId(uuid.UUID(int=35))
COORDINATOR: Final = PersonId(uuid.UUID(int=34))


@contextmanager
def _local_api(folder: Path) -> Iterator[TestClient]:
    # The core composes its modules over the test's data folder, as at a launch (S9 of D-1061).
    changes = ChangeFeed()
    nothing_to_read = NoRecordFileRead()
    ports = KernelPorts(
        nothing_to_read, nothing_to_read, OneFolder(SHARED_FOLDER), FakeClock(), KEY
    )
    with (
        CoreThread(lambda: Core.open(folder, ports, changes)) as core,
        TestClient(create_app(LaunchKey(LAUNCH_KEY), core, changes)) as api,
    ):
        yield api


@pytest.fixture(name="files")
def _files(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> ModuleFiles:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    module_files.arrange(Module.SYNCHRONISATION, "organisation", {"id": ORGANISATION})
    for person, role in (
        (PRACTITIONER, Role.ML_PRACTITIONER),
        (EXPERT, Role.EXPERT),
        (ANNOTATOR, Role.ANNOTATOR),
        (COORDINATOR, Role.COORDINATOR),
    ):
        module_files.arrange(Module.SYNCHRONISATION, "role_grant", grant_row(person, role))
    return module_files


def _model(files: ModuleFiles, name: str, state: ModelState) -> str:
    (identifier,) = files.arrange(
        Module.MODELS,
        "model",
        {
            "name": name,
            "version": "v1",
            "model_size": "compact",
            "state": state,
            "jobs": json.dumps([JOB]),
            "mapped_value": json.dumps({}),
            "stations_may_have_seen": json.dumps([]),
            "organisation": ORGANISATION,
        },
    )
    files.arrange(Module.MODELS, "detector", {"id": identifier})
    return identifier


def _ask(api: TestClient, member: PersonId, *, headers: dict[str, str]) -> tuple[int, object]:
    answer = api.post(ADDRESS, json={"member": str(member)}, headers=headers)
    return answer.status_code, answer.json() if answer.content else None


@pytest.mark.parametrize("member", [EXPERT, PRACTITIONER], ids=["an expert", "an ML practitioner"])
def test_the_address_lists_the_models_for_a_request_with_the_launch_key(
    files: ModuleFiles, member: PersonId
) -> None:
    rejected = _model(files, "Zorro", ModelState.REJECTED)
    current = _model(files, "Águila", ModelState.CURRENT)

    with _local_api(files.folder) as api:
        status, shown = _ask(api, member, headers=AUTHORIZED)

    assert status == 200
    assert isinstance(shown, list)
    assert [(row["model"], row["model_name"], row["state"]) for row in shown] == [
        (current, "Águila", "Current"),
        (rejected, "Zorro", "Rejected"),
    ]
    assert shown[0]["model_kind"] == "Detector"
    assert shown[0]["jobs"] == [JOB]


def test_the_address_refuses_a_request_without_the_key_of_the_launch(files: ModuleFiles) -> None:
    _model(files, "Águila", ModelState.CURRENT)

    with _local_api(files.folder) as api:
        without_key = _ask(api, PRACTITIONER, headers={})
        wrong_key = _ask(api, PRACTITIONER, headers={"Authorization": "Bearer another-key"})

    assert (without_key[0], wrong_key[0]) == (401, 401)


@pytest.mark.parametrize("member", [ANNOTATOR, COORDINATOR], ids=["an annotator", "a coordinator"])
def test_the_role_matrix_refuses_a_person_who_is_neither_an_expert_nor_an_ml_practitioner(
    files: ModuleFiles, member: PersonId
) -> None:
    _model(files, "Águila", ModelState.CURRENT)

    with _local_api(files.folder) as api:
        refused = _ask(api, member, headers=AUTHORIZED)

    assert refused == (403, {"exception": "ActOutsideRole"})
