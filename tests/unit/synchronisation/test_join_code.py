"""The join code: the line a coordinator sends and a member pastes (UC-46 main.4, V3.2; D-772).

The code carries the client and the fingerprint of the founding record. Every content survives
the round trip, and a text that is no code is refused with a reason.
"""

import base64
from uuid import UUID

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.identifiers import ClientId, OrganisationId
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import JoinCode, JoinCodeContent, read_join_code

FINGERPRINT = Fingerprint("ab" * 32)
SECRET = "an invented secret"  # noqa: S105  # An invented value for a fake client.
CODE = JoinCode(OrganisationId(UUID(int=1)))

_contents = st.builds(
    JoinCodeContent,
    client_id=st.text(min_size=1, max_size=80).map(ClientId),
    secret=st.none() | st.text(max_size=80),
    founding_fingerprint=st.binary(min_size=32, max_size=32).map(lambda b: Fingerprint(b.hex())),
)


@given(content=_contents)
def test_every_content_survives_the_round_trip(content: JoinCodeContent) -> None:
    assert read_join_code(CODE.text(content)) == content


@given(content=_contents)
def test_a_code_is_one_line_of_url_safe_characters(content: JoinCodeContent) -> None:
    text = CODE.text(content)

    assert text.startswith("pacha-join-1.")
    assert text.isascii()
    assert all(char.isalnum() or char in "-_." for char in text)


def test_spaces_and_a_line_end_around_a_pasted_code_do_not_matter() -> None:
    content = JoinCodeContent(
        client_id=ClientId("abc"), secret=SECRET, founding_fingerprint=FINGERPRINT
    )

    assert read_join_code(f"  {CODE.text(content)}\n") == content


def test_a_client_without_a_secret_gives_a_code_with_none() -> None:
    content = JoinCodeContent(
        client_id=ClientId("abc"), secret=None, founding_fingerprint=FINGERPRINT
    )

    assert read_join_code(CODE.text(content)).secret is None


def test_the_code_names_no_organisation_since_the_founding_fingerprint_identifies_it() -> None:
    content = JoinCodeContent(
        client_id=ClientId("abc"), secret=SECRET, founding_fingerprint=FINGERPRINT
    )
    other = JoinCode(OrganisationId(UUID(int=2)))

    assert other.text(content) == CODE.text(content)


@pytest.mark.parametrize("text", ["", "hello", "pacha-join-2.e30", "PACHA-JOIN-1.e30"])
def test_a_text_that_is_not_a_code_of_this_form_is_refused(text: str) -> None:
    with pytest.raises(ValueError, match="starts with its form's name"):
        read_join_code(text)


def test_a_code_whose_content_is_not_base64_is_refused() -> None:
    with pytest.raises(ValueError, match="URL-safe base64"):
        read_join_code("pacha-join-1.a")


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        b'{"client_id": "abc"}',
        b'{"client_id": "", "secret": null, "founding_fingerprint": "xyz"}',
        b'{"client_id": "abc", "secret": 7, "founding_fingerprint": "ab"}',
    ],
)
def test_a_code_whose_content_breaks_a_rule_is_refused(payload: bytes) -> None:
    text = "pacha-join-1." + base64.urlsafe_b64encode(payload).decode().rstrip("=")

    with pytest.raises(ValueError, match=r"."):
        read_join_code(text)
