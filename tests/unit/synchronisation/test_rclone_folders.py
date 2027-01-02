"""The calls that RcloneStore sends to make the organisation's folders, and the folder check.

A control that records its calls stands in for rclone's daemon, so each test reads the exact
command and parameters that the store sends. A real rclone accepts the copy in the integration
tests (D-263, D-357, D-1119).
"""

import uuid
from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from pacha.shared_kernel.identifiers import PersonId, StoragePlaceId
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStorageProvider, RcloneStore
from pacha.synchronisation.ports import CloudStoreError
from tests.support.rclones import listening_at
from tests.support.synchronisation import FakeCloudStore

type Call = tuple[str, dict[str, object]]

EDITORS_CAN_SHARE = "writers-can-share"
DRIVE_METADATA: dict[str, object] = {
    "System": {"mtime": {"ReadOnly": False}, EDITORS_CAN_SHARE: {"ReadOnly": False}}
}


class _RecordingControl(RcloneControl):
    """A control that answers «operations/fsinfo» and a listing as given, and records every call.

    Attributes:
        calls: Each command with its parameters, in order.
        copied_folders: The folders that the source of each «sync/copy» held when it was called.
    """

    def __init__(self, fsinfo: Mapping[str, object], listed: Sequence[object] = ()) -> None:
        super().__init__(listening_at("http://127.0.0.1:1/"))
        self._fsinfo = dict(fsinfo)
        self._listed = list(listed)
        self.calls: list[Call] = []
        self.copied_folders: list[list[str]] = []

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        self.calls.append((command, dict(params)))
        if command == "sync/copy":
            source = Path(str(params["srcFs"]))
            self.copied_folders.append(sorted(path.name for path in source.iterdir()))
        if command == "operations/fsinfo":
            return dict(self._fsinfo)
        return {"list": self._listed} if command == "operations/list" else {}


def test_a_storage_that_lists_writers_can_share_gets_the_folders_through_a_copy_that_sets_it() -> (
    None
):
    control = _RecordingControl({"MetadataInfo": DRIVE_METADATA})

    RcloneStore(control, "pacha-drive:Org").make_folders("Mi unidad/PACHA · Group", ["a", "b"])

    assert [command for command, _ in control.calls] == ["operations/fsinfo", "sync/copy"]
    assert control.calls[0][1] == {"fs": "pacha-drive:Org"}
    copy = control.calls[1][1]
    assert copy["dstFs"] == "pacha-drive:Org/Mi unidad/PACHA · Group"
    assert copy["createEmptySrcDirs"] is True
    assert copy["_config"] == {"Metadata": True, "MetadataSet": {EDITORS_CAN_SHARE: "false"}}
    assert control.copied_folders == [["a", "b"]]


@pytest.mark.parametrize(
    ("remote", "destination"),
    [
        ("pacha-drive:", "pacha-drive:Mi unidad/G"),
        ("pacha-drive:Org", "pacha-drive:Org/Mi unidad/G"),
        ("/store/", "/store/Mi unidad/G"),
        ("/store", "/store/Mi unidad/G"),
    ],
)
def test_the_copy_joins_the_remote_and_the_path_without_a_double_or_missing_separator(
    remote: str, destination: str
) -> None:
    control = _RecordingControl({"MetadataInfo": DRIVE_METADATA})

    RcloneStore(control, remote).make_folders("Mi unidad/G", ["a"])

    assert control.calls[1][1]["dstFs"] == destination


@pytest.mark.parametrize(
    "fsinfo",
    [
        {"MetadataInfo": None},
        {},
        {"MetadataInfo": {"System": {"mtime": {"ReadOnly": False}}}},
        {"MetadataInfo": {"System": {EDITORS_CAN_SHARE: {"ReadOnly": True}}}},
    ],
    ids=["no metadata", "no field", "other metadata only", "read only"],
)
def test_a_storage_that_does_not_let_a_program_set_it_gets_plain_folders(
    fsinfo: Mapping[str, object],
) -> None:
    control = _RecordingControl(fsinfo)

    RcloneStore(control, "/store").make_folders("Mi unidad/G", ["a", "b"])

    assert [command for command, _ in control.calls] == [
        "operations/fsinfo",
        "operations/mkdir",
        "operations/mkdir",
    ]
    assert [params["remote"] for _, params in control.calls[1:]] == [
        "Mi unidad/G/a",
        "Mi unidad/G/b",
    ]
    assert not control.copied_folders


def test_plain_folders_of_a_web_storage_have_no_permissions_of_a_drive_to_close(
    caplog: pytest.LogCaptureFixture,
) -> None:
    control = _RecordingControl({"MetadataInfo": None})

    RcloneStore(control, "pacha-onedrive:Org").make_folders("PACHA · G", ["a"])

    # An attempt to close them fails, and the log tells each failure.
    assert not caplog.records


def test_a_description_in_a_form_rclone_does_not_document_raises() -> None:
    control = _RecordingControl({"MetadataInfo": {"System": {EDITORS_CAN_SHARE: "yes"}}})

    with pytest.raises(CloudStoreError, match="form PACHA does not read"):
        RcloneStore(control, "/store").make_folders("Mi unidad/G", ["a"])

    assert [command for command, _ in control.calls] == ["operations/fsinfo"]


@pytest.mark.parametrize(
    "folder",
    ["Análisis de sangre", {"Name": ["Análisis de sangre"]}],
    ids=["no folder", "a name in another form"],
)
def test_a_listing_in_another_form_fails_without_naming_a_folder_of_hers(folder: object) -> None:
    # PACHA lists the top of a person's own drive to find «PACHA · name» there (UC-44 main.2).
    store = RcloneStore(_RecordingControl({}, [folder]), "pacha-drive:")

    with pytest.raises(CloudStoreError, match="form PACHA does not read") as caught:
        store.list_folders("")

    assert "sangre" not in f"{caught.value} {caught.value.__cause__}"


# -- The check before a removal that waited ------------------------------------------------

PLACE = StoragePlaceId("Mi unidad")
NAME = "Andean Camera Group"
ROOT = f"{PLACE}/PACHA · {NAME}"
FOUNDER = PersonId(uuid.UUID(int=1))
SOMEONE_ELSE = PersonId(uuid.UUID(int=2))


def _founders_files(person: PersonId) -> list[str]:
    return [f"{ROOT}/shared/people/{person}.json", f"{ROOT}/coordinators/people/{person}.json"]


def _holds_only(files: list[str]) -> bool:
    cloud = FakeCloudStore()
    for path in files:
        cloud.write_file(path, b"{}")
    return RcloneStorageProvider(cloud, []).holds_only_files_of(PLACE, NAME, FOUNDER)


@pytest.mark.parametrize(
    "files",
    [
        [],
        _founders_files(FOUNDER)[:1],
        _founders_files(FOUNDER)[1:],
        _founders_files(FOUNDER),
    ],
    ids=["no file", "her shared file", "her contact file", "both of her files"],
)
def test_a_folder_with_no_file_or_only_the_founders_two_files_may_be_removed(
    files: list[str],
) -> None:
    assert _holds_only(files)


@pytest.mark.parametrize(
    "files",
    [
        _founders_files(SOMEONE_ELSE),
        _founders_files(FOUNDER) + _founders_files(SOMEONE_ELSE)[:1],
        [*_founders_files(FOUNDER), f"{ROOT}/shared/records/2030-01-07/a.jsonl"],
        [f"{ROOT}/shared/people/{FOUNDER}.json.bak"],
        [f"{ROOT}/other/people/{FOUNDER}.json"],
    ],
    ids=[
        "another person's files",
        "hers and a file of another person",
        "hers and a record file",
        "a file that only starts like hers",
        "her file in a folder that is neither of the two",
    ],
)
def test_a_folder_with_any_other_file_stays(files: list[str]) -> None:
    assert not _holds_only(files)


def test_a_folder_of_another_name_does_not_count() -> None:
    cloud = FakeCloudStore()
    cloud.write_file(f"{PLACE}/PACHA · Other group/shared/people/{SOMEONE_ELSE}.json", b"{}")

    assert RcloneStorageProvider(cloud, []).holds_only_files_of(PLACE, NAME, FOUNDER)
