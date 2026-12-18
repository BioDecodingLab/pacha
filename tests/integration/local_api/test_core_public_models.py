"""Service tests of list_public_models through the composed core and the local API.

The address answers only a request that carries the key of the launch (S9 of D-1061), and the one
enforcement point of the role matrix admits an ML practitioner alone (D-190). The core reads the
table that ships with the version, so no request leaves the computer; the tests give it a table of
two invented sources, and one test reads the table of the release itself. Every model here is
invented (D-1082).
"""

import dataclasses
import socket
from typing import Final, NoReturn

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api import models_parts
from pacha.models.adapters import ADAPTERS
from pacha.models.model_source import ModelSource
from pacha.models.public_models import PUBLIC_MODELS, PublicModel
from pacha.shared_kernel.identifiers import PersonId
from tests.support.model_files import public_line
from tests.support.models import COORDINATOR, EXPERT, PRACTITIONER
from tests.support.models_api import ANNOTATOR, grant_the_four_roles, local_api
from tests.support.module_files import ModuleFiles
from tests.support.synchronisation import InMemoryKeyring

LAUNCH_KEY: Final = "a-launch-key-for-the-list-of-public-models-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}
ADDRESS: Final = "/models/list_public_models"


def _line(source: str, name: str, version: str) -> PublicModel:
    line = public_line(b"invented weights", f"https://example.org/{name}.onnx", name=name)
    return dataclasses.replace(line, source=source, version=version)


# Two sources whose lines the core must sort: the table lists them out of order.
TABLE: Final = (
    _line("Invented Wildlife Lab", "Beta Detector", "v2"),
    _line("Another Invented Source", "Zeta Classifier", "v1"),
    _line("Invented Wildlife Lab", "Alpha Detector", "v1"),
)


@pytest.fixture(name="files")
def _files(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> ModuleFiles:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    return grant_the_four_roles(module_files)


def _ask(api: TestClient, person: PersonId, *, headers: dict[str, str]) -> tuple[int, object]:
    answer = api.post(ADDRESS, json={"ml_practitioner": str(person)}, headers=headers)
    return answer.status_code, answer.json() if answer.content else None


@pytest.fixture(name="invented_table")
def _invented_table(monkeypatch: pytest.MonkeyPatch) -> None:
    # The core reaches the invented table in place of the table of the release.
    local = dataclasses.replace(ADAPTERS, source=lambda root: ModelSource(root, table=TABLE))
    monkeypatch.setattr(models_parts, "MODELS_ADAPTERS", local)


@pytest.mark.usefixtures("invented_table")
def test_the_address_lists_the_public_models_by_source_name_and_version_for_the_launch_key(
    files: ModuleFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    attempts: list[object] = []

    def refuse(_self: socket.socket, address: object) -> NoReturn:
        attempts.append(address)
        message = "a list of public models reaches no network"
        raise ConnectionRefusedError(message)

    with local_api(files.folder, LAUNCH_KEY) as api:
        # The test client calls the app inside this process, so the guard starts after the core
        # opens and sees only what the query itself does.
        monkeypatch.setattr(socket.socket, "connect", refuse)
        status, shown = _ask(api, PRACTITIONER, headers=AUTHORIZED)

    assert not attempts
    assert status == 200
    assert shown == [
        {
            "public_source": source,
            "weights_file": None,
            "model_name": name,
            "model_version": version,
            "model_size": "compact",
        }
        for source, name, version in (
            ("Another Invented Source", "Zeta Classifier", "v1"),
            ("Invented Wildlife Lab", "Alpha Detector", "v1"),
            ("Invented Wildlife Lab", "Beta Detector", "v2"),
        )
    ]


def test_the_core_lists_the_table_that_ships_with_the_release(files: ModuleFiles) -> None:
    with local_api(files.folder, LAUNCH_KEY) as api:
        status, shown = _ask(api, PRACTITIONER, headers=AUTHORIZED)

    assert status == 200
    assert isinstance(shown, list)
    assert sorted(
        (row["public_source"], row["model_name"], row["model_version"], row["model_size"])
        for row in shown
    ) == sorted((line.source, line.name, line.version, line.size) for line in PUBLIC_MODELS)


@pytest.mark.usefixtures("invented_table")
def test_the_address_refuses_a_request_without_the_key_of_the_launch(files: ModuleFiles) -> None:
    with local_api(files.folder, LAUNCH_KEY) as api:
        without_key = _ask(api, PRACTITIONER, headers={})
        wrong_key = _ask(api, PRACTITIONER, headers={"Authorization": "Bearer another-key"})

    assert (without_key[0], wrong_key[0]) == (401, 401)


@pytest.mark.usefixtures("invented_table")
@pytest.mark.parametrize(
    "person",
    [ANNOTATOR, COORDINATOR, EXPERT],
    ids=["an annotator", "a coordinator", "an expert"],
)
def test_the_role_matrix_refuses_a_person_who_is_not_an_ml_practitioner(
    files: ModuleFiles, person: PersonId
) -> None:
    with local_api(files.folder, LAUNCH_KEY) as api:
        refused = _ask(api, person, headers=AUTHORIZED)

    assert refused == (403, {"exception": "ActOutsideRole"})
