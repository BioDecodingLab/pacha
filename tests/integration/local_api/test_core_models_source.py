"""Service tests of a model's import through the composed core and the local API (UC-28).

The core gives Models and datasets its real model source: it downloads an invented public model
from a local server, or copies a file that a person gives, and keeps the weights in a folder
named by the model's identifier. The free room comes from the disk of the data folder, which
the tests set, since a real disk changes while other tests write. Every model and file here is
invented (D-1082), and no test reaches the network (D-1119).
"""

import dataclasses
import shutil
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Final, NamedTuple

import keyring
import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from pacha.local_api import models_parts
from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import Core, CoreThread, KernelPorts
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.no_record_file_read import NoRecordFileRead
from pacha.models.adapters import ADAPTERS
from pacha.models.downloads import Download, RequestsTransport
from pacha.models.local_models import INCOMING_FOLDER, MODELS_FOLDER
from pacha.models.model_source import ModelSource
from pacha.shared_kernel.dtos import CategoryMapping, ModelImportDeclaration, ModelToImport
from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OneFolder
from tests.support.annotation import KEY, SHARED_FOLDER
from tests.support.clock import FakeClock
from tests.support.model_files import (
    SOURCE,
    ModelServer,
    detector_bytes,
    detector_file,
    model_server,
    public_line,
)
from tests.support.models import ANIMAL, PERSON, PRACTITIONER, declaration
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring

THE_KEY: Final = "a-key-made-by-the-window-at-launch-for-the-model-source"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
ORGANISATION: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f60f0b0"
MAPPING: Final = frozenset(
    {
        CategoryMapping(model_category="animal", mapped_value=ANIMAL),
        CategoryMapping(model_category="person", mapped_value=PERSON),
    }
)
# The tiny detector padded to about three megabytes, so that the room's boundary falls on whole
# megabytes. The core opens the bytes that arrive, so they must form a model.
CONTENT: Final = detector_bytes(3_000_064)
PATH: Final = "tiny.onnx"
# Bytes of a PyTorch checkpoint, which the table of one invented line vets by digest and which
# ONNX Runtime does not open.
CHECKPOINT: Final = b"PK\x03\x04 the weights of a checkpoint"
CHECKPOINT_PATH: Final = "checkpoint.onnx"
CHECKPOINT_NAME: Final = "Checkpoint Detector"
READ: Final = 65_536
"""The bytes that one read of a download takes."""


class _Usage(NamedTuple):
    total: int
    used: int
    free: int


@dataclass
class Imports:
    """The local API of a composed core over an invented public source.

    Attributes:
        client: The local API's test client.
        server: The invented public source.
        files: The data folder's module files.
        free: Sets the free room that the disk of the data folder reports, in bytes.
    """

    client: TestClient
    server: ModelServer
    files: ModuleFiles
    free: Callable[[int], None]

    def call(self, address: str, **body: object) -> Response:
        """Send one call as the ML practitioner."""
        sent = {"ml_practitioner": str(PRACTITIONER), **body}
        return self.client.post(f"/models/{address}", json=sent, headers=HEADERS)

    def import_(self, declared: ModelImportDeclaration) -> Response:
        """Import a model as the ML practitioner."""
        return self.call(
            "import_external_model",
            declaration=declared.model_dump(mode="json"),
            warning_confirmed=False,
        )

    def outcome_of(self, declared: ModelImportDeclaration) -> Response:
        """Ask how the last download of the declared model ended."""
        return self.call(
            "get_download_outcome", model_to_import=declared.model_to_import.model_dump(mode="json")
        )

    def folders(self) -> list[Path]:
        """List the folders that hold a model's weights, apart from the hidden one."""
        root = self.files.folder / MODELS_FOLDER
        return sorted(path for path in root.glob("*-*") if path.is_dir())

    def registered(self) -> list[str]:
        """List the models whose record Models' own file holds."""
        with closing(open_file(self.files.path(Module.MODELS))) as models:
            return [str(row[0]) for row in models.execute("SELECT model FROM model_record")]


@pytest.fixture
def imports(module_files: ModuleFiles, monkeypatch: pytest.MonkeyPatch) -> Iterator[Imports]:
    # The core reads this computer's secure store, which no test may touch (C12 of D-1066).
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    module_files.arrange(Module.SYNCHRONISATION, "organisation", {"id": ORGANISATION})
    module_files.arrange(
        Module.SYNCHRONISATION, "role_grant", grant_row(PRACTITIONER, Role.ML_PRACTITIONER)
    )
    history = NoRecordFileRead()
    ports = KernelPorts(history, history, OneFolder(SHARED_FOLDER), FakeClock(), KEY)
    feed = ChangeFeed()
    with model_server() as server:
        server.files[PATH] = CONTENT
        server.files[CHECKPOINT_PATH] = CHECKPOINT
        line = public_line(CONTENT, server.address(PATH))
        checkpoint = public_line(CHECKPOINT, server.address(CHECKPOINT_PATH), name=CHECKPOINT_NAME)
        download = Download(RequestsTransport(), (), _no_wait)
        # The core reaches the invented source in place of the table of the release.
        local = dataclasses.replace(
            ADAPTERS,
            source=lambda root: ModelSource(root, table=(line, checkpoint), download=download),
        )
        monkeypatch.setattr(models_parts, "MODELS_ADAPTERS", local)

        def free(room: int) -> None:
            # A real disk's room changes while other tests write, so the test sets the figure.
            monkeypatch.setattr(shutil, "disk_usage", lambda _folder: _Usage(10**13, 0, room))

        free(10**12)
        with (
            CoreThread(lambda: Core.open(module_files.folder, ports, feed)) as running,
            TestClient(create_app(LaunchKey(THE_KEY), running, feed)) as client,
        ):
            yield Imports(client, server, module_files, free)


def _no_wait(seconds: float) -> None:
    del seconds  # A retry in a test costs no time.


def _public(imports: Imports) -> ModelImportDeclaration:
    line = public_line(CONTENT, imports.server.address(PATH))
    return declaration(
        line.name, version=line.version, size=line.size, mapping=MAPPING, public_source=SOURCE
    )


def _given(file: Path) -> ModelImportDeclaration:
    return declaration(
        "Own Detector",
        version="v1",
        size="compact",
        mapping=MAPPING,
        public_source=None,
        weights_file=str(file),
    )


def test_a_public_detector_downloads_registers_and_keeps_its_weights_in_a_folder_of_its_own(
    imports: Imports,
) -> None:
    reply = imports.import_(_public(imports))

    (folder,) = imports.folders()
    assert reply.status_code == 204
    assert imports.registered() == [folder.name]
    assert (folder / "tiny-detector.onnx").read_bytes() == CONTENT
    assert (folder / "model.json").is_file()


@pytest.mark.parametrize(
    ("free", "status"),
    [
        (len(CONTENT) - 1_000_000, 409),
        (len(CONTENT) - 1, 409),
        (len(CONTENT), 204),
        (len(CONTENT) + 1, 204),
    ],
    ids=["a megabyte under", "a byte under", "as much", "a byte over"],
)
def test_the_weights_need_at_least_as_much_room_as_they_weigh(
    imports: Imports, free: int, status: int
) -> None:
    imports.free(free)

    reply = imports.import_(_public(imports))

    assert reply.status_code == status
    assert len(imports.folders()) == (1 if status == 204 else 0)


def test_a_refused_room_names_its_exception_and_downloads_nothing(imports: Imports) -> None:
    imports.free(len(CONTENT) - 1_000_000)

    reply = imports.import_(_public(imports))

    assert (reply.status_code, reply.json()) == (409, {"exception": "NoRoomForModelWeights"})
    assert imports.server.ranges == []
    assert not (imports.files.folder / MODELS_FOLDER).exists()


def test_the_room_for_the_weights_gives_their_size_and_the_free_room_of_the_data_folder(
    imports: Imports,
) -> None:
    imports.free(150_000_000)

    reply = imports.call(
        "get_weights_room", model_to_import=_public(imports).model_to_import.model_dump(mode="json")
    )

    assert reply.json() == {"weights_size": len(CONTENT) / 1_000_000, "free_room": 150.0}


def test_a_download_that_fails_registers_nothing_answers_503_and_reports_what_arrived(
    imports: Imports,
) -> None:
    imports.server.cuts, imports.server.cut_after = 10, 100_000
    declared = _public(imports)

    reply = imports.import_(declared)
    outcome = imports.outcome_of(declared)

    assert (reply.status_code, reply.json()) == (503, {"exception": "ModelSourceUnavailable"})
    assert imports.registered() == []
    assert imports.folders() == []
    assert outcome.status_code == 200
    assert outcome.json() == {
        "download_fault": "DownloadFailed",
        "received": float(READ),
        "expected": float(len(CONTENT)),
    }


def test_a_file_that_arrives_damaged_registers_nothing_and_says_so(imports: Imports) -> None:
    imports.server.files[PATH] = CONTENT[:-1] + b"\x00"
    declared = _public(imports)

    reply = imports.import_(declared)

    assert (reply.status_code, reply.json()) == (503, {"exception": "ModelSourceUnavailable"})
    assert imports.outcome_of(declared).json()["download_fault"] == "FileDamaged"
    assert imports.registered() == []


def test_a_second_import_after_a_failure_continues_registers_and_clears_the_report(
    imports: Imports,
) -> None:
    imports.server.cuts, imports.server.cut_after = 10, 100_000
    declared = _public(imports)
    assert imports.import_(declared).status_code == 503
    imports.server.cuts = 0

    reply = imports.import_(declared)

    assert reply.status_code == 204
    assert len(imports.folders()) == 1
    assert imports.outcome_of(declared).status_code == 404


def test_a_model_registered_twice_downloads_nothing_the_second_time(imports: Imports) -> None:
    declared = _public(imports)
    assert imports.import_(declared).status_code == 204
    imports.server.ranges.clear()

    reply = imports.import_(declared)

    assert (reply.status_code, reply.json()) == (409, {"exception": "ModelAlreadyRegistered"})
    assert imports.server.ranges == []
    assert len(imports.folders()) == 1


def test_a_file_that_a_person_gives_is_copied_into_a_folder_of_its_own(
    imports: Imports, tmp_path: Path
) -> None:
    file = detector_file(tmp_path / "given.onnx")

    reply = imports.import_(_given(file))

    (folder,) = imports.folders()
    assert reply.status_code == 204
    assert imports.registered() == [folder.name]
    assert (folder / "given.onnx").read_bytes() == file.read_bytes()


def test_a_file_that_is_no_model_answers_not_runnable_and_stores_nothing(
    imports: Imports, tmp_path: Path
) -> None:
    file = tmp_path / "fotos_de_una_temporada.zip"
    file.write_bytes(b"PK\x03\x04 photos of a season")

    reply = imports.import_(_given(file))

    assert (reply.status_code, reply.json()) == (409, {"exception": "ModelNotRunnable"})
    assert imports.folders() == []
    assert imports.registered() == []


def test_bytes_that_match_their_line_but_form_no_model_answer_not_runnable_and_store_nothing(
    imports: Imports,
) -> None:
    declared = declaration(
        CHECKPOINT_NAME, version="v1", size="compact", mapping=MAPPING, public_source=SOURCE
    )

    reply = imports.import_(declared)

    assert (reply.status_code, reply.json()) == (409, {"exception": "ModelNotRunnable"})
    assert imports.server.ranges != []
    assert imports.folders() == []
    assert imports.registered() == []
    assert not list((imports.files.folder / MODELS_FOLDER / INCOMING_FOLDER).iterdir())


def test_a_second_import_of_a_line_whose_bytes_formed_no_model_downloads_nothing(
    imports: Imports,
) -> None:
    declared = declaration(
        CHECKPOINT_NAME, version="v1", size="compact", mapping=MAPPING, public_source=SOURCE
    )
    assert imports.import_(declared).status_code == 409
    imports.server.ranges.clear()

    again = imports.import_(declared)

    assert (again.status_code, again.json()) == (409, {"exception": "ModelNotRunnable"})
    assert imports.server.ranges == []


def test_a_line_whose_bytes_formed_no_model_leaves_the_other_public_models_importable(
    imports: Imports,
) -> None:
    checkpoint = declaration(
        CHECKPOINT_NAME, version="v1", size="compact", mapping=MAPPING, public_source=SOURCE
    )
    assert imports.import_(checkpoint).status_code == 409

    reply = imports.import_(_public(imports))

    assert reply.status_code == 204
    assert len(imports.folders()) == 1


def test_a_public_model_that_is_not_in_the_table_is_not_runnable_and_asks_the_source_for_nothing(
    imports: Imports,
) -> None:
    declared = declaration(
        "Unknown Detector", version="v1", size="compact", mapping=MAPPING, public_source=SOURCE
    )

    reply = imports.import_(declared)

    assert (reply.status_code, reply.json()) == (409, {"exception": "ModelNotRunnable"})
    assert imports.server.ranges == []


def test_a_choice_of_both_a_source_and_a_file_is_an_input_that_breaks_a_rule(
    imports: Imports,
) -> None:
    both = ModelToImport(
        public_source=SOURCE,
        weights_file="/somewhere/given.onnx",
        model_name="Tiny Detector",
        model_version="v1",
        model_size="compact",
    )

    reply = imports.call("get_weights_room", model_to_import=both.model_dump(mode="json"))

    assert reply.status_code == 422
