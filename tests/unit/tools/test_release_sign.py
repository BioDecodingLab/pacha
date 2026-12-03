"""Tests of the release job's signing tool, with a key made at test time (C50 of D-1075, D-592).

The tool writes one signed version record for each installer. Each test makes a key pair of its
own, signs invented installers in its own folder and checks the records with the public half
alone, as PACHA does. No key of any kind sits in this file (C22 of D-1066): the private half
exists as text only while a test runs.
"""

import base64
import hashlib
import json
from collections.abc import Mapping
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
)

from pacha.desktop_shell.domain import LARGEST_RECORD, Version, VersionRecord
from pacha.desktop_shell.release_key import ReleaseKey
from tools.release_sign import (
    PRIVATE_HALF_VARIABLE,
    ReleaseSigningError,
    SignedInstaller,
    changelog_notes,
    load_signer,
    main,
    sign_installers,
)

_NOTES = "A person can import a card and follow its download."
_CHANGELOG = f"""# Changes

## 1.1.0

{_NOTES}

## 1.0.0

The first release.
"""
_INSTALLERS = {
    "PACHA-1.1.0-x86_64.AppImage": b"invented appimage",
    "PACHA-1.1.0-x64.exe": b"invented installer",
    "PACHA-1.1.0-arm64.dmg": b"invented disk image",
}


def _private_text(private: Ed25519PrivateKey) -> str:
    """Write the private half as GitHub's secret holds it: a PEM text."""
    pem = private.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    return pem.decode("ascii")


def _public_half(private: Ed25519PrivateKey) -> str:
    der = private.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(der).decode("ascii")


class _Release:
    """The key pair, the invented installers and the folders of one signing."""

    def __init__(self, folder: Path) -> None:
        self.private = Ed25519PrivateKey.generate()
        self.public_half = _public_half(self.private)
        self.installers = folder / "installers"
        self.installers.mkdir()
        for name, content in _INSTALLERS.items():
            (self.installers / name).write_bytes(content)
        self.changelog = folder / "CHANGELOG.md"
        self.changelog.write_text(_CHANGELOG, encoding="utf-8")
        self.out = folder / "signed"

    def paths(self) -> list[Path]:
        """List the installers, in the order of their names."""
        return sorted(self.installers.iterdir())

    def environment(self) -> Mapping[str, str]:
        """Give the environment of the workflow's step: only the private half."""
        return {PRIVATE_HALF_VARIABLE: _private_text(self.private)}

    def arguments(self, *extra: str) -> list[str]:
        """Give the command line of the workflow's step."""
        return [
            "--version",
            "1.1.0",
            "--store-needs",
            "1.0.0",
            "--changelog",
            str(self.changelog),
            "--out",
            str(self.out),
            *extra,
            *(str(path) for path in self.paths()),
        ]

    def sign(self) -> list[SignedInstaller]:
        """Sign every installer as the workflow does, and return what the tool wrote."""
        return sign_installers(
            self.private, Version(1, 1), Version(1), _NOTES, self.paths(), self.out
        )


@pytest.fixture
def made(tmp_path: Path) -> _Release:
    return _Release(tmp_path)


# A record for each installer, signed as the workflow signs it -----------------------------


def test_each_installer_gets_a_record_that_the_public_half_accepts(made: _Release) -> None:
    key = ReleaseKey.from_text(made.public_half)

    signed = made.sign()

    assert [one.package for one in signed] == sorted(_INSTALLERS)
    for one in signed:
        record = VersionRecord.read(one.record_file.read_bytes())
        assert key.signature_holds(record.signed_text(), record.signature)


def test_a_record_names_its_installer_by_name_size_and_sha_256(made: _Release) -> None:
    made.sign()

    content = _INSTALLERS["PACHA-1.1.0-x64.exe"]
    record = VersionRecord.read((made.out / "PACHA-1.1.0-x64.exe.version-record.json").read_bytes())

    assert record.package == "PACHA-1.1.0-x64.exe"
    assert record.size == len(content)
    assert record.digest == hashlib.sha256(content).hexdigest()


def test_a_record_carries_the_version_the_oldest_version_for_the_folder_and_the_notes(
    made: _Release,
) -> None:
    made.sign()

    record = VersionRecord.read(next(made.out.glob("*.json")).read_bytes())

    assert (record.version, record.store_needs) == (Version(1, 1), Version(1, 0))
    assert record.release_notes == _NOTES


def test_a_signature_does_not_pass_for_the_record_of_another_installer(made: _Release) -> None:
    key = ReleaseKey.from_text(made.public_half)
    made.sign()
    exe = VersionRecord.read((made.out / "PACHA-1.1.0-x64.exe.version-record.json").read_bytes())
    dmg = VersionRecord.read((made.out / "PACHA-1.1.0-arm64.dmg.version-record.json").read_bytes())

    swapped = VersionRecord(
        dmg.version,
        dmg.store_needs,
        dmg.release_notes,
        dmg.package,
        dmg.size,
        dmg.digest,
        exe.signature,
    )

    assert not key.signature_holds(swapped.signed_text(), swapped.signature)


def test_an_installer_altered_after_signing_no_longer_has_the_signed_digest(made: _Release) -> None:
    made.sign()
    record = VersionRecord.read((made.out / "PACHA-1.1.0-x64.exe.version-record.json").read_bytes())
    altered = bytearray(_INSTALLERS["PACHA-1.1.0-x64.exe"])
    altered[0] ^= 1

    assert hashlib.sha256(altered).hexdigest() != record.digest


def test_the_tool_writes_nothing_when_one_installer_is_missing(made: _Release) -> None:
    installers = [*made.paths(), made.installers / "PACHA-1.1.0-missing.exe"]

    with pytest.raises(OSError, match="missing"):
        sign_installers(made.private, Version(1, 1), Version(1), _NOTES, installers, made.out)

    assert not made.out.exists() or not list(made.out.iterdir())


def test_the_tool_refuses_a_name_that_a_record_cannot_carry(made: _Release) -> None:
    bad = made.installers / "PACHA 1.1.0.exe"
    bad.write_bytes(b"invented")

    with pytest.raises(ReleaseSigningError, match=r"PACHA 1\.1\.0\.exe"):
        sign_installers(made.private, Version(1, 1), Version(1), _NOTES, [bad], made.out)


def test_the_tool_refuses_notes_that_no_record_can_carry(made: _Release) -> None:
    with pytest.raises(ReleaseSigningError, match="version record"):
        sign_installers(
            made.private,
            Version(1, 1),
            Version(1),
            "x" * (LARGEST_RECORD + 1),
            made.paths(),
            made.out,
        )


# The private half ----------------------------------------------------------------------


def test_the_private_half_must_be_the_key_whose_public_half_the_repository_holds(
    made: _Release,
) -> None:
    other = Ed25519PrivateKey.generate()

    with pytest.raises(ReleaseSigningError, match="does not match"):
        load_signer(_private_text(other), made.public_half)


def test_the_signer_loads_when_the_halves_match(made: _Release) -> None:
    signer = load_signer(_private_text(made.private), made.public_half)

    assert signer.sign(b"text") == made.private.sign(b"text")


@pytest.mark.parametrize(
    ("private_text", "reason"),
    [
        ("", "no private half"),
        ("   \n", "no private half"),
        ("not a key", "private half"),
    ],
    ids=["unset", "blank", "text"],
)
def test_a_secret_that_holds_no_key_is_refused(
    made: _Release, private_text: str, reason: str
) -> None:
    with pytest.raises(ReleaseSigningError, match=reason):
        load_signer(private_text, made.public_half)


def test_a_repository_without_a_public_half_signs_nothing(made: _Release) -> None:
    with pytest.raises(ReleaseSigningError, match="holds no public half"):
        load_signer(_private_text(made.private), "")


# The notes of the release -------------------------------------------------------------------


def test_the_notes_are_the_section_of_the_version() -> None:
    assert changelog_notes(_CHANGELOG, Version(1, 1)) == _NOTES


@pytest.mark.parametrize(
    "heading",
    ["## 1.1.0", "## [1.1.0] - 2026-11-16", "## 1.1", "##   v1.1.0 (the second release)"],
)
def test_a_heading_may_carry_brackets_a_date_or_a_v(heading: str) -> None:
    text = f"# Changes\n\n{heading}\n\nWhat changed.\n\n## 1.0.0\n\nBefore.\n"

    assert changelog_notes(text, Version(1, 1)) == "What changed."


def test_the_last_section_runs_to_the_end_of_the_file() -> None:
    assert changelog_notes(_CHANGELOG, Version(1)) == "The first release."


@pytest.mark.parametrize(
    "text",
    [
        "",
        "# Changes\n",
        "## 1.2.0\n\nOther.\n",
        "## 1.1.0\n\n## 1.0.0\n\nBefore.\n",
        "## 1.1.0-rc.1\n\nNotes of the candidate.\n\n## 1.0.0\n\nBefore.\n",
        "## [1.1.0-rc.1] - 2026-11-10\n\nNotes of the candidate.\n\n## 1.0.0\n\nBefore.\n",
    ],
    ids=[
        "empty",
        "no-section",
        "other-version",
        "empty-section",
        "only-a-candidate",
        "only-a-bracketed-candidate",
    ],
)
def test_a_changelog_without_the_notes_of_the_version_is_refused(text: str) -> None:
    with pytest.raises(ReleaseSigningError, match=r"version 1\.1"):
        changelog_notes(text, Version(1, 1))


def test_the_notes_of_a_candidate_above_the_release_do_not_become_its_notes() -> None:
    candidate = "## 1.1.0-rc.1\n\nNotes of the candidate.\n\n"
    text = _CHANGELOG.replace("## 1.1.0\n", candidate + "## 1.1.0\n")

    assert changelog_notes(text, Version(1, 1)) == _NOTES


# The command line of the workflow ----------------------------------------------------------


def test_the_command_signs_every_installer_and_prints_what_it_wrote(
    made: _Release, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(made.arguments(), made.environment(), made.public_half)

    shown = capsys.readouterr()
    assert status == 0
    assert sorted(path.name for path in made.out.iterdir()) == [
        f"{name}.version-record.json" for name in sorted(_INSTALLERS)
    ]
    for name in _INSTALLERS:
        assert name in shown.out
    assert shown.err == ""


def test_the_command_never_prints_the_private_half(
    made: _Release, capsys: pytest.CaptureFixture[str]
) -> None:
    private = _private_text(made.private)
    body = "".join(private.splitlines()[1:-1])

    main(made.arguments(), made.environment(), made.public_half)
    main(made.arguments(), made.environment(), "")  # Refused: no public half.
    main(made.arguments(), {PRIVATE_HALF_VARIABLE: body}, made.public_half)  # No PEM frame.

    shown = capsys.readouterr()
    assert body not in shown.out + shown.err
    assert body[:20] not in shown.out + shown.err
    assert "BEGIN" not in shown.out + shown.err


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"private": ""}, "no private half"),
        ({"version": "1.1.0-rc.1"}, "1.1.0-rc.1"),
        ({"changelog": "absent.md"}, "absent.md"),
    ],
    ids=["no-secret", "candidate", "no-changelog"],
)
def test_the_command_refuses_and_says_why(
    made: _Release,
    capsys: pytest.CaptureFixture[str],
    changes: Mapping[str, str],
    reason: str,
) -> None:
    arguments = made.arguments()
    environment = dict(made.environment())
    if "private" in changes:
        environment[PRIVATE_HALF_VARIABLE] = changes["private"]
    if "version" in changes:
        arguments[arguments.index("--version") + 1] = changes["version"]
    if "changelog" in changes:
        absent = made.out.parent / changes["changelog"]
        arguments[arguments.index("--changelog") + 1] = str(absent)

    status = main(arguments, environment, made.public_half)

    shown = capsys.readouterr()
    assert status == 1
    assert reason in shown.err
    assert not made.out.exists()


def test_a_command_without_the_public_half_refuses_and_names_the_page_that_sets_it(
    made: _Release, capsys: pytest.CaptureFixture[str]
) -> None:
    status = main(made.arguments(), made.environment(), "")

    assert status == 1
    assert "docs/contributing.md" in capsys.readouterr().err


def test_the_record_of_a_release_in_the_file_is_plain_json(made: _Release) -> None:
    made.sign()

    body = json.loads((made.out / "PACHA-1.1.0-x64.exe.version-record.json").read_text("utf-8"))

    assert body["format"] == 1
    assert body["package"] == "PACHA-1.1.0-x64.exe"
