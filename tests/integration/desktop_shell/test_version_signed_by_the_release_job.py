"""A version that the release job signed, met by the real folder reader and the real check.

The release job signs each installer's version record with ``tools.release_sign`` (C50 of D-1075).
Each test runs that tool over an invented installer, with a key pair made at test time, and hands
the files to the shell through the real folder reader. PACHA then holds the public half alone and
checks with ``ReleaseKey``, so the tests show what a person meets when the folder holds a version
that the release key signed, that another key signed, that somebody altered, or that carries no
signature (D-592; UC-10 V5, E6).
"""

import base64
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from pacha.desktop_shell.domain import VersionRecord
from pacha.desktop_shell.downloads import Downloads
from pacha.desktop_shell.errors import UpdateSignatureInvalid
from pacha.desktop_shell.ports import ReleaseKeyPort
from pacha.desktop_shell.release_key import NoReleaseKey, ReleaseKey
from pacha.desktop_shell.releases import VERSION_DOWNLOAD, DownloadFailure, Releases
from pacha.shared_kernel.enumerations import TaskKind, TaskState
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.releases import (
    RUNNING,
    FakeCloudStore,
    FakeOutbox,
    FakeReleaseFiles,
    let_the_copies_end,
    real_parts,
)
from tools.release_sign import PRIVATE_HALF_VARIABLE, RECORD_SUFFIX, main

_PACKAGE = "PACHA-1.1.0-x86_64.AppImage"
_INSTALLER = bytes(range(256)) * 8
_CHANGELOG = "## 1.1.0\n\nThe batch screen shows the sequences that wait.\n"


@dataclass
class _Signing:
    """One run of the release job's tool over an invented installer."""

    private: Ed25519PrivateKey = field(default_factory=Ed25519PrivateKey.generate)

    def public_half(self) -> str:
        """Write the public half as the repository holds it."""
        der = self.private.public_key().public_bytes(
            Encoding.DER, PublicFormat.SubjectPublicKeyInfo
        )
        return base64.b64encode(der).decode("ascii")

    def key(self) -> ReleaseKey:
        """Give the check that a PACHA built with this public half holds."""
        return ReleaseKey.from_text(self.public_half())

    def sign(self, folder: Path) -> bytes:
        """Run the tool as the workflow does, and give the record's file."""
        installers = folder / "installers"
        installers.mkdir()
        (installers / _PACKAGE).write_bytes(_INSTALLER)
        (folder / "CHANGELOG.md").write_text(_CHANGELOG, encoding="utf-8")
        pem = self.private.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
        status = main(
            [
                "--version",
                "1.1.0",
                "--changelog",
                str(folder / "CHANGELOG.md"),
                "--out",
                str(folder / "signed"),
                str(installers / _PACKAGE),
            ],
            {PRIVATE_HALF_VARIABLE: pem.decode("ascii")},
            self.public_half(),
        )
        assert status == 0
        return (folder / "signed" / (_PACKAGE + RECORD_SUFFIX)).read_bytes()


class _World:
    """The shell over the real folder reader, with the folder's files in memory."""

    def __init__(self, shell: ShellSetup, updates: Path, key: ReleaseKeyPort) -> None:
        self.shell = shell
        self.updates = updates
        self.files = FakeReleaseFiles(chunk=1024)
        self.parts: Releases = real_parts(self.files, key, shell.work, updates, FakeOutbox())
        shell.use_releases(self.parts)

    def put(self, record: bytes, package: bytes = _INSTALLER) -> None:
        """Drop a record and its installer into the folder of releases."""
        self.files.records.append(record)
        self.files.packages[_PACKAGE] = package

    def listed_downloads(self) -> list[TaskState]:
        """List the states of the downloads that the person's list shows now."""
        return [
            task.state
            for task in self.shell.service.list_background_tasks(self.shell.member)
            if task.kind is TaskKind.DOWNLOAD
        ]

    def download(self) -> None:
        """Start the download as the look does, and wait for its copy to end."""
        self.shell.service.download_new_version(self.shell.member)
        let_the_copies_end(self.parts)
        # The shell delivers a copy's end when it next reads its list of tasks.
        self.listed_downloads()


@contextmanager
def _world(tmp_path: Path, key: ReleaseKeyPort) -> Iterator[_World]:
    (tmp_path / "data").mkdir()
    with shell_in(tmp_path / "data") as shell:
        made = _World(shell, tmp_path / "updates", key)
        yield made
        # A copy that the test left running would write into a folder that the test removes.
        made.parts.downloads.close()


# A version that the release key signed ------------------------------------------------------------


def test_a_version_that_the_release_job_signed_is_offered_with_its_notes(tmp_path: Path) -> None:
    signing = _Signing()
    with _world(tmp_path, signing.key()) as world:
        world.put(signing.sign(tmp_path))

        offer = world.shell.service.get_update_offer(world.shell.member)

        assert (offer.is_latest, offer.new_version, offer.release_notes) == (
            False,
            "1.1",
            "The batch screen shows the sequences that wait.",
        )


def test_a_version_that_the_release_job_signed_downloads_and_arrives_whole(tmp_path: Path) -> None:
    signing = _Signing()
    with _world(tmp_path, signing.key()) as world:
        world.put(signing.sign(tmp_path))

        world.download()

        task = world.shell.task(VERSION_DOWNLOAD)
        assert (task.state, task.failure) == (TaskState.FINISHED, None)
        assert (world.updates / "1.1" / _PACKAGE).read_bytes() == _INSTALLER


# A version that the release key did not sign ---------------------------------------------------


def test_a_version_that_another_key_signed_is_never_offered_or_downloaded(tmp_path: Path) -> None:
    mine, forger = _Signing(), _Signing()
    with _world(tmp_path, mine.key()) as world:
        world.put(forger.sign(tmp_path))

        offer = world.shell.service.get_update_offer(world.shell.member)
        world.shell.service.download_new_version(world.shell.member)

        assert offer.is_latest
        assert world.listed_downloads() == []
        assert not world.files.copies


def test_a_core_built_without_the_public_half_offers_and_downloads_nothing(tmp_path: Path) -> None:
    signing = _Signing()
    with _world(tmp_path, NoReleaseKey()) as world:
        world.put(signing.sign(tmp_path))

        offer = world.shell.service.get_update_offer(world.shell.member)
        world.shell.service.download_new_version(world.shell.member)

        assert offer.is_latest
        assert world.listed_downloads() == []


def test_a_record_that_somebody_altered_after_the_signing_is_never_offered(tmp_path: Path) -> None:
    signing = _Signing()
    with _world(tmp_path, signing.key()) as world:
        body = json.loads(signing.sign(tmp_path))
        body["release_notes"] = "Notes that somebody rewrote."
        world.put(json.dumps(body).encode("utf-8"))

        offer = world.shell.service.get_update_offer(world.shell.member)

        assert offer.is_latest


@pytest.mark.parametrize("how", ["removed", "empty"])
def test_a_record_without_a_signature_is_never_offered(tmp_path: Path, how: str) -> None:
    signing = _Signing()
    with _world(tmp_path, signing.key()) as world:
        body = json.loads(signing.sign(tmp_path))
        if how == "removed":
            del body["signature"]
        else:
            body["signature"] = ""
        world.put(json.dumps(body).encode("utf-8"))

        offer = world.shell.service.get_update_offer(world.shell.member)

        assert offer.is_latest


def test_a_record_that_another_key_signed_next_to_the_signed_one_blocks_nothing(
    tmp_path: Path,
) -> None:
    signing = _Signing()
    with _world(tmp_path, signing.key()) as world:
        (tmp_path / "forged").mkdir()
        world.put(_Signing().sign(tmp_path / "forged"))
        world.put(signing.sign(tmp_path))

        offer = world.shell.service.get_update_offer(world.shell.member)

        assert offer.new_version == "1.1"


# A package that is not the signed one ------------------------------------------------------------


def test_an_installer_altered_after_the_signing_fails_the_download_with_its_reason(
    tmp_path: Path,
) -> None:
    signing = _Signing()
    altered = bytearray(_INSTALLER)
    altered[0] ^= 1
    with _world(tmp_path, signing.key()) as world:
        world.put(signing.sign(tmp_path), package=bytes(altered))

        world.download()

        task = world.shell.task(VERSION_DOWNLOAD)
        assert (task.state, task.failure) == (
            TaskState.FAILED,
            DownloadFailure.SIGNATURE_INVALID.value,
        )
        assert not (world.updates / "1.1" / _PACKAGE).exists()


# The call that the cloud store hands a record ---------------------------------------------------


def test_the_call_refuses_an_offer_that_another_key_signed_and_lists_nothing(
    tmp_path: Path,
) -> None:
    mine, forger = _Signing(), _Signing()
    (tmp_path / "data").mkdir()
    with shell_in(tmp_path / "data") as shell:
        cloud = FakeCloudStore()
        cloud.offer = VersionRecord.read(forger.sign(tmp_path))
        shell.use_releases(Releases(cloud, mine.key(), FakeOutbox(), RUNNING, Downloads()))

        with pytest.raises(UpdateSignatureInvalid, match=r"version 1\.1"):
            shell.service.download_new_version(shell.member)

        assert not cloud.handed
        assert shell.service.list_background_tasks(shell.member) == []
