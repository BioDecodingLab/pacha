"""Service tests of get_folder_station through the composed core and the local API.

The address answers only a request that carries the key of the launch (S9 of D-1061), and the one
enforcement point of the role matrix admits a coordinator and refuses any other role (D-190). The
pattern is a row of Media's own file, the station one of the Field register's file and the roles
come from Synchronisation's file, as in a running PACHA (D-1057).
"""

from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from tests.support.models import COORDINATOR, EXPERT, PRACTITIONER
from tests.support.models_api import ANNOTATOR, ORGANISATION, grant_the_four_roles, local_api
from tests.support.module_files import ModuleFiles
from tests.support.synchronisation import InMemoryKeyring

LAUNCH_KEY: Final = "a-launch-key-for-the-station-of-a-card-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}


@pytest.fixture(name="files")
def _files(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> ModuleFiles:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    return grant_the_four_roles(module_files)


def _ask(api: TestClient, person: PersonId, *, headers: dict[str, str]) -> tuple[int, object]:
    answer = api.post(
        "/media/get_folder_station",
        json={"coordinator": str(person), "card_folder": "/cards/ST03_R1"},
        headers=headers,
    )
    return answer.status_code, answer.json() if answer.content else None


def test_the_address_gives_the_register_s_station_for_a_request_with_the_launch_key(
    files: ModuleFiles,
) -> None:
    (station,) = files.arrange(
        Module.FIELD_REGISTER, "station", {"code": "ST03", "organisation": ORGANISATION}
    )
    files.arrange(
        Module.MEDIA,
        "folder_name_pattern",
        {"organisation": ORGANISATION, "pattern": "{station}_R{revision}"},
    )

    with local_api(files.folder, LAUNCH_KEY) as api:
        answered = _ask(api, COORDINATOR, headers=AUTHORIZED)

    assert answered == (200, {"station": station, "folder_name": "ST03"})


def test_the_address_refuses_a_request_without_the_key_of_the_launch(files: ModuleFiles) -> None:
    with local_api(files.folder, LAUNCH_KEY) as api:
        without_key = _ask(api, COORDINATOR, headers={})
        wrong_key = _ask(api, COORDINATOR, headers={"Authorization": "Bearer another-key"})

    assert (without_key[0], wrong_key[0]) == (401, 401)


@pytest.mark.parametrize(
    "person",
    [ANNOTATOR, EXPERT, PRACTITIONER],
    ids=["an annotator", "an expert", "an ML practitioner"],
)
def test_the_role_matrix_refuses_a_person_who_is_not_a_coordinator(
    files: ModuleFiles, person: PersonId
) -> None:
    with local_api(files.folder, LAUNCH_KEY) as api:
        refused = _ask(api, person, headers=AUTHORIZED)

    assert refused == (403, {"exception": "ActOutsideRole"})
