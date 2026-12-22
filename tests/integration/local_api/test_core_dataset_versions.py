"""Service tests of the lists of dataset versions through the composed core and the local API.

The rows are written into Models' own file before the core opens it, as the subscriber would write
them, and the roles come from Synchronisation's file, as in a running PACHA. A begun version needs
no other module's view, so its list answers in the core. A report needs the views of the person,
the fields, the stations and the media, which no task serves yet, so its list answers that its
task has not built them (D-1114).
"""

import uuid
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.shared_kernel.files import Module
from tests.support.models import COORDINATOR, PRACTITIONER
from tests.support.models_api import grant_the_four_roles, local_api
from tests.support.module_files import ModuleFiles
from tests.support.synchronisation import InMemoryKeyring

LAUNCH_KEY: Final = "a-launch-key-for-the-dataset-versions-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}
LINE: Final = str(uuid.UUID(int=600))
PARENT: Final = str(uuid.UUID(int=601))
_SETS: Final = (
    "observations",
    "held_back",
    "stations",
    "fields",
    "media",
    "surveys",
    "scope_deployments",
    "excluded_media",
    "decided_categories",
)
"""The columns of a version that keep a set of identifiers, here empty."""
FIRST_AUTHOR: Final = str(PRACTITIONER)
SECOND_AUTHOR: Final = str(COORDINATOR)


@pytest.fixture(name="files")
def _files(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> ModuleFiles:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = grant_the_four_roles(module_files)
    files.arrange(
        Module.MODELS,
        "line_of_versions",
        {"id": LINE, "name": "highland-2026", "scope": "scope", "number_on_scope": 1},
    )
    files.arrange(
        Module.MODELS,
        "dataset_version",
        {
            "id": PARENT,
            "number": 1,
            "name": "highland-2026-v1",
            "line": LINE,
            "saved_at": "2026-03-01T09:00:00+00:00",
            "evidence_level": "Final fields",
            "generated_by": str(PRACTITIONER),
            **dict.fromkeys(_SETS, "[]"),
        },
    )
    return files


def _begin(files: ModuleFiles, author: str, began_at: str) -> None:
    files.arrange(
        Module.MODELS,
        "begun_version",
        {"author": author, "began_at": began_at, "parent_version": PARENT, "record": began_at},
    )


def _list(api: TestClient, address: str, body: dict[str, object]) -> tuple[int, object]:
    answer = api.post(f"/models/{address}", json=body, headers=AUTHORIZED)
    return answer.status_code, answer.json() if answer.content else None


def test_the_core_lists_the_versions_begun_from_a_parent_in_the_order_they_began(
    files: ModuleFiles,
) -> None:
    _begin(files, SECOND_AUTHOR, "2026-03-02T10:00:00+00:00")
    _begin(files, FIRST_AUTHOR, "2026-03-01T10:00:00+00:00")

    with local_api(files.folder, LAUNCH_KEY) as api:
        status, shown = _list(
            api,
            "list_begun_versions",
            {"member": FIRST_AUTHOR, "parent": PARENT, "retraining_request": None},
        )

    assert status == 200
    assert isinstance(shown, list)
    assert [(begun["author"], begun["version_name"]) for begun in shown] == [
        (FIRST_AUTHOR, "highland-2026-v2"),
        (SECOND_AUTHOR, "highland-2026-v3"),
    ]


def test_the_core_answers_that_the_report_of_a_version_waits_for_the_views_of_other_modules(
    files: ModuleFiles,
) -> None:
    with local_api(files.folder, LAUNCH_KEY) as api:
        status, _ = _list(
            api,
            "get_dataset_version_listing",
            {"member": FIRST_AUTHOR, "survey": None, "period": None, "target_field": None},
        )

    assert status == 501
