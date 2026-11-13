"""Tests of the list of paths that never enter the repository (C22 and C23 of D-1066)."""

from pathlib import Path, PurePosixPath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tools.forbidden_paths import (
    MAX_FILE_BYTES,
    MAX_FIXTURE_BYTES,
    Kind,
    Refusal,
    judge,
    kind_of,
    main,
)


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("keys/release.pem", Kind.CREDENTIAL),
        ("config/.env", Kind.CREDENTIAL),
        ("config/.env.local", Kind.CREDENTIAL),
        ("rclone.conf", Kind.CREDENTIAL),
        ("figma_token", Kind.CREDENTIAL),
        ("data/annotation.sqlite", Kind.DATABASE),
        ("data/annotation.sqlite-wal", Kind.DATABASE),
        ("models/detector.ONNX", Kind.WEIGHTS),
        ("cards/ST03_R1/IMG_0001.JPG", Kind.MEDIA),
        ("cards/ST03_R1/clip.MP4", Kind.MEDIA),
        ("matrix.xlsx", Kind.SPREADSHEET),
        ("report.docx", Kind.DOCUMENT),
        ("docs/assets/pacha-mark.png", None),
        ("src/pacha/media/__init__.py", None),
    ],
)
def test_each_rule_catches_its_kind_whatever_the_case(path: str, kind: Kind | None) -> None:
    assert kind_of(PurePosixPath(path)) is kind


def test_the_private_folder_never_enters() -> None:
    refusal = judge(PurePosixPath("tests/fixtures/private_data/notes.txt"), 10)

    assert refusal is not None
    assert "private folder" in refusal.reason


def test_a_small_invented_photo_may_enter_as_a_fixture() -> None:
    assert judge(PurePosixPath("tests/fixtures/media/tiny.jpg"), 2_000) is None


def test_a_fixture_photo_the_size_of_a_camera_photo_is_refused() -> None:
    refusal = judge(PurePosixPath("tests/fixtures/media/big.jpg"), MAX_FIXTURE_BYTES + 1)

    assert refusal is not None
    assert "fixture" in refusal.reason


def test_a_photo_outside_the_fixtures_is_refused() -> None:
    refusal = judge(PurePosixPath("docs/assets/photo.jpg"), 2_000)

    assert refusal == Refusal(PurePosixPath("docs/assets/photo.jpg"), Kind.MEDIA.value)


def test_a_key_is_refused_even_among_the_fixtures() -> None:
    refusal = judge(PurePosixPath("tests/fixtures/keys/computer.pem"), 100)

    assert refusal is not None
    assert refusal.reason == Kind.CREDENTIAL.value


def test_any_file_over_the_size_limit_is_refused() -> None:
    refusal = judge(PurePosixPath("uv.lock"), MAX_FILE_BYTES + 1)

    assert refusal is not None
    assert refusal.describe().startswith("uv.lock: refused (C22 of D-1066), a file of")


_NAMES = st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789_-", min_size=1, max_size=12)


@given(
    name=_NAMES,
    suffix=st.sampled_from(["jpg", "heic", "mp4", "xlsx"]),
    size=st.integers(0, MAX_FIXTURE_BYTES),
)
def test_a_small_medium_passes_under_the_fixtures_only(name: str, suffix: str, size: int) -> None:
    file = f"{name}.{suffix}"

    assert judge(PurePosixPath("tests/fixtures/media") / file, size) is None
    assert judge(PurePosixPath("src/pacha/media") / file, size) is not None


def test_main_lists_each_refused_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    Path("notes.md").write_text("fine\n", encoding="utf-8")
    Path("weights.pt").write_bytes(b"\x00")

    assert main(["notes.md"]) == 0
    assert main(["notes.md", "weights.pt"]) == 1
    assert capsys.readouterr().out.splitlines() == [
        f"weights.pt: refused (C22 of D-1066), {Kind.WEIGHTS.value}"
    ]
