"""Property tests of what PACHA takes from a person file, whatever somebody wrote into it.

Any member can write in the shared folder, so a file there may hold anything. The shared folder
gives a full name alone, and the coordinators' folder a contact alone (D-770, D-933).
"""

import json
import string
import sys
import uuid
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.identifiers import PersonId
from pacha.synchronisation.domain import CONTACT_SALT_BYTES, ContactFingerprint
from pacha.synchronisation.person_files import (
    CONTACT_FILE,
    NAMES_FILE,
    PersonFileKind,
    hidden_contact_in,
)

_FELIX: Final = PersonId(uuid.UUID("3c0f6f0e-5b1f-4d57-9a53-6d2f0a1b7c88"))
_FIELD: Final = {NAMES_FILE.folder: "full_name", CONTACT_FILE.folder: "contact"}
_BLANKS: Final = "".join(filter(str.isspace, map(chr, range(sys.maxunicode + 1))))
"""Every character that counts as white space, with the control characters U+001C to U+001F."""

kinds = st.sampled_from([NAMES_FILE, CONTACT_FILE])
written = st.tuples(st.text(), st.sampled_from(string.ascii_letters), st.text()).map("".join)
json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.text(),
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(), inner, max_size=3),
    max_leaves=5,
)


@given(
    kind=kinds,
    full_name=written,
    contact=written,
    others=st.dictionaries(st.text(), json_values),
)
def test_each_folder_gives_its_own_text_whatever_else_the_file_holds(
    kind: PersonFileKind, full_name: str, contact: str, others: dict[str, object]
) -> None:
    fields = {**others, "person": str(_FELIX), "full_name": full_name, "contact": contact}

    found = kind.text_in(_FELIX, json.dumps(fields).encode())

    assert found == fields[_FIELD[kind.folder]]


@given(kind=kinds, text=written, writer=st.uuids())
def test_a_file_that_speaks_of_another_person_gives_nothing(
    kind: PersonFileKind, text: str, writer: uuid.UUID
) -> None:
    content = json.dumps({"person": str(writer), _FIELD[kind.folder]: text}).encode()

    assert kind.text_in(_FELIX, content) is None


@given(
    kind=kinds,
    text=st.text(alphabet=_BLANKS) | st.none() | st.integers() | st.lists(written),
)
def test_a_blank_text_or_another_type_gives_nothing(kind: PersonFileKind, text: object) -> None:
    content = json.dumps({"person": str(_FELIX), _FIELD[kind.folder]: text}).encode()

    assert kind.text_in(_FELIX, content) is None


@given(kind=kinds, content=st.binary() | json_values.map(lambda value: json.dumps(value).encode()))
def test_a_file_that_is_no_person_file_gives_nothing(kind: PersonFileKind, content: bytes) -> None:
    assert kind.text_in(_FELIX, content) is None


def test_a_file_nested_by_the_thousand_gives_nothing() -> None:
    assert NAMES_FILE.text_in(_FELIX, b"[" * 100_000) is None


_SALT: Final = "0f" * CONTACT_SALT_BYTES
_DIGEST: Final = "1e" * 32


def _hiding_file(**changed: object) -> bytes:
    """Write Félix's shared person file, with some fields in another form."""
    fingerprint = {"salt": changed.pop("salt", _SALT), "digest": _DIGEST}
    fields = {"person": str(_FELIX), "contact_fingerprint": fingerprint} | changed
    return json.dumps(fields).encode()


def test_the_shared_file_gives_the_fingerprint_that_hides_the_contact() -> None:
    hidden = hidden_contact_in(_FELIX, _hiding_file())

    assert hidden == ContactFingerprint(bytes.fromhex(_SALT), bytes.fromhex(_DIGEST))


# Any member writes in the shared folder, and an error here would stop the exchange of every
# coordinator's computer. Argon2id raises one for a salt of four bytes.
@pytest.mark.parametrize(
    "content",
    [
        _hiding_file(salt="0f" * 4),
        _hiding_file(salt="no hexadecimal"),
        _hiding_file(person=str(uuid.UUID(int=7))),
        _hiding_file(contact_fingerprint=None),
        b"{ cut in the mid",
    ],
    ids=["short-salt", "odd-salt", "another-person", "no-fingerprint", "no-json"],
)
def test_a_bad_shared_file_hides_no_contact_and_raises_nothing(content: bytes) -> None:
    assert hidden_contact_in(_FELIX, content) is None
