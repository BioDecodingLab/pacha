"""The throwaway key of the update test: a pair that signs and checks, and nothing else."""

import base64
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pacha.desktop_shell.release_key import ReleaseKey
from tools.update_test_key import PUBLIC_HALF_FILE, SEED_FILE, main, make_key


def test_the_public_half_checks_what_the_private_half_signs(tmp_path: Path) -> None:
    make_key(tmp_path)

    private = Ed25519PrivateKey.from_private_bytes(
        bytes.fromhex((tmp_path / SEED_FILE).read_text(encoding="ascii"))
    )
    key = ReleaseKey.from_text((tmp_path / PUBLIC_HALF_FILE).read_text(encoding="ascii"))
    assert key.signature_holds(b"a text", private.sign(b"a text"))
    assert not key.signature_holds(b"another text", private.sign(b"a text"))


def test_each_run_makes_a_new_key(tmp_path: Path) -> None:
    make_key(tmp_path / "first")
    make_key(tmp_path / "second")

    halves = {
        (tmp_path / name / PUBLIC_HALF_FILE).read_text(encoding="ascii")
        for name in ("first", "second")
    }
    assert len(halves) == 2


def test_the_public_half_is_the_text_that_the_window_hands_the_core(tmp_path: Path) -> None:
    make_key(tmp_path)

    text = (tmp_path / PUBLIC_HALF_FILE).read_text(encoding="ascii")

    # One line without a line end, since the window trims what it reads and the core ignores
    # spaces in any case (C50 of D-1075).
    assert text == text.strip()
    assert len(base64.b64decode(text, validate=True)) == 44


def test_the_tool_makes_the_folder_that_it_is_given(tmp_path: Path) -> None:
    assert main([str(tmp_path / "new" / "folder")]) == 0
    assert (tmp_path / "new" / "folder" / SEED_FILE).is_file()


@pytest.mark.parametrize("arguments", [[], ["one", "two"]])
def test_the_tool_answers_2_unless_it_gets_one_folder(
    arguments: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(arguments) == 2
    assert "usage" in capsys.readouterr().err
