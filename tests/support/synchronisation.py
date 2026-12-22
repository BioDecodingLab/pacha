"""Fakes of the outside services of Synchronisation and membership, and the local services.

Each fake stands behind one protocol of ``pacha.synchronisation.ports`` and keeps its state in
memory for one test (C12 of D-1066). The contract tests in
``tests/integration/synchronisation/`` run the same tests on each fake and on its adapter, so a
fake that drifts from its adapter fails there. The local services give the adapters a real
counterpart on the loopback address: a notary that OpenSSL runs, and a web server that states
its time (D-1119).
"""

import datetime as dt
import shutil
import socket
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Final, Protocol

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from keyring.backend import KeyringBackend
from keyring.backends import fail
from keyring.errors import PasswordDeleteError

from pacha.local_api.loopback import bind_loopback_socket
from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.enumerations import DiskLockAdvice, DiskLockState, FieldReaders
from pacha.shared_kernel.identifiers import ComputerKeyId, ObservationFieldId, RecordId
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.domain import RecordFile, StampAnswer
from pacha.synchronisation.ports import (
    ClockErrorStore,
    CloudStore,
    CloudStoreError,
    CloudStoreUnreachableError,
    ComputerClock,
    DiskLockPort,
    InterfaceLocale,
    NotaryError,
    OrganisationFolderStore,
    ServerTime,
    Stopwatch,
    StoredFile,
    StoredFileMissingError,
    TimeSourceError,
    TimeStampAuthority,
)

FAKE_ANSWER_PREFIX: Final = b"fake stamp of "


@dataclass
class FakeCloudStore(CloudStore):
    """Keeps the cloud store's files in memory, by path.

    Attributes:
        files: Each file's bytes under its path.
        folders: Every folder that exists, each by its path, the folders above a file included.
        unreachable: True to make every call fail as a store without network does.
        writes_allowed: How many writes still succeed before the store refuses the next one; None
            for no limit. A test sets it to cut a founding between two of its writes.
        allows_sharing_lock: True for a storage that lets a program switch «editors can share» off,
            as Google Drive does; False for one that does not.
        sharing_locked: The folders on which a call switched «editors can share» off.
    """

    files: dict[str, bytes] = field(default_factory=dict)
    folders: set[str] = field(default_factory=set)
    unreachable: bool = False
    writes_allowed: int | None = None
    allows_sharing_lock: bool = True
    sharing_locked: set[str] = field(default_factory=set)

    def write_file(self, path: str, content: bytes) -> None:
        """Put a whole file at a path, replacing any file there.

        Args:
            path: The file's path.
            content: The file's bytes.

        Raises:
            CloudStoreError: When the store is set to refuse this write.
        """
        self._answer()
        self._take_a_write()
        self._add_folders(path.rpartition("/")[0])
        self.files[path] = content

    def make_folder(self, path: str) -> None:
        """Create a folder with the folders above it; a folder that exists stays as it is.

        Args:
            path: The folder's path.

        Raises:
            CloudStoreError: When the store is set to refuse this write.
        """
        self._answer()
        self._take_a_write()
        self._add_folders(path)

    def make_folders(self, parent: str, names: Sequence[str]) -> None:
        """Create a folder of each name under a parent, with «editors can share» off if allowed.

        Each folder takes one write, so a store set to refuse a write may stop between two.

        Args:
            parent: The path of the folder that holds the new ones.
            names: The names of the new folders.

        Raises:
            CloudStoreError: When the store is set to refuse this write.
        """
        for name in names:
            path = f"{parent}/{name}"
            self._answer()
            self._take_a_write()
            self._add_folders(path)
            if self.allows_sharing_lock:
                self.sharing_locked.add(path)

    def remove_folder(self, path: str) -> None:
        """Remove a folder with everything under it; a folder that does not exist stays absent.

        Args:
            path: The folder's path.
        """
        self._answer()
        prefix = path.rstrip("/") + "/"
        self.files = {p: c for p, c in self.files.items() if not p.startswith(prefix)}
        self.folders = {f for f in self.folders if f != path and not f.startswith(prefix)}
        self.sharing_locked = {
            f for f in self.sharing_locked if f != path and not f.startswith(prefix)
        }

    def read_file(self, path: str) -> bytes:
        """Give the bytes of the file at a path.

        Args:
            path: The file's path.

        Returns:
            The file's bytes.

        Raises:
            StoredFileMissingError: When no file lies at the path.
        """
        self._answer()
        if path not in self.files:
            raise StoredFileMissingError(path)
        return self.files[path]

    def list_files(self, folder: str) -> list[StoredFile]:
        """Give every file under a folder, ordered by path.

        Args:
            folder: The folder's path.

        Returns:
            Each file with its path and size.
        """
        self._answer()
        prefix = folder.rstrip("/") + "/"
        return [
            StoredFile(path=path, size=len(content))
            for path, content in sorted(self.files.items())
            if path.startswith(prefix)
        ]

    def list_folders(self, folder: str) -> list[str]:
        """Give the names of the folders directly inside a folder, in order.

        Args:
            folder: The folder's path; empty for the store's root.

        Returns:
            The names, without the folder's path.

        Raises:
            StoredFileMissingError: When no folder lies at the path.
        """
        self._answer()
        parent = "/".join(part for part in folder.split("/") if part)
        if parent and parent not in self.folders:
            raise StoredFileMissingError(folder)
        prefix = f"{parent}/" if parent else ""
        return sorted(
            path.removeprefix(prefix)
            for path in self.folders
            if path.startswith(prefix) and "/" not in path.removeprefix(prefix)
        )

    def remove_file(self, path: str) -> None:
        """Remove the file at a path.

        Args:
            path: The file's path.

        Raises:
            StoredFileMissingError: When no file lies at the path.
        """
        self._answer()
        if self.files.pop(path, None) is None:
            raise StoredFileMissingError(path)

    def _answer(self) -> None:
        if self.unreachable:
            message = "the fake cloud store is set to be unreachable"
            raise CloudStoreUnreachableError(message)

    def _take_a_write(self) -> None:
        if self.writes_allowed is None:
            return
        if self.writes_allowed == 0:
            message = "the fake cloud store is set to refuse this write"
            raise CloudStoreError(message)
        self.writes_allowed -= 1

    def _add_folders(self, path: str) -> None:
        parts = [part for part in path.split("/") if part]
        for end in range(1, len(parts) + 1):
            self.folders.add("/".join(parts[:end]))


@dataclass
class FakeNotary(TimeStampAuthority):
    """A notary that stamps with the time of a trusted clock, or stays silent.

    Attributes:
        notary_name: The name by which the list names this notary.
        clock: The clock whose time the stamps carry.
        silent: True to make the notary fail as one that does not answer.
        asked: Each fingerprint that the notary was asked to stamp, in order.
    """

    notary_name: str
    clock: TrustedClock
    silent: bool = False
    asked: list[Fingerprint] = field(default_factory=list)

    @property
    def name(self) -> str:
        """The name by which the list names this notary."""
        return self.notary_name

    def stamp_fingerprint(self, fingerprint: Fingerprint) -> StampAnswer:
        """Stamp a fingerprint with the clock's time.

        Args:
            fingerprint: The SHA-256 to stamp, in hexadecimal.

        Returns:
            An answer whose response names the fingerprint.

        Raises:
            ValueError: When the fingerprint is not 64 hexadecimal characters.
            NotaryError: When the notary is silent.
        """
        self.asked.append(fingerprint)
        digest = bytes.fromhex(fingerprint)
        if len(digest) != 32:  # A SHA-256 holds 32 bytes, as the adapter checks.
            message = f"a fingerprint holds 32 bytes, not {len(digest)}"
            raise ValueError(message)
        if self.silent:
            message = f"the fake notary {self.notary_name} is silent"
            raise NotaryError(message)
        return StampAnswer(
            notary=self.notary_name,
            stamped_at=self.clock.now(),
            response=FAKE_ANSWER_PREFIX + digest,
        )


@dataclass
class FakeServerTime(ServerTime):
    """A web storage that states a set time, or no time at all.

    Attributes:
        stated: The time to state, or None to fail as a storage that does not answer.
    """

    stated: dt.datetime | None

    def server_time(self) -> dt.datetime:
        """State the set time.

        Returns:
            The set time, in UTC.

        Raises:
            TimeSourceError: When no time is set.
        """
        if self.stated is None:
            message = "the fake web storage states no time"
            raise TimeSourceError(message)
        return self.stated.astimezone(dt.UTC)


@dataclass
class FakeComputerClock(ComputerClock):
    """The computer's own clock, showing whatever time its user set.

    Attributes:
        shown: The time that the clock shows, with a zone.
    """

    shown: dt.datetime

    def reading(self) -> dt.datetime:
        """Give the time that the test set.

        Returns:
            The shown time, in UTC.
        """
        return self.shown.astimezone(dt.UTC)


@dataclass
class FakeClockErrors(ClockErrorStore):
    """Keeps the error of the computer's clock in memory, as the module's file keeps it.

    Attributes:
        kept: The error that the last check kept, or None before any check.
        measured_at: The trusted time of that check, or None before any check.
    """

    kept: dt.timedelta | None = None
    measured_at: dt.datetime | None = None

    def keep(self, error: dt.timedelta, measured_at: dt.datetime) -> None:
        """Replace the kept error.

        Args:
            error: How far the trusted time lies ahead of the computer's clock.
            measured_at: The trusted time of the check.
        """
        self.kept, self.measured_at = error, measured_at

    def last(self) -> dt.timedelta | None:
        """Give the kept error.

        Returns:
            The error, or None before any check.
        """
        return self.kept


@dataclass
class FakeFieldReaders:
    """A fake of Annotation's ``FieldView`` for the folder rule: who may read each field.

    Attributes:
        of: The readers of each field that this computer holds; any other field is unknown.
    """

    of: dict[ObservationFieldId, FieldReaders] = field(default_factory=dict)

    def readers_of(self, field: ObservationFieldId) -> FieldReaders | None:
        """Give a field's readers, or None for a field that this computer does not hold.

        Args:
            field: The field that an answer names.

        Returns:
            The readers that the test set.
        """
        return self.of.get(field)


class EveryFieldVersionCounts:
    """A fake of Annotation's ``FieldView`` for the third folder, which counts every version."""

    def version_counts(self, version: RecordId) -> bool:
        """Count every version; a test of a refused version reads Annotation's real view."""
        del version  # Every version counts here, so the version itself decides nothing.
        return True


@dataclass
class FakeOrganisationFolders(OrganisationFolderStore):
    """Keeps the path of the organisation's folder in memory, and counts each write.

    Attributes:
        root: The kept path, or None.
        founder_key: The founder's public key that a sign-up kept with the path, or None.
        writes: How many times a caller kept or forgot a path.
    """

    root: str | None = None
    founder_key: bytes | None = None
    writes: int = 0

    def keep(self, root: str, founder_key: bytes | None = None) -> None:
        """Keep a path in place of the one kept before.

        Args:
            root: The path of «PACHA · name» from the store's root.
            founder_key: The public part of the founder's first key, or None.
        """
        self.founder_key = founder_key
        self.root = root
        self.writes += 1

    def forget(self) -> None:
        """Forget the kept path."""
        self.root = None
        self.writes += 1

    def last(self) -> str | None:
        """Give the kept path.

        Returns:
            The path, or None when none is kept.
        """
        return self.root


@dataclass
class FakeStopwatch(Stopwatch):
    """A stopwatch that moves only when the test moves it.

    Attributes:
        reading: The seconds that ``seconds`` gives.
    """

    reading: float = 0.0

    def seconds(self) -> float:
        """Give the reading that the test set.

        Returns:
            The reading.
        """
        return self.reading

    def advance(self, seconds: float) -> None:
        """Move the stopwatch forward, as time passes.

        Args:
            seconds: How far to move; a stopwatch never goes back.

        Raises:
            ValueError: When the step is negative.
        """
        if seconds < 0:
            message = f"a stopwatch never goes back, so a step of {seconds} s is refused"
            raise ValueError(message)
        self.reading += seconds


@dataclass
class FakeDiskLock(DiskLockPort):
    """A disk whose lock the test sets.

    Attributes:
        lock: The state that the fake reports.
    """

    lock: DiskLockState = DiskLockState.NOT_LOCKED
    offered: DiskLockAdvice = DiskLockAdvice.BIT_LOCKER

    def offered_lock(self) -> DiskLockAdvice:
        """Give the lock that the test says this computer's system offers.

        Returns:
            The lock that the test set; BitLocker by default.
        """
        return self.offered

    def is_locked(self, this_computer: ComputerKeyId) -> bool:
        """Tell whether the disk is locked.

        Args:
            this_computer: This computer's key; the fake reads no key.

        Returns:
            True when the test set the disk locked.
        """
        del this_computer
        return self.lock is DiskLockState.LOCKED

    def state(self) -> DiskLockState:
        """Give the state that the test set.

        Returns:
            The disk's lock state.
        """
        return self.lock


class InMemoryKeyring(KeyringBackend):
    """A keyring backend that keeps its passwords in memory, for one test only.

    keyring ships no such backend, and the computer's own secure store must stay untouched by
    the tests, so the adapter of the secure store runs on this one.
    """

    priority = 1.0

    def __init__(self) -> None:
        """Start with no password."""
        super().__init__()  # type: ignore[no-untyped-call]  # keyring gives this constructor no types.
        self.passwords: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        """Give the password kept for a service and a user name.

        Args:
            service: The service's name.
            username: The user name.

        Returns:
            The password, or None when none is kept.
        """
        return self.passwords.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        """Keep a password for a service and a user name.

        Args:
            service: The service's name.
            username: The user name.
            password: The password.
        """
        self.passwords[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        """Remove a password, as keyring's backends do.

        Args:
            service: The service's name.
            username: The user name.

        Raises:
            PasswordDeleteError: When no password is kept, as every backend of keyring raises.
        """
        if self.passwords.pop((service, username), None) is None:
            raise PasswordDeleteError(username)


def keyring_without_a_backend() -> KeyringBackend:
    """Give keyring's fail backend, which raises NoKeyringError at every act.

    keyring falls back to it on a computer where it finds no secure store, such as a Linux
    computer that runs no Secret Service.
    """
    return fail.Keyring()  # type: ignore[no-untyped-call]  # keyring gives this constructor no types.


def record_file_with(folder: SharedFolder, fingerprint: Fingerprint) -> RecordFile:
    """Make a record file that holds only a folder and a fingerprint.

    RecordFile gets its constructor with the task of synchronise, which writes its content; the
    notaries read only its fingerprint, so the tests set the two attributes themselves.

    Args:
        folder: The file's folder.
        fingerprint: The file's fingerprint.

    Returns:
        The record file.
    """
    file = object.__new__(RecordFile)
    file.folder = folder
    file.fingerprint = fingerprint
    return file


@dataclass(frozen=True, slots=True)
class LocalNotary:
    """A notary that OpenSSL runs on the loopback address, with its own trust root.

    Attributes:
        address: The URL to which a client posts its requests.
        root: The certificate that the notary's certificate chains to.
        carried: The certificates that each answer carries, in DER, in the order they arrive.
    """

    address: str
    root: x509.Certificate
    carried: tuple[bytes, ...]


type Reply = Callable[[bytes], tuple[int, bytes]]
"""Turns a request's body into a status and a body to answer."""


@contextmanager
def local_notary(
    folder: Path, reply: Reply | None = None, *, chain: bool = False
) -> Iterator[LocalNotary]:
    """Run a notary under RFC 3161 on the loopback address, for one test.

    OpenSSL's «ts -reply» signs each answer with a certificate made for the test, so the
    adapter meets a real notary's form without the network (Full Stack Testing, Ch. 3).

    Args:
        folder: The test's own folder, which receives the notary's keys and files.
        reply: A different answer to give instead of OpenSSL's, such as a refusal.
        chain: Whether an intermediate certificate stands between the root and the notary, and
            each answer carries the notary's, the intermediate's and the root's certificates
            out of DER order, as four public notaries send them.

    Yields:
        The notary's address, trust root and carried certificates.

    Raises:
        RuntimeError: When OpenSSL is missing from the PATH.
    """
    openssl = shutil.which("openssl")
    if openssl is None:
        message = "the local notary needs OpenSSL on the PATH"
        raise RuntimeError(message)
    folder.mkdir(parents=True, exist_ok=True)
    root, carried = _write_notary_files(folder, chain=chain)

    def stamp(query: bytes) -> tuple[int, bytes]:
        (folder / "query.tsq").write_bytes(query)
        done = subprocess.run(  # noqa: S603  # The test's own OpenSSL, with fixed arguments.
            [
                openssl,
                "ts",
                "-reply",
                "-config",
                str(folder / "notary.cnf"),
                "-queryfile",
                str(folder / "query.tsq"),
                "-out",
                str(folder / "reply.tsr"),
            ],
            capture_output=True,
            check=False,
        )
        if done.returncode != 0:
            # The adapter reports only the status, so the failing test's report carries OpenSSL's
            # own message, which names the file or the line that it refused (D-1119).
            sys.stderr.write(done.stderr.decode(errors="replace"))
            return 500, done.stderr
        return 200, (folder / "reply.tsr").read_bytes()

    with serve_http("POST", reply or stamp) as address:
        yield LocalNotary(address=address, root=root, carried=carried)


@contextmanager
def web_time_server(stated: str | None) -> Iterator[str]:
    """Run a web server that answers every HEAD request with a set «Date» header.

    Args:
        stated: The header's text, or None for a reply without the header.

    Yields:
        The server's address.
    """

    def answer(_: bytes) -> tuple[int, bytes]:
        return 401, b""

    with serve_http("HEAD", answer, date=stated) as address:
        yield address


class NtpReplyWriter(Protocol):
    """What ``ntp_server`` needs of a reply: its bytes for one query.

    A test that wants another reply than ``NtpReply`` writes a class that has this method and
    needs no parent class (C11 and C12 of D-1066).
    """

    def to_bytes(self, query: bytes) -> bytes:
        """Write the reply to one query.

        Args:
            query: The client's query, whose transmit stamp the reply returns.

        Returns:
            The reply's bytes.
        """


@dataclass(frozen=True)
class NtpReply:
    """What a loopback time server puts in its reply, field by field (RFC 4330, §4).

    Attributes:
        instant: The server's time when it sends the reply, its transmit stamp.
        held: How long the server held the query, which sets its receive stamp that much earlier;
            a negative hold sets it later.
        stratum: The server's distance from a reference clock; 0 refuses the query.
        leap: The leap indicator; 3 says that the server's clock is not synchronised.
        mode: The mode; 4 is a server's reply.
        echo: True to return the query's number, as a server does; False to send another.
        length: The bytes to send; fewer than 48 make a reply too short to read.
    """

    instant: dt.datetime
    held: dt.timedelta = dt.timedelta(0)
    stratum: int = 2
    leap: int = 0
    mode: int = 4
    echo: bool = True
    length: int = 48

    def to_bytes(self, query: bytes) -> bytes:
        """Write the reply to one query.

        Args:
            query: The client's query, whose transmit stamp the reply returns.

        Returns:
            The reply's bytes.
        """
        origin = query[40:48] if self.echo else bytes(8)
        head = bytes([(self.leap << 6) | (4 << 3) | self.mode, self.stratum]) + bytes(22)
        received, sent = _ntp_stamp(self.instant - self.held), _ntp_stamp(self.instant)
        return (head + origin + received + sent)[: self.length]


def _ntp_stamp(instant: dt.datetime) -> bytes:
    """Write an instant as a timestamp of RFC 4330, its count of seconds folded into 32 bits."""
    seconds = (instant - dt.datetime(1900, 1, 1, tzinfo=dt.UTC)).total_seconds()
    whole = int(seconds)
    return (whole % 2**32).to_bytes(4) + int((seconds - whole) * 2**32).to_bytes(4)


@contextmanager
def ntp_server(reply: NtpReplyWriter | None) -> Iterator[int]:
    """Run a time server on the loopback address that answers every query with a set reply.

    Args:
        reply: The reply to send, or None for a server that reads queries and never answers.

    Yields:
        The server's UDP port on 127.0.0.1.
    """
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.bind(("127.0.0.1", 0))
    udp.settimeout(0.05)
    stop = threading.Event()

    def answer() -> None:
        while not stop.is_set():
            try:
                query, client = udp.recvfrom(1024)
            except TimeoutError:
                continue
            if reply is not None:
                udp.sendto(reply.to_bytes(query), client)

    thread = threading.Thread(target=answer, daemon=True)
    thread.start()
    try:
        yield int(udp.getsockname()[1])
    finally:
        stop.set()
        thread.join()
        udp.close()


def http_date(instant: dt.datetime) -> str:
    """Write an instant as HTTP writes the «Date» header.

    Args:
        instant: The instant, with a zone.

    Returns:
        The header's text, in GMT.
    """
    return format_datetime(instant.astimezone(dt.UTC), usegmt=True)


@contextmanager
def serve_http(method: str, reply: Reply, date: str | None = None) -> Iterator[str]:
    """Run a web server on the loopback address that answers one method with a reply function.

    Args:
        method: The HTTP method to answer, such as «POST»; the server refuses the others.
        reply: The function that turns a request's body into a status and a body.
        date: The text of a «Date» header to send, or None for no header.

    Yields:
        The server's address, ending in «/».
    """

    class _Handler(BaseHTTPRequestHandler):
        def answer(self) -> None:
            size = int(self.headers.get("Content-Length", "0"))
            status, body = reply(self.rfile.read(size))
            self.send_response_only(status)
            if date is not None:
                self.send_header("Date", date)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002  # pylint: disable=redefined-builtin  # http.server names it.
            # The tests read the answers, not the server's log.
            del format, args

    # http.server finds the handler of a method by its name, such as do_POST.
    setattr(_Handler, f"do_{method}", _Handler.answer)
    bound = bind_loopback_socket()
    server = HTTPServer(bound.getsockname(), _Handler, bind_and_activate=False)
    server.socket.close()
    server.socket = bound
    server.server_activate()
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = bound.getsockname()[:2]
    try:
        yield f"http://{host}:{port}/"
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def _write_notary_files(folder: Path, *, chain: bool) -> tuple[x509.Certificate, tuple[bytes, ...]]:
    now = dt.datetime.now(dt.UTC)
    root_key = ec.generate_private_key(ec.SECP256R1())
    root_name = "Invented test root"
    root = _authority(root_name, root_key.public_key(), root_name, root_key, now)
    issuer_name, issuer, issuer_key = root_name, root, root_key
    if chain:
        issuer_name, issuer_key = (
            "Invented test intermediate",
            ec.generate_private_key(ec.SECP256R1()),
        )
        issuer = _authority(issuer_name, issuer_key.public_key(), root_name, root_key, now)
    notary_key = ec.generate_private_key(ec.SECP256R1())
    notary = (
        _certificate("Invented test notary", issuer_name, notary_key.public_key(), now)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(_key_usage(sign_certificates=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.TIME_STAMPING]), critical=True)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()),
            critical=False,
        )
        .sign(issuer_key, hashes.SHA256())
    )
    # OpenSSL writes the notary's certificate first and the «certs» file after it, in the file's
    # order. The file holds the other two in descending order, so the three never stand in DER's
    # ascending order, whichever bytes the random keys give.
    others = sorted((issuer, root), key=_der, reverse=True) if chain else []
    (folder / "chain.pem").write_bytes(
        b"".join(other.public_bytes(serialization.Encoding.PEM) for other in others)
    )
    carried = tuple(_der(certificate) for certificate in (notary, *others))
    (folder / "notary.crt").write_bytes(notary.public_bytes(serialization.Encoding.PEM))
    (folder / "notary.key").write_bytes(
        notary_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    (folder / "serial").write_text("01\n", encoding="ascii")
    # OpenSSL reads a backslash of its configuration as an escape, so a Windows path must use
    # «/», which Windows accepts as well (D-1119).
    place = folder.as_posix()
    (folder / "notary.cnf").write_text(
        "\n".join(
            [
                "[ tsa ]",
                "default_tsa = notary",
                "[ notary ]",
                f"serial = {place}/serial",
                f"signer_cert = {place}/notary.crt",
                f"signer_key = {place}/notary.key",
                "signer_digest = sha256",
                "default_policy = 1.3.6.1.4.1.32473.1",
                # SHA3-256 lets an abuser test ask for a stamp under another hash (D-1092).
                "digests = sha256, sha3-256",
                "accuracy = secs:1",
                "ess_cert_id_alg = sha256",
                f"certs = {place}/chain.pem" if chain else "",
                "",
            ]
        ),
        encoding="ascii",
    )
    return root, carried


def _authority(
    subject: str,
    key: ec.EllipticCurvePublicKey,
    issuer: str,
    issuer_key: ec.EllipticCurvePrivateKey,
    now: dt.datetime,
) -> x509.Certificate:
    """Make a certificate that may sign other certificates, as a root or an intermediate does."""
    return (
        _certificate(subject, issuer, key, now)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(_key_usage(sign_certificates=True), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key), critical=False)
        .sign(issuer_key, hashes.SHA256())
    )


def _der(certificate: x509.Certificate) -> bytes:
    return certificate.public_bytes(serialization.Encoding.DER)


def _certificate(
    subject: str, issuer: str, key: ec.EllipticCurvePublicKey, now: dt.datetime
) -> x509.CertificateBuilder:
    def name(common: str) -> x509.Name:
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common)])

    return (
        x509.CertificateBuilder()
        .subject_name(name(subject))
        .issuer_name(name(issuer))
        .public_key(key)
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(days=1))
        .not_valid_after(now + dt.timedelta(days=1))
    )


def _key_usage(*, sign_certificates: bool) -> x509.KeyUsage:
    return x509.KeyUsage(
        digital_signature=not sign_certificates,
        content_commitment=False,
        key_encipherment=False,
        data_encipherment=False,
        key_agreement=False,
        key_cert_sign=sign_certificates,
        crl_sign=sign_certificates,
        encipher_only=False,
        decipher_only=False,
    )


@dataclass
class FakeInterfaceLocale(InterfaceLocale):
    """A computer whose interface language the test sets.

    Attributes:
        name: The locale's name that the fake reports, in any form a system gives, or None for
            a system that names none.
    """

    name: str | None = "en_US"

    def __call__(self) -> str | None:
        """Give the name that the test set.

        Returns:
            The locale's name.
        """
        return self.name


class CommandAnswers:
    """A runner of system commands that answers each command by its name and records every call.

    The adapters that read a system setting take their runner as an argument, so a test plugs
    this one in and each system's case runs on any computer (C12 of D-1066).

    Attributes:
        answers: The output to give for each command's name; a name that is absent, or whose
            answer is None, makes the command fail as a missing one does.
        run: Every command that the adapter ran, each as its list of arguments.
    """

    def __init__(self, answers: dict[str, str | None]) -> None:
        """Set the answers.

        Args:
            answers: The output to give for each command's name.
        """
        self.answers = answers
        self.run: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> str | None:
        """Record the command and give its set answer.

        Args:
            arguments: The command's name and its arguments.

        Returns:
            The answer set for the command's name, or None.
        """
        self.run.append(list(arguments))
        return self.answers.get(arguments[0])
