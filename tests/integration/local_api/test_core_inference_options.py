"""A service test of get_inference_options through the composed core and the local API.

A running core must wire the query to the files of Media, the Field register and Annotation. The
security tests check the launch key and the roles at every address, so this test asks only for the
answer (S9 of D-1061, D-190). Every code and name here is invented.
"""

import json
from typing import Final

import keyring
import pytest

from pacha.shared_kernel.enumerations import FieldReaders, InterfaceLanguage, ModelState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.values import Interval, MultilingualText
from tests.support.clock import START
from tests.support.models import PRACTITIONER
from tests.support.models_api import ORGANISATION, grant_the_four_roles, local_api
from tests.support.module_files import ModuleFiles
from tests.support.synchronisation import InMemoryKeyring

LAUNCH_KEY: Final = "a-launch-key-for-the-options-of-a-run-0123456789"


def test_the_running_core_lists_what_a_run_may_cover_and_its_models(
    module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    files = grant_the_four_roles(module_files)
    deployment = _put_deployment(files)
    card, sequence = _put_card(files, deployment)
    batch = _put_batch(files, sequence)
    job, model = _put_model(files)

    with local_api(files.folder, LAUNCH_KEY) as api:
        answer = api.post(
            "/models/get_inference_options",
            json={"member": str(PRACTITIONER)},
            headers={"Authorization": f"Bearer {LAUNCH_KEY}"},
        )

    assert answer.status_code == 200
    shown = answer.json()
    day = START.date().isoformat()
    assert shown["cards"] == [
        {
            "card": card,
            "label": "ZZZ01_R1",
            "deployment": deployment,
            "period": {"start": day, "end": day},
        }
    ]
    assert shown["deployments"] == [
        {"deployment": deployment, "code": "ZZZ01-A", "station": "ZZZ01", "surveys": []}
    ]
    assert shown["batches"] == [{"batch": batch, "code": "S26-1002-7f3a", "cards": [card]}]
    assert [row["model"] for row in shown["models"]] == [model]
    assert shown["jobs"] == [
        {"job": job, "name": "Especie", "current_model": None, "comparison_model": None}
    ]


def _put_deployment(files: ModuleFiles) -> str:
    (station,) = files.arrange(Module.FIELD_REGISTER, "station", {"code": "ZZZ01"})
    (deployment,) = files.arrange(
        Module.FIELD_REGISTER, "deployment", {"code": "ZZZ01-A", "station": station}
    )
    return deployment


def _put_card(files: ModuleFiles, deployment: str) -> tuple[str, str]:
    """Arrange a card of one photo, and give the card and the photo's sequence."""
    (sequence,) = files.arrange(Module.MEDIA, "sequence", {})
    (card,) = files.arrange(
        Module.MEDIA,
        "card",
        {"label": "ZZZ01_R1", "period": Interval(START, None), "deployment": deployment},
    )
    files.arrange(
        Module.MEDIA, "card_medium", {"card": card, "sequence": sequence, "timestamp": START}
    )
    return card, sequence


def _put_batch(files: ModuleFiles, sequence: str) -> str:
    (batch,) = files.arrange(Module.ANNOTATION, "batch", {"code": "S26-1002-7f3a"})
    files.arrange(Module.ANNOTATION, "annotation_batch", {"id": batch})
    files.arrange(
        Module.ANNOTATION,
        "batch_membership",
        {"batch": batch, "sequence": sequence, "period": Interval(START, None)},
    )
    return batch


def _put_model(files: ModuleFiles) -> tuple[str, str]:
    """Arrange a detector and the field that it serves, and give the field and the detector."""
    (job,) = files.arrange(
        Module.ANNOTATION,
        "observation_field",
        {
            "name": MultilingualText("Especie", InterfaceLanguage.SPANISH, {}),
            "readers": FieldReaders.EVERY_MEMBER,
        },
    )
    (model,) = files.arrange(
        Module.MODELS,
        "model",
        {
            "name": "An invented detector",
            "version": "v1",
            "model_size": "compact",
            "state": ModelState.REGISTERED,
            "jobs": json.dumps([job]),
            "mapped_value": json.dumps({}),
            "stations_may_have_seen": json.dumps([]),
            "organisation": ORGANISATION,
        },
    )
    files.arrange(Module.MODELS, "detector", {"id": model})
    return job, model
