"""The core reads this computer's key before each call and composes its services with it (D-580).

A founding makes the key while the core runs. Before it, every module but Synchronisation and
membership gets a clock that refuses, so an act answers 503 and no record lacks a key. Once the
key exists, the next act names it. A secure store that has not answered since the start leaves
the key unread, so an act answers with the secure store's refusal until the store answers (D-885).
"""

import uuid
from dataclasses import dataclass
from typing import Final

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import (
    NO_STORE_SIGNED_IN,
    Core,
    CoreThread,
    KernelPorts,
    PartsOf,
    SignedInParts,
)
from pacha.local_api.key_in_force import NO_COMPUTER_KEY
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module, OwnFile
from pacha.shared_kernel.identifiers import ComputerKeyId, OrganisationId, PersonId
from pacha.shared_kernel.services import OUTBOX_FILE, OneFolder, RecordOutbox
from pacha.synchronisation.adapters import ADAPTERS
from pacha.synchronisation.adapters.rclone import RcloneStorageProvider
from pacha.synchronisation.ports import SecretStoreError
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.network_drive import FakeNetworkDrives
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring

_LAUNCH: Final = "a-key-made-by-the-window-at-launch-for-the-key-test"
_HEADERS: Final = {"Authorization": f"Bearer {_LAUNCH}"}
_COORDINATOR: Final = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071c1"))
_ORGANISATION: Final = OrganisationId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071c2"))


def _survey(name: str) -> dict[str, object]:
    survey = {
        "name": name,
        "period": {"start": "2030-01-01", "end": "2030-12-31"},
        "design": "systematicRandom",
        "contributors": [],
    }
    return {"coordinator": str(_COORDINATOR), "survey": survey}


@dataclass
class _SwitchableKey:
    """This computer's key, which the test sets as a founding would, and its secure store."""

    current: ComputerKeyId | None = None
    answers: bool = True

    def key(self) -> ComputerKeyId | None:
        """Give the key that the test set.

        Raises:
            SecretStoreError: When the test made the secure store stop answering.
        """
        if not self.answers:
            message = "the test's secure store does not answer"
            raise SecretStoreError(message)
        return self.current


def _arrange_coordinator(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    module_files.arrange(
        Module.SYNCHRONISATION, "role_grant", grant_row(_COORDINATOR, Role.COORDINATOR)
    )
    module_files.arrange(Module.SYNCHRONISATION, "organisation", {"id": str(_ORGANISATION)})


def _parts_of(keys: _SwitchableKey, folders: OneFolder) -> PartsOf:
    def parts_of(own: OwnFile) -> SignedInParts:
        del own  # The test's parts read no file.
        history = NoRecordFileRead()
        ports = KernelPorts(history, history, folders, FakeClock(), NO_COMPUTER_KEY)
        storage = RcloneStorageProvider(NO_STORE_SIGNED_IN.cloud, (), drives=FakeNetworkDrives())
        return SignedInParts(ports, NO_STORE_SIGNED_IN, keys, storage, ADAPTERS.secret_store())

    return parts_of


def test_an_act_answers_503_before_the_key_exists_and_names_the_key_once_it_does(
    module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    _arrange_coordinator(module_files, monkeypatch)
    keys = _SwitchableKey()
    folders = OneFolder(SHARED_FOLDER)
    parts_of = _parts_of(keys, folders)

    feed = ChangeFeed()
    with (
        CoreThread(lambda: Core.compose(module_files.folder, feed, parts_of)) as core,
        TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
    ):
        before = client.post(
            "/field_register/create_survey", json=_survey("Invented river"), headers=_HEADERS
        )
        keys.current = KEY
        after = client.post(
            "/field_register/create_survey", json=_survey("Invented river"), headers=_HEADERS
        )
        # A secure store that stops answering leaves the services of the key it gave last.
        keys.answers = False
        later = client.post(
            "/field_register/create_survey", json=_survey("Invented lake"), headers=_HEADERS
        )

    with RecordOutbox(module_files.folder / OUTBOX_FILE, folders) as outbox:
        waiting = [(record.type, record.key) for record in outbox.records_for(SHARED_FOLDER)]
    assert before.status_code == 503
    assert before.json() == {"exception": "TrustedTimeUnknown"}
    assert after.status_code == 204
    assert later.status_code == 204
    assert waiting == [("Survey", KEY), ("SurveyForCoordinators", KEY)] * 2


def test_an_act_meets_the_secure_store_refusal_until_a_store_silent_since_the_start_answers(
    module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    _arrange_coordinator(module_files, monkeypatch)
    # This computer founded before the start, and its secure store gives no answer at the start.
    keys = _SwitchableKey(current=KEY, answers=False)
    folders = OneFolder(SHARED_FOLDER)
    parts_of = _parts_of(keys, folders)

    feed = ChangeFeed()
    with (
        CoreThread(lambda: Core.compose(module_files.folder, feed, parts_of)) as core,
        TestClient(create_app(LaunchKey(_LAUNCH), core, feed)) as client,
    ):
        silent = client.post(
            "/field_register/create_survey", json=_survey("Invented river"), headers=_HEADERS
        )
        still_silent = client.post(
            "/field_register/create_survey", json=_survey("Invented river"), headers=_HEADERS
        )
        keys.answers = True
        answered = client.post(
            "/field_register/create_survey", json=_survey("Invented river"), headers=_HEADERS
        )

    with RecordOutbox(module_files.folder / OUTBOX_FILE, folders) as outbox:
        waiting = [(record.type, record.key) for record in outbox.records_for(SHARED_FOLDER)]
    assert (silent.status_code, silent.json()) == (503, {"exception": "SecureStoreUnavailable"})
    assert still_silent.json() == {"exception": "SecureStoreUnavailable"}
    assert answered.status_code == 204
    assert waiting == [("Survey", KEY), ("SurveyForCoordinators", KEY)]
