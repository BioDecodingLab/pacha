"""Service test of list_retired_values_proposed through the composed core and the local API.

Models reads which values a model's categories map to from its own file, and which of them the
organisation retired from Annotation's file, through FieldValueView (UC-26 E3, D-1038).
"""

import json
import uuid
from typing import Final

import keyring
import pytest

from pacha.shared_kernel.files import Module
from tests.support.models import EXPERT
from tests.support.models_api import ORGANISATION, grant_the_four_roles, local_api
from tests.support.module_files import ModuleFiles
from tests.support.synchronisation import InMemoryKeyring

LAUNCH_KEY: Final = "a-launch-key-for-the-retired-values-test-0123456789"
AUTHORIZED: Final = {"Authorization": f"Bearer {LAUNCH_KEY}"}


@pytest.fixture(name="files")
def _files(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> ModuleFiles:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    return grant_the_four_roles(module_files)


def test_a_running_pacha_lists_the_retired_values_that_a_model_proposes(
    files: ModuleFiles,
) -> None:
    retired, in_use, not_proposed = (str(uuid.uuid4()) for _ in range(3))
    (model,) = files.arrange(
        Module.MODELS,
        "model",
        {
            "name": "Zorro",
            "version": "v1",
            "model_size": "compact",
            "state": "Accepted",
            "jobs": json.dumps([]),
            "mapped_value": json.dumps({"fox": retired, "tapir": in_use}),
            "stations_may_have_seen": json.dumps([]),
            "organisation": ORGANISATION,
        },
    )

    with local_api(files.folder, LAUNCH_KEY) as api:
        # Written once the core is open, which clears Annotation's rows that no record gave.
        files.arrange(
            Module.ANNOTATION,
            "field_value",
            {"id": retired, "retired": 1},
            {"id": in_use},
            {"id": not_proposed, "retired": 1},
        )
        answer = api.post(
            "/models/list_retired_values_proposed",
            json={"expert": str(EXPERT), "model": model},
            headers=AUTHORIZED,
        )

    assert (answer.status_code, answer.json()) == (200, [retired])
