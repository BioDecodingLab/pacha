"""The composed core refuses a stale change, also after it composed its services again (CE-5).

A coordinator changes an object, and another coordinator changes the same object after her. Then
this computer gets another key, so the core composes its services again with that key (D-580). Her
next change must still be refused, because she never saw what the other coordinator did. The two
persons work on one computer here, which stands in for a record that arrived.
"""

import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Final

import keyring
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from httpx2 import Response

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import (
    NO_STORE_SIGNED_IN,
    Core,
    CoreThread,
    KernelPorts,
    SignedInParts,
)
from pacha.local_api.key_in_force import NO_COMPUTER_KEY
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import (
    InterfaceLanguage,
    ModelState,
    PersonStatus,
    Role,
    SamplingDesign,
)
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.services import OneFolder
from pacha.synchronisation.adapters import ADAPTERS
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from tests.contract_bindings.field_register.surveys import changes
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import FakeClock
from tests.support.field_update_contract import change, text
from tests.support.fields import draft, value_row
from tests.support.module_files import ModuleFiles
from tests.support.network_drive import FakeNetworkDrives
from tests.support.people import grant_of, no_changes
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-stale-changes"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_LENA: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071d1"))
_GRETA: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071d2"))
_NUNO: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071d3"))
_ORGANISATION: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071c2"
_SURVEY: Final = "Invented river"


@dataclass
class _Key:
    """This computer's key, which the test replaces while the core runs."""

    current: ComputerKeyId = KEY

    def key(self) -> ComputerKeyId:
        return self.current


@dataclass(frozen=True)
class _Desk:
    """The running core on the computer that both coordinators use."""

    client: TestClient
    key: _Key

    def ask(self, address: str, **body: object) -> Response:
        return self.client.post(address, json=body, headers=_HEADERS)

    def act(self, address: str, **body: object) -> None:
        response = self.ask(address, **body)
        assert response.status_code == 204, response.text


type _Change = Callable[[PersonId], Response]
"""A change of one object by a person, with the answer of the local API."""


@pytest.fixture(name="detector")
def _detector(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> str:
    """Arrange two coordinators with a key each, Nuno and a detector, and give the detector."""
    secure_store = InMemoryKeyring()
    monkeypatch.setattr(keyring, "get_keyring", lambda: secure_store)
    organisation = {"id": _ORGANISATION, "name": "Invented Ridge Group"}
    module_files.arrange(Module.SYNCHRONISATION, "organisation", organisation)
    for person in (_LENA, _GRETA, _NUNO):
        active = {
            "id": person,
            "status": PersonStatus.ACTIVE,
            "organisation": _ORGANISATION,
            "language": InterfaceLanguage.ENGLISH,
            "specialties": json.dumps([]),
        }
        module_files.arrange(Module.SYNCHRONISATION, "person", active)
    for person in (_LENA, _GRETA):
        grants = [grant_row(person, role) for role in (Role.COORDINATOR, Role.EXPERT)]
        module_files.arrange(Module.SYNCHRONISATION, "role_grant", *grants)
        key = ADAPTERS.secret_store().keep_private_key(Ed25519PrivateKey.generate())
        module_files.arrange(
            Module.SYNCHRONISATION, "computer_key", {"person": person, "computer_key": key}
        )
    (detector,) = module_files.arrange(
        Module.MODELS,
        "model",
        {
            "name": "Invented detector",
            "version": "v1",
            "model_size": "compact",
            "state": ModelState.REGISTERED,
            "jobs": json.dumps([]),
            "mapped_value": json.dumps({}),
            "stations_may_have_seen": json.dumps([]),
            "organisation": _ORGANISATION,
        },
    )
    module_files.arrange(Module.MODELS, "detector", {"id": detector})
    return str(detector)


@contextmanager
def _desk(module_files: ModuleFiles) -> Iterator[_Desk]:
    key = _Key()

    def parts_of(own: OwnFile) -> SignedInParts:
        del own  # The test's parts read no file.
        history = NoRecordFileRead()
        folders = OneFolder(SHARED_FOLDER)
        ports = KernelPorts(history, history, folders, FakeClock(), NO_COMPUTER_KEY)
        storage = RcloneStorageProvider(NO_STORE_SIGNED_IN.cloud, (), drives=FakeNetworkDrives())
        return SignedInParts(ports, NO_STORE_SIGNED_IN, key, storage, ADAPTERS.secret_store())

    feed = ChangeFeed()
    with (
        CoreThread(lambda: Core.compose(module_files.folder, feed, parts_of)) as core,
        TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
    ):
        yield _Desk(client, key)


def _of_a_survey(desk: _Desk, detector: str) -> _Change:
    del detector
    survey = {
        "name": _SURVEY,
        "period": {"start": "2030-01-01", "end": "2030-12-31"},
        "design": "systematicRandom",
        "contributors": [],
    }
    desk.act("/field_register/create_survey", coordinator=str(_LENA), survey=survey)
    found = desk.ask("/field_register/get_survey_by_name", coordinator=str(_LENA), name=_SURVEY)
    opportunistic = changes(design=SamplingDesign.OPPORTUNISTIC).model_dump(mode="json")
    return lambda person: desk.ask(
        "/field_register/update_survey",
        member=str(person),
        survey=found.json()["survey"],
        changes=opportunistic,
        warning_confirmed=True,
    )


def _of_a_person(desk: _Desk, detector: str) -> _Change:
    del detector

    # Lena grants one role and Greta another, so each act changes what the other saw.
    roles = {_LENA: Role.ANNOTATOR, _GRETA: Role.ML_PRACTITIONER}

    def grant(person: PersonId) -> Response:
        given = {**no_changes(), "roles_to_grant": (grant_of(roles[person]),)}
        return desk.ask(
            "/synchronisation/update_person",
            coordinator=str(person),
            person=str(_NUNO),
            changes=PersonChanges.model_validate(given).model_dump(mode="json"),
        )

    return grant


def _of_a_field(desk: _Desk, detector: str) -> _Change:
    del detector
    field = draft("Altura", values=(value_row("Uno"),)).model_dump(mode="json")
    desk.act("/annotation/create_observation_field", member=str(_LENA), field=field)
    fields = desk.ask("/annotation/list_observation_fields", member=str(_LENA)).json()
    (made,) = [each["field"] for each in fields if each["name"] == "Altura"]
    names = {_LENA: "La altura del pasto", _GRETA: "La altura de la hierba"}
    return lambda person: desk.ask(
        "/annotation/update_observation_field",
        member=str(person),
        field=made,
        changes=change(texts=(text("description", names[person]),)).model_dump(mode="json"),
    )


def _of_a_threshold(desk: _Desk, detector: str) -> _Change:
    values = {_LENA: 0.3, _GRETA: 0.4}
    return lambda person: desk.ask(
        "/models/set_detection_threshold",
        expert=str(person),
        detector=detector,
        detection_threshold=values[person],
    )


@pytest.mark.parametrize(
    ("change_of", "refusal"),
    [
        (_of_a_survey, "SurveyEditedMeanwhile"),
        (_of_a_person, "PersonChangedMeanwhile"),
        (_of_a_field, "FieldChangedMeanwhile"),
        (_of_a_threshold, "DetectionThresholdChanged"),
    ],
    ids=["survey", "person", "field", "threshold"],
)
def test_a_stale_change_is_refused_although_the_computer_got_another_key_meanwhile(
    module_files: ModuleFiles,
    detector: str,
    change_of: Callable[[_Desk, str], _Change],
    refusal: str,
) -> None:
    with _desk(module_files) as desk:
        make = change_of(desk, detector)
        hers, theirs = make(_LENA), make(_GRETA)
        desk.key.current = ComputerKeyId("b" * 64)

        again = make(_LENA)

    assert (hers.status_code, theirs.status_code) == (204, 204), (hers.text, theirs.text)
    assert (again.status_code, again.json()) == (409, {"exception": refusal})
