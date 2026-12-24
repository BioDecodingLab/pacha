"""A notary's answer whose certificates arrive out of DER order is read, and its stamp decides.

OpenSSL's notary on the loopback address carries an intermediate certificate and its root after
its own certificate, in an order that DER never gives, as four of PACHA's notaries do. The raw
answer is one that rfc3161-client refuses. The adapter puts the certificates in DER order first,
and the stamp's signature still decides against the notary's root (D-371, D-599).
"""

import datetime as dt
import hashlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import hypothesis.strategies as st
import pytest
import requests
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
from hypothesis import given
from rfc3161_client import decode_timestamp_response

from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.notaries import (
    ListedNotary,
    NotaryList,
    Rfc3161Notary,
    Rfc3161StampChecker,
    RootSource,
    timestamp_query,
)
from pacha.synchronisation.domain import StampAnswer
from pacha.synchronisation.ports import NotaryError
from tests.support.synchronisation import FakeStopwatch, LocalNotary, local_notary
from tests.support.web_server import Reply

FINGERPRINT = Fingerprint(hashlib.sha256(b"an invented record file").hexdigest())
NAME = "Invented notary"
CLAIMED = dt.datetime(2026, 11, 26, 9, 30, tzinfo=dt.UTC)


@dataclass(frozen=True, slots=True)
class Recorded:
    """One raw answer of the chained notary, kept for the tests of the whole module.

    Attributes:
        notary: The notary that gave it.
        raw: The answer as it arrived, certificates out of DER order.
        stranger: A root that never signed anything of the notary's.
    """

    notary: LocalNotary
    raw: bytes
    stranger: x509.Certificate


@pytest.fixture(scope="module")
def recorded(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Recorded]:
    # Hypothesis runs one property many times, so the property reads one answer of one notary.
    folder = tmp_path_factory.mktemp("recorded")
    with (
        local_notary(folder / "chained", chain=True) as chained,
        local_notary(folder / "stranger") as stranger,
    ):
        raw = _ask(chained.address, FINGERPRINT)
        yield Recorded(chained, raw, stranger.root)


def test_the_chained_notary_sends_its_certificates_out_of_der_order(recorded: Recorded) -> None:
    carried = recorded.notary.carried

    assert b"".join(carried) in recorded.raw
    assert len(carried) == 3  # The notary's, the intermediate's and the root's.
    with pytest.raises(ValueError, match="InvalidSetOrdering"):
        decode_timestamp_response(recorded.raw)


def test_an_answer_out_of_der_order_is_read_and_its_stamp_checks(tmp_path: Path) -> None:
    with local_notary(tmp_path / "notary", chain=True) as local:
        answer = Rfc3161Notary(NAME, local.address, [local.root]).stamp_fingerprint(FINGERPRINT)
        checker = Rfc3161StampChecker({NAME: [local.root]})

        assert checker.certified_time(FINGERPRINT, answer) == answer.stamped_at


def test_reading_an_answer_changes_only_the_order_of_its_certificates(tmp_path: Path) -> None:
    raws: list[bytes] = []

    def keep(answer: bytes) -> bytes:
        raws.append(answer)
        return answer

    with local_notary(tmp_path / "honest", chain=True) as honest:
        keeping = _forwarding(honest.address, keep)
        with local_notary(tmp_path / "relay", keeping) as relay:
            notary = Rfc3161Notary(NAME, relay.address, [honest.root])
            kept = notary.stamp_fingerprint(FINGERPRINT).response

    assert len(raws) == 1
    raw = raws[0]
    ordered = b"".join(sorted(honest.carried))
    assert kept == raw.replace(b"".join(honest.carried), ordered)
    assert kept != raw


@pytest.mark.parametrize("where", ["imprint", "signature"])
def test_an_answer_with_one_byte_changed_is_refused(
    recorded: Recorded, tmp_path: Path, where: str
) -> None:
    changed = _changed(recorded.raw, where)
    checker = Rfc3161StampChecker({NAME: [recorded.notary.root]})
    with local_notary(tmp_path / "forger", lambda _: (200, changed)) as forger:
        notary = Rfc3161Notary(NAME, forger.address, [recorded.notary.root])

        with pytest.raises(NotaryError):
            notary.stamp_fingerprint(FINGERPRINT)
    assert checker.certified_time(FINGERPRINT, _stamp(changed)) is None
    assert checker.certified_time(FINGERPRINT, _stamp(recorded.raw)) is not None


def test_an_answer_under_a_root_outside_the_table_is_refused(recorded: Recorded) -> None:
    table = [_listed(recorded.notary.address, recorded.stranger)]

    answers = NotaryList.from_table(table, FakeStopwatch()).stamp_fingerprint(FINGERPRINT)

    assert not answers
    assert (
        Rfc3161StampChecker.from_table(table).certified_time(FINGERPRINT, _stamp(recorded.raw))
        is None
    )


def test_the_table_gives_the_list_and_the_checker_each_notary_with_its_root(
    tmp_path: Path,
) -> None:
    with (
        local_notary(tmp_path / "first", chain=True) as first,
        local_notary(tmp_path / "second", chain=True) as second,
    ):
        table = [
            _listed(first.address, first.root, "First notary"),
            _listed(second.address, second.root, "Second notary"),
        ]
        answers = NotaryList.from_table(table, FakeStopwatch()).stamp_fingerprint(FINGERPRINT)
    swapped = [
        _listed(first.address, second.root, "First notary"),
        _listed(second.address, first.root, "Second notary"),
    ]

    assert [answer.notary for answer in answers] == ["First notary", "Second notary"]
    for answer in answers:
        assert Rfc3161StampChecker.from_table(table).certified_time(FINGERPRINT, answer)
        assert Rfc3161StampChecker.from_table(swapped).certified_time(FINGERPRINT, answer) is None


@given(order=st.permutations(range(3)), trusted=st.booleans(), changed=st.booleans())
def test_reordering_the_certificates_never_changes_whether_the_stamp_checks(
    recorded: Recorded, order: list[int], *, trusted: bool, changed: bool
) -> None:
    carried = recorded.notary.carried
    answer = _changed(recorded.raw, "imprint") if changed else recorded.raw
    reordered = answer.replace(b"".join(carried), b"".join(carried[index] for index in order))
    root = recorded.notary.root if trusted else recorded.stranger
    checker = Rfc3161StampChecker({NAME: [root]})

    verdict = checker.certified_time(FINGERPRINT, _stamp(reordered))

    assert verdict == checker.certified_time(FINGERPRINT, _stamp(answer))
    assert (verdict is not None) == (trusted and not changed)


def _ask(address: str, fingerprint: Fingerprint) -> bytes:
    query = timestamp_query(bytes.fromhex(fingerprint), 7)
    answer = requests.post(
        address,
        data=query,
        headers={"Content-Type": "application/timestamp-query"},
        timeout=10.0,
    )
    answer.raise_for_status()
    return answer.content


def _forwarding(address: str, keep: Callable[[bytes], bytes]) -> Reply:
    def forward(query: bytes) -> tuple[int, bytes]:
        answer = requests.post(
            address,
            data=query,
            headers={"Content-Type": "application/timestamp-query"},
            timeout=10.0,
        )
        return answer.status_code, keep(answer.content)

    return forward


def _changed(raw: bytes, where: str) -> bytes:
    """Flip one bit of the stamped fingerprint, or of the signature's last byte."""
    at = raw.index(bytes.fromhex(FINGERPRINT)) if where == "imprint" else len(raw) - 1
    return raw[:at] + bytes([raw[at] ^ 0x01]) + raw[at + 1 :]


def _stamp(response: bytes) -> StampAnswer:
    # The checker reads the time from the stamp itself, so the answer's own claim may be any.
    return StampAnswer(NAME, CLAIMED, response)


def _listed(address: str, root: x509.Certificate, name: str = NAME) -> ListedNotary:
    sha256 = hashlib.sha256(root.public_bytes(Encoding.DER)).hexdigest()
    return ListedNotary(name, address, root, sha256, RootSource.NOTARY_SITE)
