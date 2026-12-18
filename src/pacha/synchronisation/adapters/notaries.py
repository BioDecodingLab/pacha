"""The adapters that ask notaries, time-stamp authorities under RFC 3161, to stamp fingerprints.

Two notaries stamp every record file, and the later stamp fixes when the file arrived (D-371,
TC-16). rfc3161-client checks each answer against the notary's trust root, which the release
carries (D-1050, D-599). A stamp needs only the file's fingerprint, so a file sent stamp pending
gets its stamps later (D-597). ``PACHA_NOTARIES`` lists the notaries of this version.
"""

import datetime as dt
import enum
import secrets
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Self

import requests
from cryptography import x509
from rfc3161_client import (
    PKIStatus,
    VerificationError,
    VerifierBuilder,
    decode_timestamp_response,
)

from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters import notary_roots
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


class RootSource(enum.StrEnum):
    """Where the release took a notary's trust root from."""

    MOZILLA_LIST = "Mozilla's list of roots"
    """The list of roots that Mozilla keeps and certifi carries."""

    NOTARY_SITE = "the notary's own site"
    """The notary's own publication, for a root that Mozilla's list lacks."""


@dataclass(frozen=True, slots=True)
class ListedNotary:
    """One notary of PACHA's list: where PACHA asks it, and the root its stamps chain to.

    Attributes:
        name: The name under which the notary's stamps travel in record files.
        address: The URL to which PACHA posts each request.
        root: The certificate that the notary's certificate must chain to.
        root_sha256: The SHA-256 of the root in DER, in hexadecimal, which a reader compares
            with the root's source.
        source: Where the release took the root from.
    """

    name: str
    address: str
    root: x509.Certificate
    root_sha256: str
    source: RootSource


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

    @property
    def address(self) -> str:
        """The notary's URL, to which PACHA posts each request."""
        return self._address

    @property
    def roots(self) -> tuple[x509.Certificate, ...]:
        """The certificates that the notary's certificate must chain to."""
        return tuple(self._roots)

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
            # Four notaries of D-371's list send their certificates out of DER order, which
            # rfc3161-client refuses. No signature covers that order (RFC 5652, 5.4).
            response = decode_timestamp_response(in_der_order(content))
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

    @classmethod
    def from_table(cls, table: Sequence[ListedNotary]) -> Self:
        """Trust the root of each notary of a table, under the notary's name.

        Args:
            table: The notaries, such as ``PACHA_NOTARIES``.

        Returns:
            The checker.
        """
        return cls({notary.name: [notary.root] for notary in table})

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
            # Anyone may reorder a stored stamp's certificates without breaking its signature,
            # so their order must never decide whether the stamp checks (D-599).
            response = decode_timestamp_response(in_der_order(answer.response))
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

    @classmethod
    def from_table(cls, table: Sequence[ListedNotary], stopwatch: Stopwatch) -> Self:
        """Ask the notaries of a table in its order, each under its own root.

        The core makes one list for the whole process, so the pause of 15 seconds holds for
        every exchange that the process runs (D-371).

        Args:
            table: The notaries in their order of preference, such as ``PACHA_NOTARIES``.
            stopwatch: The counter that measures the 15 seconds.

        Returns:
            The list.
        """
        notaries = [Rfc3161Notary(notary.name, notary.address, [notary.root]) for notary in table]
        return cls(notaries, stopwatch)

    @property
    def notaries(self) -> tuple[TimeStampAuthority, ...]:
        """The notaries in the order in which the list asks them.

        Reading them asks no notary, so a test checks the process's one list without the
        network and without starting a pause of 15 seconds.
        """
        return self._notaries

    def stamp(self, file: RecordFile) -> list[StampAnswer]:
        """Ask two notaries to stamp a record file's fingerprint.

        Steps that call it: synchronise 7.

        Args:
            file: The record file to stamp.

        Returns:
            One answer per notary that stamped, at most two; none when no notary answered.
        """
        return self.stamp_fingerprint(file.fingerprint)

    def stamp_fingerprint(
        self, fingerprint: Fingerprint, besides: frozenset[str] = frozenset()
    ) -> list[StampAnswer]:
        """Ask two notaries to stamp a fingerprint.

        Args:
            fingerprint: The SHA-256 to stamp, in hexadecimal.
            besides: The notaries whose stamps the file already holds, by name. The list skips
                them, so a file with Sectigo's stamp asks the next notary for the second
                (UC-10 E11.2, D-597).

        Returns:
            One answer per notary that stamped, at most two less the notaries ``besides``
            names; none when no notary answered, and the file then goes up stamp pending.
        """
        answers: list[StampAnswer] = []
        wanted = STAMPS_PER_FILE - len(besides)
        for position, notary in enumerate(self._notaries):
            if len(answers) >= wanted:
                break
            if notary.name in besides:
                continue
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


_CERTIFICATE_SET: Final = ((0, 0x30), (1, 0x30), (1, 0xA0), (0, 0x30), (3, 0xA0))
"""The way from an answer's first byte to its certificates: one position and tag per level.

The levels are the TimeStampResp, its TimeStampToken, the token's content, the SignedData, and
the SignedData's fourth field, the certificates (RFC 3161, 2.4.2; RFC 5652, 5.1).
"""


@dataclass(frozen=True, slots=True)
class _Element:
    """Where one DER element lies in the answer.

    Attributes:
        tag: The element's first byte.
        start: The position of its tag.
        content: The position of its first byte of content.
        end: The position after its last byte.
    """

    tag: int
    start: int
    content: int
    end: int


def in_der_order(answer: bytes) -> bytes:
    """Put the certificates of a notary's answer in DER order, and change nothing else.

    DER writes the members of a SET OF in ascending order of their encodings (X.690, 11.6), and
    rfc3161-client refuses an answer whose certificates break that order. No signature covers
    the certificates' order, so the answer keeps its stamp and its signature (RFC 5652, 5.4).
    Each certificate keeps its bytes, and the answer keeps its length.

    Args:
        answer: The notary's answer, a TimeStampResp in DER.

    Returns:
        The answer with its certificates in DER order. An answer without certificates, or one
        that does not split into DER elements, comes back unchanged, so that rfc3161-client
        judges it.
    """
    start, end = 0, len(answer)
    for position, tag in _CERTIFICATE_SET:
        elements = _elements(answer, start, end)
        if elements is None or len(elements) <= position or elements[position].tag != tag:
            return answer
        start, end = elements[position].content, elements[position].end
    certificates = _elements(answer, start, end)
    if certificates is None:
        return answer
    ordered = sorted(answer[element.start : element.end] for element in certificates)
    return answer[:start] + b"".join(ordered) + answer[end:]


def _elements(data: bytes, start: int, end: int) -> list[_Element] | None:
    """Split the bytes from start to end into DER elements, or give None if they do not split."""
    elements: list[_Element] = []
    while start < end:
        element = _element(data, start, end)
        if element is None:
            return None
        elements.append(element)
        start = element.end
    return elements


def _element(data: bytes, start: int, end: int) -> _Element | None:
    """Read the element whose tag lies at start, or give None if it does not end by end."""
    if end - start < 2:  # noqa: PLR2004  # A tag and a length take two bytes at least.
        return None
    tag, size = data[start], data[start + 1]
    content = start + 2
    if size & 0x80:
        # A long length counts its own bytes in its low seven bits (X.690, 8.1.3.5). A count of
        # zero marks BER's indefinite length, which DER forbids (X.690, 10.1).
        count = size & 0x7F
        if not count:
            return None
        content += count
        size = int.from_bytes(data[start + 2 : content], "big")
    if content + size > end:
        return None
    return _Element(tag, start, content, content + size)


PACHA_NOTARIES: Final = (
    ListedNotary(
        name="Sectigo",
        address="http://timestamp.sectigo.com",
        root=x509.load_pem_x509_certificate(notary_roots.USERTRUST_RSA),
        root_sha256="e793c9b02fd8aa13e21c31228accb08119643b749c898964b1746d46c3d4cbd2",
        source=RootSource.MOZILLA_LIST,
    ),
    ListedNotary(
        name="Certum",
        address="http://time.certum.pl",
        root=x509.load_pem_x509_certificate(notary_roots.CERTUM_TRUSTED_NETWORK_CA_2),
        root_sha256="b676f2eddae8775cd36cb0f63cd1d4603961f49e6265ba013a2f0307b6d0b804",
        source=RootSource.MOZILLA_LIST,
    ),
    ListedNotary(
        name="DigiCert",
        address="http://timestamp.digicert.com",
        root=x509.load_pem_x509_certificate(notary_roots.DIGICERT_TRUSTED_ROOT_G4),
        root_sha256="552f7bdcf1a7af9e6ce672017f4f12abf77240c78e761ac203d1d9d20ac89988",
        source=RootSource.MOZILLA_LIST,
    ),
    ListedNotary(
        name="GlobalSign",
        address="http://timestamp.globalsign.com/tsa/r6advanced1",
        root=x509.load_pem_x509_certificate(notary_roots.GLOBALSIGN_ROOT_R6),
        root_sha256="2cabeafe37d06ca22aba7391c0033d25982952c453647349763a3ab5ad6ccf69",
        source=RootSource.MOZILLA_LIST,
    ),
    ListedNotary(
        name="SSL.com",
        address="http://ts.ssl.com",
        root=x509.load_pem_x509_certificate(notary_roots.SSL_COM_ROOT_RSA),
        root_sha256="85666a562ee0be5ce925c1d8890a6f76a87ec16d4d7d5f29ea7419cf20123b69",
        source=RootSource.MOZILLA_LIST,
    ),
    ListedNotary(
        name="FreeTSA",
        address="https://freetsa.org/tsr",
        root=x509.load_pem_x509_certificate(notary_roots.FREETSA_ROOT),
        root_sha256="a6379e7cecc05faa3cbf076013d745e327bbbaa38c0b9af22469d4701d18aabc",
        source=RootSource.NOTARY_SITE,
    ),
)
"""The notaries of this version, in their order of preference (D-371).

Sectigo and Certum come first, and DigiCert, GlobalSign, SSL.com and FreeTSA are the backups,
as D-371 orders them. A later version adds or drops a notary with one row here (C13 of D-1066).
Each address is the one its notary publishes. Most are plain HTTP, which is enough, because the
notary signs its answer and the check reads only the signed stamp.
"""
