"""The move of model weights between a computer and the shared folder (S6 of D-1061, D-853).

A registered model's files go up from the computer that holds them and down to every other, a
deletion that counts removes each computer's copy, and the cloud store's copy stays for a
coordinator's PACHA to delete for good (D-895, D-1023). CloudFileView reads the listing that each
move keeps (D-1038).
"""

import sys
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import Role
from pacha.shared_kernel.files import Module, database_digest
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.views import CloudFileView, OwnerFile
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.ports import CloudStoreError
from pacha.synchronisation.weight_files import WeightFiles
from pacha.synchronisation.weights import (
    FILE_DELETED_FOR_GOOD,
    MODEL,
    MODEL_REMOVAL,
    WEIGHTS_DELETION,
)
from tests.support.synchronisation import FakeCloudStore, FakeOrganisationFolders
from tests.support.weights import DETECTOR, EXPERT, PRACTITIONER, Computer, act, computer, grant

_MODELS: Final = "shared/models"
_IN_CLOUD: Final = f"{_MODELS}/{DETECTOR}/detector.onnx"
_WEIGHTS: Final = b"\x08\x07weights of an invented detector"


def _mover(here: Computer, store: FakeCloudStore, local: Path) -> WeightFiles:
    kept = FakeOrganisationFolders(WholeFolder("Drive/PACHA · Bosque Alto"))
    return WeightFiles(here.own, store, kept, local)


def _hold(local: Path, content: bytes = _WEIGHTS) -> Path:
    folder = local / str(DETECTOR)
    folder.mkdir(parents=True)
    (folder / "detector.onnx").write_bytes(content)
    return folder


def _view(data: Path) -> CloudFileView:
    return CloudFileView(OwnerFile.of(data, Module.SYNCHRONISATION))


def test_a_registered_models_weights_go_up_once(tmp_path: Path) -> None:
    store = FakeCloudStore()
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))
        _hold(tmp_path / "models")
        mover = _mover(here, store, tmp_path / "models")

        mover.move()
        first = (dict(store.files), database_digest(here.own.connection))
        mover.move()

        assert store.files == {_IN_CLOUD: _WEIGHTS}
        assert (dict(store.files), database_digest(here.own.connection)) == first


def test_another_computer_receives_the_weights_whole(tmp_path: Path) -> None:
    store = FakeCloudStore(files={_IN_CLOUD: _WEIGHTS})
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))

        _mover(here, store, tmp_path / "models").move()

        received = tmp_path / "models" / str(DETECTOR)
        assert [path.name for path in received.iterdir()] == ["detector.onnx"]
        assert (received / "detector.onnx").read_bytes() == _WEIGHTS
        # The temporary file of the download took the weights file's name, so none is left.
        assert sorted(path.name for path in (tmp_path / "models").iterdir()) == [str(DETECTOR)]


def test_weights_whose_registration_has_not_arrived_stay_where_they_are(tmp_path: Path) -> None:
    store = FakeCloudStore()
    with computer(tmp_path / "data") as here:
        held = _hold(tmp_path / "models")

        _mover(here, store, tmp_path / "models").move()

        assert not store.files
        assert (held / "detector.onnx").read_bytes() == _WEIGHTS


@pytest.mark.parametrize(
    ("deletion", "author", "role"),
    [
        (WEIGHTS_DELETION, EXPERT, Role.EXPERT),
        (MODEL_REMOVAL, PRACTITIONER, Role.ML_PRACTITIONER),
    ],
    ids=["an expert deletes the weights", "a practitioner deletes the model"],
)
def test_a_counted_deletion_removes_the_copy_here_and_moves_no_file(
    tmp_path: Path, deletion: str, author: PersonId, role: Role
) -> None:
    store = FakeCloudStore(files={_IN_CLOUD: _WEIGHTS})
    with computer(tmp_path / "data") as here:
        here.arrive(grant(author, role), act(MODEL, PRACTITIONER, DETECTOR))
        # This computer holds a file that the shared folder lacks and lacks the one it holds, so
        # an upload or a download would show in either place.
        held = tmp_path / "models" / str(DETECTOR)
        held.mkdir(parents=True)
        (held / "settings.json").write_bytes(b"{}")
        here.arrive(act(deletion, author, DETECTOR))

        _mover(here, store, tmp_path / "models").move()

        assert not held.exists()
        # Only a coordinator's PACHA deletes the cloud file, through Models and datasets.
        assert store.files == {_IN_CLOUD: _WEIGHTS}


def test_a_move_replaces_neither_the_shared_folders_file_nor_this_computers(
    tmp_path: Path,
) -> None:
    shared = b"weights that another laptop uploaded first"
    store = FakeCloudStore(files={_IN_CLOUD: shared})
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))
        held = _hold(tmp_path / "models")

        _mover(here, store, tmp_path / "models").move()

        assert store.files == {_IN_CLOUD: shared}
        assert (held / "detector.onnx").read_bytes() == _WEIGHTS


def test_a_file_deleted_for_good_is_not_uploaded_again(tmp_path: Path) -> None:
    store = FakeCloudStore()
    with computer(tmp_path / "data") as here:
        # Models and datasets counted a deletion that this module refused, so the model is
        # registered and gone without being retired here.
        here.arrive(
            act(MODEL, PRACTITIONER, DETECTOR), act(FILE_DELETED_FOR_GOOD, EXPERT, DETECTOR)
        )
        held = _hold(tmp_path / "models")

        _mover(here, store, tmp_path / "models").move()

        assert not store.files
        assert (held / "detector.onnx").read_bytes() == _WEIGHTS


def test_a_file_deleted_for_good_is_not_downloaded(tmp_path: Path) -> None:
    store = FakeCloudStore(files={_IN_CLOUD: _WEIGHTS})
    with computer(tmp_path / "data") as here:
        here.arrive(
            act(MODEL, PRACTITIONER, DETECTOR), act(FILE_DELETED_FOR_GOOD, EXPERT, DETECTOR)
        )

        _mover(here, store, tmp_path / "models").move()

        assert not (tmp_path / "models").exists()
        assert store.files == {_IN_CLOUD: _WEIGHTS}


class _CutReads(FakeCloudStore):
    """A store whose reads stop one byte early, as a download cut short does."""

    def read_file(self, path: str) -> bytes:
        return super().read_file(path)[:-1]


def test_a_download_of_another_size_is_dropped_until_the_next_move(tmp_path: Path) -> None:
    store = _CutReads(files={_IN_CLOUD: _WEIGHTS})
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))
        mover = _mover(here, store, tmp_path / "models")

        mover.move()
        after_first = sorted((tmp_path / "models").rglob("*"))
        mover.move()

        # No part of the cut file lands, so the model's folder is never created.
        assert after_first == []
        assert sorted((tmp_path / "models").rglob("*")) == []


def test_a_download_that_cannot_take_its_name_leaves_no_temporary_file(tmp_path: Path) -> None:
    store = FakeCloudStore(files={_IN_CLOUD: _WEIGHTS})
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))
        # A folder in the place of the weights file makes the rename fail, as a full disk makes
        # the write fail.
        (tmp_path / "models" / str(DETECTOR) / "detector.onnx" / "inner").mkdir(parents=True)

        with pytest.raises(OSError, match=r"detector\.onnx"):
            _mover(here, store, tmp_path / "models").move()

        assert [path.name for path in (tmp_path / "models").iterdir()] == [str(DETECTOR)]


def test_a_computer_of_no_organisation_moves_nothing(tmp_path: Path) -> None:
    store = FakeCloudStore()
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))
        _hold(tmp_path / "models")

        WeightFiles(here.own, store, FakeOrganisationFolders(), tmp_path / "models").move()

        assert not store.files


def test_a_silent_store_stops_the_move_and_the_next_move_continues(tmp_path: Path) -> None:
    store = FakeCloudStore(unreachable=True)
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))
        _hold(tmp_path / "models")
        mover = _mover(here, store, tmp_path / "models")
        with pytest.raises(CloudStoreError):
            mover.move()

        store.unreachable = False
        mover.move()

        assert store.files == {_IN_CLOUD: _WEIGHTS}


@pytest.mark.parametrize(
    "path",
    [
        f"{_MODELS}/notes.txt",
        f"{_MODELS}/not-a-model/detector.onnx",
        f"{_MODELS}/{str(DETECTOR).replace('-', '')}/detector.onnx",
        f"{_MODELS}/{DETECTOR}",
    ],
    ids=[
        "a file beside the folders",
        "a folder of no model",
        "another spelling of the model",
        "a file named as the model",
    ],
)
def test_a_file_outside_a_models_folder_is_neither_moved_nor_listed(
    tmp_path: Path, path: str
) -> None:
    store = FakeCloudStore(files={path: b"x"})
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))

        _mover(here, store, tmp_path / "models").move()

        assert not (tmp_path / "models").exists()
        assert not _view(tmp_path / "data").file_exists(DETECTOR)


@pytest.mark.parametrize(
    "name",
    [
        "../../outside/planted.txt",
        "{outside}",
        "./planted.txt",
        "nested//planted.txt",
        "..\\..\\outside\\planted.txt",
        "C:planted.txt",
    ],
    ids=[
        "a name that climbs out",
        "an absolute name",
        "a part that is a dot",
        "an empty part",
        "backslashes that Windows reads as folders",
        "a colon that Windows reads as a drive",
    ],
)
def test_a_listed_name_that_could_lead_out_of_the_models_folder_lands_nowhere(
    tmp_path: Path, name: str
) -> None:
    outside = tmp_path / "outside" / "planted.txt"
    planted = f"{_MODELS}/{DETECTOR}/{name.format(outside=outside.as_posix())}"
    store = FakeCloudStore(files={planted: b"planted by a member"})
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))

        _mover(here, store, tmp_path / "models").move()

        assert not outside.exists()
        assert not (tmp_path / "models").exists()
        assert not _view(tmp_path / "data").file_exists(DETECTOR)


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows refuses a backslash in the name of a file."
)
def test_a_held_file_that_no_other_computer_could_write_stays_here(tmp_path: Path) -> None:
    store = FakeCloudStore()
    with computer(tmp_path / "data") as here:
        here.arrive(act(MODEL, PRACTITIONER, DETECTOR))
        held = _hold(tmp_path / "models")
        (held / "odd\\name.bin").write_bytes(b"x")
        mover = _mover(here, store, tmp_path / "models")

        mover.move()
        mover.move()

        # The listing leaves such a name out, so an upload would repeat at every move.
        assert store.files == {_IN_CLOUD: _WEIGHTS}


def test_the_view_reads_the_listed_files_until_a_record_says_they_left(tmp_path: Path) -> None:
    second = _IN_CLOUD.replace("detector.onnx", "categories.json")
    store = FakeCloudStore(files={_IN_CLOUD: _WEIGHTS, second: b"{}"})
    with computer(tmp_path / "data") as here:
        here.arrive(grant(EXPERT, Role.EXPERT), act(MODEL, PRACTITIONER, DETECTOR))
        _mover(here, store, tmp_path / "models").move()
        view = _view(tmp_path / "data")
        listed = (view.file_exists(DETECTOR), view.file_size(DETECTOR))

        here.arrive(act(WEIGHTS_DELETION, EXPERT, DETECTOR))
        here.arrive(act(FILE_DELETED_FOR_GOOD, EXPERT, DETECTOR))

        assert listed == (True, len(_WEIGHTS) + 2)
        assert (view.file_exists(DETECTOR), view.file_size(DETECTOR)) == (False, 0)


def test_the_view_finds_no_file_of_a_model_that_was_never_listed(tmp_path: Path) -> None:
    with computer(tmp_path / "data"):
        view = _view(tmp_path / "data")

        assert (view.file_exists(DETECTOR), view.file_size(DETECTOR)) == (False, 0)
