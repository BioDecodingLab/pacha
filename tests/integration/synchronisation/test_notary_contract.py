"""One set of contract tests for a notary, run on FakeNotary and on Rfc3161Notary.

The adapter meets a notary that OpenSSL runs on the loopback address, with a root made for the
test, so it checks real RFC 3161 answers without the network (TC-16, D-1119). The abuser tests
give it the forged stamps of rows RF-2 and RF-3 of docs/security/threat-model.md, and the
refusal tests give it the refusals that RFC 3161 allows inside an answer of status 200.
"""

import datetime as dt
import hashlib
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from rfc3161_client import PKIStatus, decode_timestamp_response

from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.notaries import NotaryList, Rfc3161Notary, Rfc3161StampChecker
from pacha.synchronisation.domain import StampAnswer
from pacha.synchronisation.ports import NotaryError, TimeStampAuthority
from tests.support.clock import FakeClock
from tests.support.synchronisation import (
    FakeNotary,
    FakeStopwatch,
    LocalNotary,
    local_notary,
)
from tests.support.web_server import Reply

FINGERPRINT = Fingerprint(hashlib.sha256(b"an invented record file").hexdigest())
OTHER_FINGERPRINT = Fingerprint(hashlib.sha256(b"another record file").hexdigest())


@pytest.fixture
def openssl_notary(tmp_path: Path) -> Iterator[LocalNotary]:
    with local_notary(tmp_path / "notary") as notary:
        yield notary


@pytest.fixture(params=["fake", "rfc3161"])
def notary(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[TimeStampAuthority]:
    if request.param == "fake":
        yield FakeNotary("Invented notary", FakeClock())
        return
    with local_notary(tmp_path / "notary") as local:
        yield Rfc3161Notary("Invented notary", local.address, [local.root])


def test_a_notary_stamps_a_fingerprint_and_names_itself(notary: TimeStampAuthority) -> None:
    answer = notary.stamp_fingerprint(FINGERPRINT)

    assert answer.notary == "Invented notary" == notary.name
    assert answer.stamped_at.utcoffset() == dt.timedelta(0)
    assert answer.response


def test_two_fingerprints_get_two_answers(notary: TimeStampAuthority) -> None:
    first = notary.stamp_fingerprint(FINGERPRINT)
    second = notary.stamp_fingerprint(OTHER_FINGERPRINT)

    assert first.response != second.response


@pytest.mark.parametrize("fingerprint", ["", "ab", "00" * 31, "00" * 33])
def test_a_fingerprint_of_another_size_is_refused(
    notary: TimeStampAuthority, fingerprint: str
) -> None:
    with pytest.raises(ValueError, match="32 bytes"):
        notary.stamp_fingerprint(Fingerprint(fingerprint))


def test_the_real_answer_stamps_the_fingerprint_itself(openssl_notary: LocalNotary) -> None:
    notary = Rfc3161Notary("Invented notary", openssl_notary.address, [openssl_notary.root])

    answer = notary.stamp_fingerprint(FINGERPRINT)

    stamped = decode_timestamp_response(answer.response).tst_info
    assert stamped.message_imprint.message == bytes.fromhex(FINGERPRINT)
    assert stamped.gen_time.astimezone(dt.UTC) == answer.stamped_at


def test_a_fake_that_is_silent_raises_notary_error() -> None:
    with pytest.raises(NotaryError):
        FakeNotary("Silent notary", FakeClock(), silent=True).stamp_fingerprint(FINGERPRINT)


def _refusal(_: bytes) -> tuple[int, bytes]:
    return 503, b"busy"


def _garbage(_: bytes) -> tuple[int, bytes]:
    return 200, b"\x30\x03\x02\x01\x00 not a stamp"


def _status_only(status: int) -> Reply:
    # A TimeStampResp that holds only its PKIStatusInfo, with no token (RFC 3161, 2.4.2).
    def reply(_: bytes) -> tuple[int, bytes]:
        return 200, bytes([0x30, 0x05, 0x30, 0x03, 0x02, 0x01, status])

    return reply


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (_refusal, "status 503"),
        (_garbage, "form that RFC 3161 does not give"),
        (_status_only(PKIStatus.GRANTED_WITH_MODS), "refused to stamp, with status 1"),
        (_status_only(PKIStatus.REJECTION), "refused to stamp, with status 2"),
        (_status_only(PKIStatus.WAITING), "refused to stamp, with status 3"),
        (_status_only(PKIStatus.GRANTED), "sent no token"),
    ],
)
def test_a_notary_that_refuses_or_answers_garbage_raises_notary_error(
    tmp_path: Path, reply: Reply, reason: str
) -> None:
    with local_notary(tmp_path / "notary", reply) as local:
        notary = Rfc3161Notary("Invented notary", local.address, [local.root])

        with pytest.raises(NotaryError, match=reason):
            notary.stamp_fingerprint(FINGERPRINT)


def test_a_refusal_inside_a_200_answer_passes_to_the_next_notary(tmp_path: Path) -> None:
    with (
        local_notary(tmp_path / "refusing", _status_only(PKIStatus.REJECTION)) as refusing,
        local_notary(tmp_path / "first") as first,
        local_notary(tmp_path / "second") as second,
    ):
        notaries = NotaryList(
            [
                Rfc3161Notary("Refusing notary", refusing.address, [refusing.root]),
                Rfc3161Notary("First notary", first.address, [first.root]),
                Rfc3161Notary("Second notary", second.address, [second.root]),
            ],
            FakeStopwatch(),
        )

        answers = notaries.stamp_fingerprint(FINGERPRINT)

    assert [answer.notary for answer in answers] == ["First notary", "Second notary"]


def test_a_notary_that_does_not_answer_raises_notary_error() -> None:
    notary = Rfc3161Notary("Gone notary", "http://127.0.0.1:9/", [_any_root()], timeout=5.0)

    with pytest.raises(NotaryError, match="did not answer"):
        notary.stamp_fingerprint(FINGERPRINT)


def test_a_stamp_under_a_root_that_pacha_does_not_trust_is_refused(tmp_path: Path) -> None:
    with (
        local_notary(tmp_path / "trusted") as trusted,
        local_notary(tmp_path / "impostor") as impostor,
    ):
        notary = Rfc3161Notary("Invented notary", impostor.address, [trusted.root])

        with pytest.raises(NotaryError, match="fails its check"):
            notary.stamp_fingerprint(FINGERPRINT)


def test_a_stamp_over_another_fingerprint_is_refused(tmp_path: Path) -> None:
    digest = bytes.fromhex(FINGERPRINT)
    with local_notary(tmp_path / "honest") as honest:
        stamp_other = _forwarding(
            honest.address, lambda query: query.replace(digest, bytes.fromhex(OTHER_FINGERPRINT))
        )
        with local_notary(tmp_path / "forger", stamp_other) as forger:
            notary = Rfc3161Notary("Invented notary", forger.address, [honest.root])

            with pytest.raises(NotaryError, match="fails its check"):
                notary.stamp_fingerprint(FINGERPRINT)


def test_a_stamp_of_the_fingerprint_under_another_hash_is_refused(tmp_path: Path) -> None:
    # The forger relays the query with SHA3-256 in place of SHA-256, so the honest notary
    # stamps the same 32 bytes under a hash that does not certify the file's fingerprint.
    sha256 = bytes.fromhex("0609608648016503040201")
    sha3_256 = bytes.fromhex("0609608648016503040208")
    with local_notary(tmp_path / "honest") as honest:
        stamp_sha3 = _forwarding(honest.address, lambda query: query.replace(sha256, sha3_256))
        with local_notary(tmp_path / "forger", stamp_sha3) as forger:
            notary = Rfc3161Notary("Invented notary", forger.address, [honest.root])

            with pytest.raises(NotaryError, match="another hash than SHA-256"):
                notary.stamp_fingerprint(FINGERPRINT)


def test_an_old_answer_replayed_for_a_new_request_is_refused(tmp_path: Path) -> None:
    replayed: list[bytes] = []
    with local_notary(tmp_path / "honest") as honest:
        first = _forwarding(honest.address, lambda query: query)

        def replay(query: bytes) -> tuple[int, bytes]:
            if not replayed:
                status, body = first(query)
                replayed.append(body)
                return status, body
            return 200, replayed[0]

        with local_notary(tmp_path / "replayer", replay) as replayer:
            notary = Rfc3161Notary("Invented notary", replayer.address, [honest.root])
            notary.stamp_fingerprint(FINGERPRINT)

            with pytest.raises(NotaryError, match="fails its check"):
                notary.stamp_fingerprint(FINGERPRINT)


def test_a_notary_without_a_root_cannot_be_listed() -> None:
    with pytest.raises(ValueError, match="at least one root"):
        Rfc3161Notary("Invented notary", "http://127.0.0.1:9/", [])


def test_the_list_gets_two_stamps_from_two_real_notaries(tmp_path: Path) -> None:
    with (
        local_notary(tmp_path / "first") as first,
        local_notary(tmp_path / "second") as second,
    ):
        notaries = NotaryList(
            [
                Rfc3161Notary("First notary", first.address, [first.root]),
                Rfc3161Notary("Second notary", second.address, [second.root]),
            ],
            FakeStopwatch(),
        )

        answers = notaries.stamp_fingerprint(FINGERPRINT)

    assert [answer.notary for answer in answers] == ["First notary", "Second notary"]


def _forwarding(address: str, change: Callable[[bytes], bytes]) -> Reply:
    def forward(query: bytes) -> tuple[int, bytes]:
        answer = requests.post(
            address,
            data=change(query),
            headers={"Content-Type": "application/timestamp-query"},
            timeout=10.0,
        )
        return answer.status_code, answer.content

    return forward


def _any_root() -> x509.Certificate:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Invented root")])
    now = dt.datetime(2030, 1, 7, tzinfo=dt.UTC)
    return (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now)
        .not_valid_after(now + dt.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )


def test_the_checker_reads_the_time_of_a_stamp_that_names_the_fingerprint(
    openssl_notary: LocalNotary,
) -> None:
    notary = Rfc3161Notary("Invented notary", openssl_notary.address, [openssl_notary.root])
    checker = Rfc3161StampChecker({"Invented notary": [openssl_notary.root]})
    answer = notary.stamp_fingerprint(FINGERPRINT)

    assert checker.certified_time(FINGERPRINT, answer) == answer.stamped_at


def test_the_checker_refuses_a_stamp_of_another_fingerprint_or_of_an_unknown_notary(
    openssl_notary: LocalNotary,
) -> None:
    notary = Rfc3161Notary("Invented notary", openssl_notary.address, [openssl_notary.root])
    answer = notary.stamp_fingerprint(FINGERPRINT)

    trusting = Rfc3161StampChecker({"Invented notary": [openssl_notary.root]})
    strangers = Rfc3161StampChecker({"Another notary": [openssl_notary.root]})

    assert trusting.certified_time(OTHER_FINGERPRINT, answer) is None
    assert strangers.certified_time(FINGERPRINT, answer) is None


def test_the_checker_refuses_a_stamp_whose_notary_has_another_root(
    openssl_notary: LocalNotary, tmp_path: Path
) -> None:
    notary = Rfc3161Notary("Invented notary", openssl_notary.address, [openssl_notary.root])
    answer = notary.stamp_fingerprint(FINGERPRINT)
    with local_notary(tmp_path / "other") as other:
        checker = Rfc3161StampChecker({"Invented notary": [other.root]})

        assert checker.certified_time(FINGERPRINT, answer) is None


def test_the_checker_refuses_a_reply_that_is_no_stamp(openssl_notary: LocalNotary) -> None:
    notary = Rfc3161Notary("Invented notary", openssl_notary.address, [openssl_notary.root])
    answer = notary.stamp_fingerprint(FINGERPRINT)
    checker = Rfc3161StampChecker({"Invented notary": [openssl_notary.root]})
    garbled = StampAnswer(answer.notary, answer.stamped_at, b"not a stamp")

    assert checker.certified_time(FINGERPRINT, garbled) is None
