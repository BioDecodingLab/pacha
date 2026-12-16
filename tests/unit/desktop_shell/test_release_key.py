"""PACHA's check of a version's signature, with a key made at test time (C50 of D-1075, D-592).

Each test makes its own key pair, so no key of any kind sits in the repository (C22 of D-1066).
The faults are the four that a shared folder can show: a signature from another key, one altered
byte, no signature at all, and a signature made over another kind of file.
"""

import base64
import logging

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.rsa import generate_private_key
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from hypothesis import given
from hypothesis import strategies as st

from pacha.desktop_shell import release_key
from pacha.desktop_shell.errors import UnreadableReleaseKeyError
from pacha.desktop_shell.release_key import (
    PUBLIC_HALF_VARIABLE,
    NoReleaseKey,
    ReleaseKey,
    packed_release_key,
    release_public_half,
)

_TEXT = b"pacha-version-record\n" + b'{"version":"1.1"}'


def _public_half_of(private: Ed25519PrivateKey) -> str:
    """Write the public half as the repository holds it: the base64 text of its DER form."""
    der = private.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(der).decode("ascii")


@pytest.fixture
def private() -> Ed25519PrivateKey:
    """The release key's private half, which only the test holds."""
    return Ed25519PrivateKey.generate()


@pytest.fixture
def key(private: Ed25519PrivateKey) -> ReleaseKey:
    """The check that PACHA holds: the public half alone."""
    return ReleaseKey.from_text(_public_half_of(private))


# The four faults of a signature -------------------------------------------------------------


def test_a_signature_that_the_release_key_made_holds(
    private: Ed25519PrivateKey, key: ReleaseKey
) -> None:
    assert key.signature_holds(_TEXT, private.sign(_TEXT))


def test_a_signature_that_another_key_made_is_refused(key: ReleaseKey) -> None:
    other = Ed25519PrivateKey.generate()

    assert not key.signature_holds(_TEXT, other.sign(_TEXT))


def test_one_altered_byte_of_the_text_is_refused(
    private: Ed25519PrivateKey, key: ReleaseKey
) -> None:
    signature = private.sign(_TEXT)
    altered = _TEXT[:-1] + bytes([_TEXT[-1] ^ 1])

    assert not key.signature_holds(altered, signature)


def test_one_altered_byte_of_the_signature_is_refused(
    private: Ed25519PrivateKey, key: ReleaseKey
) -> None:
    signature = private.sign(_TEXT)
    altered = bytes([signature[0] ^ 1]) + signature[1:]

    assert not key.signature_holds(_TEXT, altered)


@pytest.mark.parametrize(
    "missing",
    [b"", b"\x00", bytes(63), bytes(65)],
    ids=["empty", "one-byte", "one-byte-short", "one-byte-long"],
)
def test_a_missing_or_malformed_signature_is_refused(key: ReleaseKey, missing: bytes) -> None:
    assert not key.signature_holds(_TEXT, missing)


def test_a_signature_over_the_text_of_another_kind_of_file_is_refused(
    private: Ed25519PrivateKey, key: ReleaseKey
) -> None:
    pack_text = b"pacha-training-pack\n" + _TEXT.split(b"\n", maxsplit=1)[1]

    assert not key.signature_holds(_TEXT, private.sign(pack_text))


@given(
    text=st.binary(max_size=300),
    position=st.integers(min_value=0, max_value=63 * 8 + 7),
    flipped_text=st.booleans(),
)
def test_no_single_flipped_bit_of_a_signed_text_or_its_signature_passes(
    text: bytes, position: int, *, flipped_text: bool
) -> None:
    private = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    key = ReleaseKey.from_text(_public_half_of(private))
    signature = private.sign(text)
    assert key.signature_holds(text, signature)
    if flipped_text:
        if not text:
            return
        position %= len(text) * 8
        changed = bytearray(text)
        changed[position // 8] ^= 1 << (position % 8)
        assert not key.signature_holds(bytes(changed), signature)
    else:
        changed = bytearray(signature)
        changed[position // 8] ^= 1 << (position % 8)
        assert not key.signature_holds(text, bytes(changed))


# The public half ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    ["", "not base64 at all!", base64.b64encode(b"short").decode("ascii")],
    ids=["empty", "not-base64", "not-a-key"],
)
def test_a_public_half_that_is_no_key_is_refused(text: str) -> None:
    with pytest.raises(UnreadableReleaseKeyError, match="public half"):
        ReleaseKey.from_text(text)


def test_a_public_half_of_another_kind_of_key_is_refused() -> None:
    rsa = generate_private_key(public_exponent=65537, key_size=2048)
    der = rsa.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)

    with pytest.raises(UnreadableReleaseKeyError, match="Ed25519"):
        ReleaseKey.from_text(base64.b64encode(der).decode("ascii"))


def test_the_text_of_the_public_half_may_wrap_over_lines_and_end_with_a_newline(
    private: Ed25519PrivateKey,
) -> None:
    text = _public_half_of(private)
    wrapped = text[:20] + "\n" + text[20:] + "\n"

    assert ReleaseKey.from_text(wrapped).signature_holds(_TEXT, private.sign(_TEXT))


def test_a_core_without_a_public_half_refuses_every_signature(
    private: Ed25519PrivateKey, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING, logger="pacha.desktop_shell.release_key"):
        none = packed_release_key("")

    assert isinstance(none, NoReleaseKey)
    assert not none.signature_holds(_TEXT, private.sign(_TEXT))
    assert "no public half of the release key" in caplog.text


def test_a_core_with_a_public_half_checks_against_it(private: Ed25519PrivateKey) -> None:
    packed = packed_release_key(_public_half_of(private))

    assert isinstance(packed, ReleaseKey)
    assert packed.signature_holds(_TEXT, private.sign(_TEXT))


def test_a_public_half_that_cannot_be_read_leaves_the_core_refusing_and_says_why(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.ERROR, logger="pacha.desktop_shell.release_key"):
        packed = packed_release_key("not base64 at all!")

    assert isinstance(packed, NoReleaseKey)
    assert "public half" in caplog.text


def test_the_public_half_that_the_repository_holds_is_empty_or_a_readable_key() -> None:
    held = release_key.PUBLIC_HALF

    assert held == "" or isinstance(ReleaseKey.from_text(held), ReleaseKey)


# The public half that the window hands the core -----------------------------------------------


def test_the_core_takes_the_public_half_that_the_window_handed_it_before_the_repository_s(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The constant holds a half, as it will once the release key exists, so the order of the two
    # shows: a core that took the repository's half first would never check with the window's.
    monkeypatch.setattr(release_key, "PUBLIC_HALF", "the repository's half")

    assert release_public_half({PUBLIC_HALF_VARIABLE: "the window's half"}) == "the window's half"


def test_a_window_that_hands_no_half_leaves_the_one_that_the_repository_names(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(release_key, "PUBLIC_HALF", "the repository's half")

    assert release_public_half({}) == "the repository's half"
    # The window sets the variable empty when its installer carries no half.
    assert release_public_half({PUBLIC_HALF_VARIABLE: ""}) == "the repository's half"


def test_a_core_checks_against_the_half_of_its_own_environment(
    private: Ed25519PrivateKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(PUBLIC_HALF_VARIABLE, _public_half_of(private))

    packed = packed_release_key()

    assert isinstance(packed, ReleaseKey)
    assert packed.signature_holds(_TEXT, private.sign(_TEXT))


def test_a_core_with_no_half_in_its_environment_refuses_every_signature(
    private: Ed25519PrivateKey, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(PUBLIC_HALF_VARIABLE, raising=False)

    packed = packed_release_key()

    assert not packed.signature_holds(_TEXT, private.sign(_TEXT))
