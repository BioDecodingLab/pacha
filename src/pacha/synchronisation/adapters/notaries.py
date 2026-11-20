"""The adapters that ask notaries, time-stamp authorities under RFC 3161, to stamp fingerprints.

Two notaries stamp every record file, and the later stamp fixes when the file arrived (D-371,
TC-16). rfc3161-client checks each answer against the notary's trust roots (D-1050). A stamp
needs only the file's fingerprint, so a file sent stamp pending gets its stamps later (D-597).
"""

import datetime as dt
import secrets
from collections.abc import Mapping, Sequence
from typing import Final

import requests
from cryptography import x509
from rfc3161_client import (
    PKIStatus,
    VerificationError,
    VerifierBuilder,
    decode_timestamp_response,
)

from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import RecordFile, StampAnswer
from pacha.synchronisation.ports import (
    NotaryError,
    NotaryPort,
    StampChecker,
    Stopwatch,
    TimeStampAuthority,
)

STAMPS_PER_FILE: Final = 2
"""Two notaries stamp each record file (D-371)."""

NOTARY_PAUSE: Final = 15.0
"""The seconds that PACHA lets pass between two requests to one notary (D-371)."""

_SHA256: Final = x509.ObjectIdentifier("2.16.840.1.101.3.4.2.1")
_DIGEST_SIZE: Final = 32
# A nonce of 63 bits stays a positive INTEGER of at most 8 bytes in every notary's parser.
_NONCE_BITS: Final = 63
_QUERY_TYPE: Final = "application/timestamp-query"


class Rfc3161Notary(TimeStampAuthority):
    """One notary, reached over HTTP, whose answer rfc3161-client checks (D-1050, TC-16).

    The request carries the fingerprint itself as the message imprint, with SHA-256 as its
    algorithm, so anyone checks the stamp against the file's fingerprint without the file.
    """

    def __init__(
        self,
        name: str,
        address: str,
        roots: Sequence[x509.Certificate],
        session: requests.Session | None = None,
        timeout: float = 30.0,
    ) -> None:
        """Describe a notary.

        Args:
            name: The name by which PACHA lists the notary.
            address: The notary's URL, to which PACHA posts each request.
            roots: The certificates that the notary's certificate must chain to.
            session: The HTTP session to reuse; a new one by default.
            timeout: The seconds to wait for the notary's answer.

        Raises:
            ValueError: When no root is given, since no answer could then be checked.
        """
        if not roots:
            message = f"notary {name} needs at least one root to check its answers"
            raise ValueError(message)
        self._name = name
        self._address = address
        self._roots = list(roots)
        self._session = session or requests.Session()
        self._timeout = timeout

    @property
    def name(self) -> str:
        """The name by which PACHA lists the notary."""
        return self._name

    def stamp_fingerprint(self, fingerprint: Fingerprint) -> StampAnswer:
        """Ask the notary to stamp a fingerprint, and check its answer.

        Args:
            fingerprint: The SHA-256 to stamp, in hexadecimal.

        Returns:
            The checked answer.

        Raises:
            ValueError: When the fingerprint is not 64 hexadecimal characters.
            NotaryError: When the notary does not answer, refuses, or answers with a stamp that
                fails its check.
        """
        digest = bytes.fromhex(fingerprint)
        if len(digest) != _DIGEST_SIZE:
            message = f"a fingerprint holds 32 bytes, not {len(digest)}"
            raise ValueError(message)
        nonce = secrets.randbits(_NONCE_BITS)
        try:
            answer = self._session.post(
                self._address,
                data=timestamp_query(digest, nonce),
                headers={"Content-Type": _QUERY_TYPE},
                timeout=self._timeout,
            )
        except requests.RequestException as error:
            message = f"notary {self._name} did not answer: {error}"
            raise NotaryError(message) from error
        if not answer.ok:
            message = f"notary {self._name} answered with status {answer.status_code}"
            raise NotaryError(message)
        return self._checked(answer.content, digest, nonce)

    def _checked(self, content: bytes, digest: bytes, nonce: int) -> StampAnswer:
        try:
            response = decode_timestamp_response(content)
        except ValueError as error:
            message = f"notary {self._name} answered in a form that RFC 3161 does not give"
            raise NotaryError(message) from error
        # RFC 3161, section 2.4.2, lets a notary refuse inside an HTTP answer of status 200.
        # The refusal must reach NotaryList as NotaryError, which asks the next notary (D-371).
        # rfc3161-client's check refuses every status but granted, «granted with modifications»
        # included, so such a stamp is a refusal too and reaches the next notary sooner.
        if response.status != PKIStatus.GRANTED:
            message = f"notary {self._name} refused to stamp, with status {response.status}"
            raise NotaryError(message)
        try:
            imprint = response.tst_info.message_imprint
        except ValueError as error:
            message = f"notary {self._name} granted a stamp but sent no token"
            raise NotaryError(message) from error
        # A stamp certifies the file's fingerprint only under SHA-256 (D-1092): the same 32
        # bytes stamped as another hash certify nothing about the file.
        if imprint.hash_algorithm != _SHA256:
            message = f"notary {self._name} stamped another hash than SHA-256"
            raise NotaryError(message)
        try:
            VerifierBuilder(roots=self._roots, nonce=nonce).build().verify(response, digest)
        except VerificationError as error:
            message = f"notary {self._name} answered with a stamp that fails its check: {error}"
            raise NotaryError(message) from error
        return StampAnswer(
            notary=self._name,
            stamped_at=response.tst_info.gen_time.astimezone(dt.UTC),
            response=response.as_bytes(),
        )


class Rfc3161StampChecker(StampChecker):
    """Checks the stamps that a record file carries against each notary's trust roots (TC-16).

    A stamp stays checkable after its notary closes, because the notary's whole reply holds the
    notary's certificate (D-599). The check needs no nonce, which only the computer that asked
    knows, and it reads the time from the stamp itself, never from the answer's claim.
    """

    def __init__(self, roots: Mapping[str, Sequence[x509.Certificate]]) -> None:
        """Name the roots of each notary the organisation trusts.

        Args:
            roots: The certificates that each notary's certificate must chain to, by the name
                under which the notary's stamps travel.
        """
        self._roots = {name: list(certificates) for name, certificates in roots.items()}

    def certified_time(self, fingerprint: Fingerprint, answer: StampAnswer) -> dt.datetime | None:
        """Check a notary's answer against a fingerprint and read the time it certifies.

        Args:
            fingerprint: The file's fingerprint, which the notary stamped.
            answer: The notary's answer as the file carries it.

        Returns:
            The certified time in UTC, or None when the notary is unknown, the answer is no
            granted stamp of SHA-256 over the fingerprint, or its signature does not check.
        """
        roots = self._roots.get(answer.notary)
        if not roots:
            return None
        try:
            response = decode_timestamp_response(answer.response)
            digest = bytes.fromhex(fingerprint)
            granted = response.status == PKIStatus.GRANTED
            # A stamp certifies a file's fingerprint only under SHA-256 (D-1092).
            if not granted or response.tst_info.message_imprint.hash_algorithm != _SHA256:
                return None
            VerifierBuilder(roots=roots).build().verify(response, digest)
        except (ValueError, VerificationError):
            return None
        return response.tst_info.gen_time.astimezone(dt.UTC)


class NotaryList(NotaryPort):
    """Asks the notaries in their order of preference until two of them stamp (D-371, D-599).

    The list starts with the two preferred notaries and continues with the backups, and an
    organisation may add its own notary (D-599). A notary asked less than 15 seconds ago is
    skipped for the next one, so no exchange waits and no notary gets more than one request in
    15 seconds (D-371).
    """

    def __init__(self, notaries: Sequence[TimeStampAuthority], stopwatch: Stopwatch) -> None:
        """Order the notaries.

        Args:
            notaries: The notaries, in their order of preference.
            stopwatch: The counter that measures the 15 seconds.
        """
        self._notaries = tuple(notaries)
        self._stopwatch = stopwatch
        self._asked_at: dict[int, float] = {}

    def stamp(self, file: RecordFile) -> list[StampAnswer]:
        """Ask two notaries to stamp a record file's fingerprint.

        Steps that call it: synchronise 7.

        Args:
            file: The record file to stamp.

        Returns:
            One answer per notary that stamped, at most two; none when no notary answered.
        """
        return self.stamp_fingerprint(file.fingerprint)

    def stamp_fingerprint(self, fingerprint: Fingerprint) -> list[StampAnswer]:
        """Ask two notaries to stamp a fingerprint.

        Args:
            fingerprint: The SHA-256 to stamp, in hexadecimal.

        Returns:
            One answer per notary that stamped, at most two; none when no notary answered,
            and the file then goes up stamp pending (D-597).
        """
        answers: list[StampAnswer] = []
        for position, notary in enumerate(self._notaries):
            if len(answers) == STAMPS_PER_FILE:
                break
            now = self._stopwatch.seconds()
            asked_at = self._asked_at.get(position)
            if asked_at is not None and now - asked_at < NOTARY_PAUSE:
                continue
            self._asked_at[position] = now
            try:
                answers.append(notary.stamp_fingerprint(fingerprint))
            except NotaryError:
                # A silent or wrong notary hands the request to the next one in the list.
                continue
        return answers


def timestamp_query(digest: bytes, nonce: int) -> bytes:
    """Encode an RFC 3161 TimeStampReq over a SHA-256 digest, in DER.

    rfc3161-client builds a request only from the data to hash, while PACHA stamps a
    fingerprint that it already holds (D-597), so PACHA encodes the request's five fields
    itself, as RFC 3161, section 2.4.1, gives them.

    Args:
        digest: The 32 bytes of the SHA-256 to stamp.
        nonce: A positive number that the notary's answer must repeat.

    Returns:
        The request: version 1, the message imprint, the nonce, and a request for the notary's
        certificate, which the answer then carries (D-599).
    """
    sha256 = _tlv(0x06, bytes.fromhex("608648016503040201"))
    algorithm = _tlv(0x30, sha256 + _tlv(0x05, b""))
    imprint = _tlv(0x30, algorithm + _tlv(0x04, digest))
    asks_for_certificate = _tlv(0x01, b"\xff")
    return _tlv(0x30, _integer(1) + imprint + _integer(nonce) + asks_for_certificate)


def _integer(value: int) -> bytes:
    # One extra bit keeps the leading bit clear, so DER reads a positive number.
    return _tlv(0x02, value.to_bytes(value.bit_length() // 8 + 1, "big"))


def _tlv(tag: int, body: bytes) -> bytes:
    size = len(body)
    if size < 0x80:  # noqa: PLR2004  # DER writes a length under 128 in one byte.
        return bytes([tag, size]) + body
    length = size.to_bytes((size.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(length)]) + length + body
