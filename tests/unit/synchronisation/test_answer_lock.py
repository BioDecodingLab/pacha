"""Properties of the lock on an unsent answer to a restricted field (rule 25 of D-993).

Hypothesis draws the private keys and the answers' bytes. ``opened`` derives each private
encryption key on its own, from the signing key alone, so the properties hold for any reader that
follows RFC 7748 and RFC 9180.
"""

import base64

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from hypothesis import given
from hypothesis import strategies as st

from pacha.synchronisation.answer_lock import LockedAnswer, LockedCopy, LockingKey, lock
from tests.support.unsent_answers import Laptop, opened, someone

laptops = st.binary(min_size=32, max_size=32).map(
    lambda seed: Laptop(someone(), Ed25519PrivateKey.from_private_bytes(seed))
)
several_laptops = st.lists(laptops, min_size=1, max_size=4, unique_by=lambda each: each.key)


def _locking(laptop: Laptop) -> LockingKey:
    return LockingKey(laptop.key, laptop.public_key)


@given(line=st.binary(max_size=512), holders=several_laptops, other=laptops)
def test_each_given_key_opens_the_whole_answer_and_no_other_key_does(
    line: bytes, holders: list[Laptop], other: Laptop
) -> None:
    locked = lock(line, [_locking(holder) for holder in holders])

    written = locked.model_dump_json().encode()
    assert [copy.key for copy in locked.locked_for] == [holder.key for holder in holders]
    assert all(opened(written, holder.private) == line for holder in holders)
    if other.key not in {holder.key for holder in holders}:
        assert opened(written, other.private) is None


@given(holder=laptops, data=st.data())
def test_an_altered_copy_does_not_open(holder: Laptop, data: st.DataObject) -> None:
    (copy,) = lock(b"an invented answer", [_locking(holder)]).locked_for
    message = bytearray(base64.b64decode(copy.encrypted))
    message[data.draw(st.integers(0, len(message) - 1))] ^= 1
    altered = LockedCopy(key=copy.key, encrypted=base64.b64encode(message).decode("ascii"))

    written = LockedAnswer(locked_for=(altered,)).model_dump_json().encode()

    assert opened(written, holder.private) is None


def test_an_answer_is_never_locked_for_nobody() -> None:
    with pytest.raises(ValueError, match="at least 1 item"):
        lock(b"an invented answer", [])
