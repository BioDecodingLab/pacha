"""Hypothesis strategies and helpers for records, their lines and their record files.

Any test that needs a record draws it here, so every test generates records under the rules of
the envelope (D-580). The keys come from Ed25519 keys made for the test, never from the secure
store, which no test reaches (C12 of D-1066).
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Final

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from hypothesis import strategies as st
from pydantic import JsonValue

from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId, RecordId
from pacha.shared_kernel.record_files import Ed25519Signer
from pacha.shared_kernel.records import Record, new_record_id
from tests.support.clock import START

# RFC 9562: a UUID version 7 puts 48 bits of milliseconds, the version, 12 random bits, the
# variant and 62 random bits in that order.
_VERSION_7: Final = 7
_VARIANT: Final = 0b10
_AUTHOR: Final = PersonId(uuid.UUID("6f1c2a4e-0b7d-4c55-9a3e-2d8f1b6c7e90"))
_KEY: Final = ComputerKeyId("ab" * 32)


def uuid7(milliseconds: int, random_a: int, random_b: int) -> RecordId:
    """Assemble a UUID version 7 from its parts, so that Hypothesis can draw and shrink each.

    Args:
        milliseconds: The Unix time in milliseconds, below 2 to the power 48.
        random_a: The 12 random bits after the version.
        random_b: The 62 random bits after the variant.

    Returns:
        The identifier.
    """
    value = milliseconds << 80 | _VERSION_7 << 76 | random_a << 64 | _VARIANT << 62 | random_b
    return RecordId(uuid.UUID(int=value))


@dataclass(frozen=True)
class OneKey:
    """A computer that held one key only, as the outbox would remember it.

    Attributes:
        key: The key.
    """

    key: ComputerKeyId

    def remembers_key(self, key: ComputerKeyId) -> bool:
        """Tell whether a key is the computer's one key."""
        return key == self.key


def signer_for_test() -> Ed25519Signer:
    """Make a signer with a fresh key, which lives only as long as the test.

    Returns:
        The signer.
    """
    return Ed25519Signer(Ed25519PrivateKey.generate())


def sample_record(
    key: ComputerKeyId = _KEY, record_type: str = "Answer", number: int = 0
) -> Record:
    """Make a record with a new identifier, for a test that needs a few records and no search.

    Args:
        key: The computer's key of the record.
        record_type: The record's type.
        number: A number that the body carries, so that two records differ in content.

    Returns:
        A record with no verdict, made at the fake clock's first instant.
    """
    return Record(
        identifier=new_record_id(START),
        type=record_type,
        version=1,
        author=_AUTHOR,
        key=key,
        time=START,
        superseded_record=None,
        body={"species": "tapir", "number": number},
    )


record_ids: Final = st.builds(
    uuid7,
    st.integers(min_value=0, max_value=(1 << 48) - 1),
    st.integers(min_value=0, max_value=(1 << 12) - 1),
    st.integers(min_value=0, max_value=(1 << 62) - 1),
)
key_fingerprints: Final = st.text(alphabet="0123456789abcdef", min_size=64, max_size=64).map(
    ComputerKeyId
)
_SCALARS: Final = (
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats(allow_nan=False, allow_infinity=False)
    | st.text()
)
json_values: Final[st.SearchStrategy[JsonValue]] = st.recursive(
    _SCALARS,
    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(), inner, max_size=3),
    max_leaves=12,
)
bodies: Final = st.dictionaries(st.text(), json_values, max_size=4)


@st.composite
def records(draw: st.DrawFn) -> Record:
    """Draw a record that keeps every rule of the envelope, with no verdict, as a module makes it.

    Returns:
        The record.
    """
    identifier = draw(record_ids)
    return Record(
        identifier=identifier,
        type=draw(st.text(min_size=1, max_size=20)),
        version=draw(st.integers(min_value=1, max_value=1 << 31)),
        author=PersonId(draw(st.uuids())),
        key=draw(key_fingerprints),
        time=draw(st.datetimes(timezones=st.just(dt.UTC))),
        superseded_record=draw(st.none() | record_ids.filter(lambda other: other != identifier)),
        body=draw(bodies),
    )
