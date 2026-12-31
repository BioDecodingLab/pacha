"""The adapter that writes a package into a folder, whole, and locks it with a password.

A package reaches the destination only whole. The adapter copies it into a hidden folder beside
its final place and renames the folder once the copy is complete, so a full disk or a stop in the
middle leaves nothing under the package's name (UC-11 E6, B1 of ``export_package``). A package
that carries exact places or the files of media showing people is encrypted as it is copied, so
no plain copy of it reaches the destination: each file is sealed with AES-256-GCM under a key that
scrypt derives from the coordinator's password, and the folder's name and its sidecar carry the
mark «interno» (UC-11 E2.2; D-951, D-1005).

The lock decides the following points beyond the design:

- A file is cut into chunks, each sealed on its own with a nonce that counts the chunks and a flag
  that marks the last one. A person who cuts the file short or reorders its chunks is found out,
  and no file has to fit in memory.
- The file's header names the chunk size and the cost of scrypt, so a reader needs no setting but
  the password, and a later raise of the cost leaves every earlier package readable (D-1093).
- One key locks every file of a package, and one salt makes it. Each file draws a random nonce
  prefix of 8 bytes, and a chunk's nonce adds its place in the file as 4 bytes. Two chunks under
  one key share a nonce only when two files draw one prefix, which a package of a million files
  does with a chance of about one in 37 million; a shared nonce would let a reader of the locked
  files learn the difference between two plain files.
"""

import contextlib
import errno
import json
import os
import shutil
import struct
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from pacha.publication.domain import ExportDestination
from pacha.publication.package import Mark, marks_of
from pacha.publication.staging import StagedPackage, Staging
from pacha.publication.standard import VERSION as CAMTRAP_DP_VERSION
from pacha.shared_kernel.dtos import (
    AnalysisInputFile,
    ExportedPackage,
    ExportRequest,
    ReleaseRecord,
)
from pacha.shared_kernel.enumerations import SamplingDesign

SIDECAR: Final = "pacha-package.json"
"""The file beside a package's own files that names its design, check and lock, never a place."""
LOCKED_SUFFIX: Final = ".pacha-enc"
"""The suffix that a locked file takes after its own name."""
CHUNK_SIZE: Final = 1024 * 1024
"""The bytes of plain text that one sealed chunk holds."""

_MAGIC: Final = b"PACHA-AES256-GCM\x01"
_SALT_SIZE: Final = 16
_PREFIX_SIZE: Final = 8
_COUNTER: Final = struct.Struct(">I")
_SIZE_FIELD: Final = struct.Struct(">I")
_COST_FIELDS = struct.Struct(">III")
_HEADER_SIZE: Final = len(_MAGIC) + _SALT_SIZE + _PREFIX_SIZE + _SIZE_FIELD.size + _COST_FIELDS.size
_TAG_SIZE: Final = 16
# No package of PACHA asks for more than 64 times the work of the default cost, so a header that
# does is no header of PACHA, and a reader refuses it before scrypt allocates the memory (D-951).
_MAX_WORK: Final = 2**24
_LAST: Final = b"last"
_MORE: Final = b"more"
_KEY_SIZE: Final = 32


@dataclass(frozen=True, slots=True)
class ScryptCost:
    """The three settings of scrypt that make a key, which a locked file names in its header.

    Attributes:
        n: The CPU and memory cost, a power of two.
        r: The block size.
        p: The parallelism.
    """

    n: int
    r: int
    p: int

    def __post_init__(self) -> None:
        """Refuse a cost that no package of PACHA ever asked for.

        Raises:
            ValueError: When a setting is below 1 or the work, n times r times p, passes the limit.
        """
        if min(self.n, self.r, self.p) < 1 or self.n * self.r * self.p > _MAX_WORK:
            message = f"a locked file asks for scrypt settings that PACHA never wrote: {self}"
            raise ValueError(message)


DEFAULT_COST: Final = ScryptCost(n=2**15, r=8, p=1)
"""The cost of scrypt that every new package takes: a password guess takes about a tenth of a
second on a laptop, so a stolen locked package resists a search of common passwords (D-951)."""


@dataclass(frozen=True, slots=True)
class PackageLock:
    """What locks the files of one package: the salt, the key that scrypt made, and its cost.

    A stopped export keeps this under the data folder's lock, so its retry locks the package
    without the password, which no file of PACHA holds (QA-0, D-951).

    Attributes:
        salt: The random salt that the locked files name in their headers.
        key: The AES-256 key that the salt, the cost and the password give.
        cost: The settings of scrypt.
    """

    salt: bytes = field(repr=False)
    key: bytes = field(repr=False)
    cost: ScryptCost

    @classmethod
    def of_password(cls, password: str) -> Self:
        """Make the lock of a password, with a new salt and the default cost.

        Args:
            password: The password the coordinator gave.

        Returns:
            The lock.
        """
        salt = os.urandom(_SALT_SIZE)
        return cls(salt, derive_key(password, salt, DEFAULT_COST), DEFAULT_COST)


def _folder_mark(marks: tuple[Mark, ...]) -> str:
    """Write the marks as a suffix that every file system accepts, with no colon or space."""
    words = [word for mark in marks for word in mark.value.replace(":", "").split()]
    return "-".join(dict.fromkeys(words))


def derive_key(password: str, salt: bytes, cost: ScryptCost) -> bytes:
    """Derive the AES-256 key of a password and a salt with scrypt.

    Args:
        password: The password the coordinator gave.
        salt: The random salt that the package's files carry.
        cost: The settings of scrypt, which the files of a package name in their headers.
            ``key_for`` reads them from a locked file.

    Returns:
        The 32-byte key.
    """
    kdf = Scrypt(salt=salt, length=_KEY_SIZE, n=cost.n, r=cost.r, p=cost.p)
    return kdf.derive(password.encode())


def key_for(path: Path, password: str) -> bytes:
    """Derive the key of a locked file from its password and the salt and cost in its header.

    Args:
        path: The locked file.
        password: The password the coordinator gave.

    Returns:
        The 32-byte key, which ``read_locked`` takes.

    Raises:
        ValueError: When the file is no locked file of PACHA.
    """
    header = _header_at(path)
    return derive_key(password, header.salt, header.cost)


def _nonce(prefix: bytes, counter: int) -> bytes:
    """Give the nonce of a chunk: the file's prefix and the chunk's place in the file.

    The counter takes 4 bytes, which number 4 billion chunks, or 4 pebibytes in one file.
    """
    return prefix + _COUNTER.pack(counter)


def lock_file(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # The header carries each setting that made the key.
    source: Path,
    target: Path,
    key: bytes,
    salt: bytes,
    *,
    cost: ScryptCost,
    chunk_size: int = CHUNK_SIZE,
) -> None:
    """Encrypt one file into ``target``, chunk by chunk.

    Args:
        source: The plain file.
        target: The locked file, which the call creates.
        key: The AES-256 key.
        salt: The salt that made the key, which the locked file carries for its reader.
        cost: The settings of scrypt that made the key, which the locked file carries too.
        chunk_size: The bytes of plain text in one sealed chunk.
    """
    prefix = os.urandom(_PREFIX_SIZE)
    sealer = AESGCM(key)
    with source.open("rb") as plain, target.open("wb") as locked:
        locked.write(
            _MAGIC
            + salt
            + prefix
            + _SIZE_FIELD.pack(chunk_size)
            + _COST_FIELDS.pack(cost.n, cost.r, cost.p)
        )
        chunk, counter = plain.read(chunk_size), 0
        while True:
            following = plain.read(chunk_size)
            # The flag is the chunk's associated data, so the last chunk cannot pass for another.
            flag = _MORE if following else _LAST
            locked.write(sealer.encrypt(_nonce(prefix, counter), chunk, flag))
            if not following:
                break
            chunk, counter = following, counter + 1


def read_salt(path: Path) -> bytes:
    """Read the salt that a locked file names in its header.

    Args:
        path: The locked file.

    Returns:
        The salt.

    Raises:
        ValueError: When the file is no locked file of PACHA.
    """
    return _header_at(path).salt


def read_cost(path: Path) -> ScryptCost:
    """Read the settings of scrypt that a locked file names in its header.

    Args:
        path: The locked file.

    Returns:
        The settings that made the file's key.

    Raises:
        ValueError: When the file is no locked file of PACHA, or names settings that PACHA never
            wrote.
    """
    return _header_at(path).cost


@dataclass(frozen=True, slots=True)
class _Header:
    """What the header of a locked file names."""

    salt: bytes
    prefix: bytes
    chunk_size: int
    cost: ScryptCost


def _header_at(path: Path) -> _Header:
    """Read and split the header of a locked file."""
    with path.open("rb") as locked:
        return _header_of(path, locked.read(_HEADER_SIZE))


def _header_of(path: Path, head: bytes) -> _Header:
    """Split a locked file's header into its salt, nonce prefix, chunk size and scrypt cost."""
    if len(head) < _HEADER_SIZE or not head.startswith(_MAGIC):
        message = f"{path.name} is no locked file of PACHA"
        raise ValueError(message)
    salt_end = len(_MAGIC) + _SALT_SIZE
    prefix_end = salt_end + _PREFIX_SIZE
    size_end = prefix_end + _SIZE_FIELD.size
    (chunk_size,) = _SIZE_FIELD.unpack(head[prefix_end:size_end])
    n, r, p = _COST_FIELDS.unpack(head[size_end:])
    return _Header(
        head[len(_MAGIC) : salt_end], head[salt_end:prefix_end], chunk_size, ScryptCost(n, r, p)
    )


def _unsealed(path: Path, key: bytes) -> Iterator[bytes]:
    """Open each chunk of a locked file in order, failing at the first that does not open."""
    with path.open("rb") as locked:
        header = _header_of(path, locked.read(_HEADER_SIZE))
        prefix = header.prefix
        opener = AESGCM(key)
        size = header.chunk_size + _TAG_SIZE
        counter, sealed = 0, locked.read(size)
        while True:
            following = locked.read(size)
            flag = _MORE if following else _LAST
            try:
                yield opener.decrypt(_nonce(prefix, counter), sealed, flag)
            except InvalidTag as error:
                message = f"{path.name} is damaged, cut short or locked with another password"
                raise ValueError(message) from error
            if not following:
                return
            sealed, counter = following, counter + 1


def read_locked(path: Path, key: bytes) -> bytes:
    """Open a locked file with its key.

    Args:
        path: The locked file.
        key: The key that ``derive_key`` gives for the file's salt and the password.

    Returns:
        The file's content.

    Raises:
        ValueError: When the file is no locked file of PACHA, is damaged or cut short, or the key
            is wrong.
    """
    return b"".join(_unsealed(path, key))


def _size(folder: Path, *, locked: bool) -> int:
    """Count the bytes that a folder's files take at the destination, locked or plain."""
    sizes = [path.stat().st_size for path in folder.rglob("*") if path.is_file()]
    if not locked:
        return sum(sizes)
    # A locked file adds its header, and a tag of 16 bytes to each chunk, an empty file included.
    return sum(size + _HEADER_SIZE + max(1, -(-size // CHUNK_SIZE)) * _TAG_SIZE for size in sizes)


def _copy_locked(source: Path, target: Path, lock: PackageLock) -> None:
    """Copy every file of a folder into another, each encrypted under the package's lock."""
    for path in sorted(item for item in source.rglob("*") if item.is_file()):
        locked = target / path.relative_to(source)
        locked = locked.with_name(locked.name + LOCKED_SUFFIX)
        locked.parent.mkdir(parents=True, exist_ok=True)
        lock_file(path, locked, lock.key, lock.salt, cost=lock.cost)


# A coordinator reads the free room as a drive shows it, in gigabytes of 1024^3 bytes, the unit that
# D-593 takes for the room that PACHA keeps free (annotation.domain.ROOM_FLOOR_BYTES).
_GIGABYTE: Final = 1024**3


def no_room_error(parent: Path, free: int, needed: int) -> OSError:
    """Make the error of a destination that cannot take a package, with the room in gigabytes.

    The message gives each size in gigabytes with one decimal, so the coordinator reads «the
    destination has 5.9 GB free and the package needs 14.0 GB» and can pick a drive with room
    (UC-11 E6.1). The error carries the code «no space left», which ``stopped_problem`` reads.

    Args:
        parent: The folder that was to hold the package.
        free: The bytes that the destination has free.
        needed: The bytes that the package needs.

    Returns:
        The error, to raise.
    """
    message = (
        f"the destination has {free / _GIGABYTE:.1f} GB free"
        f" and the package needs {needed / _GIGABYTE:.1f} GB"
    )
    return OSError(errno.ENOSPC, message, str(parent))


def _free_name(parent: Path, name: str) -> str:
    """Give a name that no folder of the destination takes yet, so no earlier package is lost."""
    candidate, number = name, 1
    while (parent / candidate).exists():
        number += 1
        candidate = f"{name}-{number}"
    return candidate


@dataclass(frozen=True, slots=True)
class _Hidden:
    """A package copied into its hidden folder, which waits for its lock or its final name."""

    package: StagedPackage
    folder: Path


@contextlib.contextmanager
def _leaving_nothing(items: list[_Hidden]) -> Iterator[list[Path]]:
    """Remove every hidden folder and every finished package of an act that fails.

    A drive that fills while the files are copied, locked or renamed must keep no hidden folder,
    whose files are part of a package, and no package that already took its final name. Whatever
    stops the act, an error of the drive or of PACHA, passes on after the removal (UC-11 E6.1).

    Args:
        items: The hidden folders that the act works on.

    Yields:
        The list where the act records each package that took its final name.
    """
    finished: list[Path] = []
    whole = False
    try:
        yield finished
        whole = True
    finally:
        if not whole:
            for folder in (*(item.folder for item in items), *finished):
                shutil.rmtree(folder, ignore_errors=True)


def _locks_for(
    request: ExportRequest, locks: Sequence[PackageLock] | None, packages: int
) -> Sequence[PackageLock] | None:
    """Give what locks each package, or None for packages that need no lock.

    The count is checked before the first copy, so a shortage writes nothing (UC-11 E6.1).

    Raises:
        ValueError: When the packages need a lock and neither locks nor a password came, or the
            locks are fewer than the packages.
    """
    if not marks_of(request):
        return None
    if locks is None:
        if not request.password:
            message = "a package that carries exact places or people's files needs a password"
            raise ValueError(message)
        return tuple(PackageLock.of_password(request.password) for _ in range(packages))
    if len(locks) < packages:
        message = f"{packages} packages need a lock each, and {len(locks)} came"
        raise ValueError(message)
    return locks


class FolderDestination:
    """Writes the staged packages of a request into a folder of the computer or of a drive."""

    def __init__(self, staging: Staging) -> None:
        """Read the packages from the staging folder, where the service builds them.

        Args:
            staging: The staging folder that the service also holds.
        """
        self._staging = staging
        self._waiting: dict[ExportRequest, list[_Hidden]] = {}

    def write_package(
        self, request: ExportRequest, locks: Sequence[PackageLock] | None = None
    ) -> None:
        """Copy each staged package into a hidden folder beside its place, whole.

        A package that needs no lock takes its final name now. A package that needs one is
        encrypted as it is copied, so no plain copy of it ever reaches the destination, and it
        takes its name when ``lock_package`` marks it.

        Args:
            request: The request, whose destination is a folder and whose password locks the
                package that carries exact places or the files of media showing people.
            locks: What locks each package, in the order of its build, or None to make them from
                the request's password. A retry passes the locks of the export that stopped,
                since it holds no password.

        Raises:
            OSError: When the destination lacks room or cannot be written; the call leaves nothing
                at the destination then (UC-11 E6).
            ValueError: When the packages need locks and neither the locks nor a password come,
                though the form always asks for the password, or when the locks are fewer than
                the packages.
            LookupError: When no export of the request is open in the staging folder.
        """
        packages = self._staging.staged(request).packages
        locks = _locks_for(request, locks, len(packages))
        locked = locks is not None
        parent = Path(request.destination)
        parent.mkdir(parents=True, exist_ok=True)
        needed = sum(_size(package.folder, locked=locked) for package in packages)
        free = shutil.disk_usage(parent).free
        if free < needed:
            raise no_room_error(parent, free, needed)
        made: list[_Hidden] = []
        with _leaving_nothing(made):
            for index, package in enumerate(packages):
                hidden = parent / f".{package.name}.partial"
                # A hidden folder is listed before its copy starts, so a copy that stops halfway
                # is removed with the others and leaves no package that is not whole (UC-11 E6).
                made.append(_Hidden(package, hidden))
                shutil.rmtree(hidden, ignore_errors=True)
                if locks is not None:
                    _copy_locked(package.folder, hidden, locks[index])
                else:
                    shutil.copytree(package.folder, hidden)
        if locked:
            self._waiting[request] = made
            return
        with _leaving_nothing(made) as finished:
            for item in made:
                finished.append(self._finish(item, parent, marks=(), locked=False))

    def lock_package(self, request: ExportRequest) -> None:
        """Mark the locked package «interno» and give it its final name.

        Args:
            request: The request that ``write_package`` locked the package for.
        """
        parent = Path(request.destination)
        marks = marks_of(request)
        waiting = self._waiting.pop(request, [])
        with _leaving_nothing(waiting) as finished:
            for item in waiting:
                finished.append(self._finish(item, parent, marks=marks, locked=True))

    def _finish(
        self, item: _Hidden, parent: Path, *, marks: tuple[Mark, ...], locked: bool
    ) -> Path:
        """Write the sidecar and give the hidden folder its final name; give that place."""
        suffix = f"-{_folder_mark(marks)}" if marks else ""
        name = _free_name(parent, item.package.name + suffix)
        sidecar = {
            "name": item.package.name,
            "design": item.package.design.value,
            "validated_against": f"Camtrap DP {CAMTRAP_DP_VERSION}",
            "locked": locked,
            "marks": [mark.value for mark in marks],
        }
        (item.folder / SIDECAR).write_text(json.dumps(sidecar, indent=2) + "\n", encoding="utf-8")
        return item.folder.rename(parent / name)

    def packages_at(self, destination: ExportDestination) -> list[ExportedPackage]:
        """List the packages that PACHA wrote into a folder, by the sidecar beside each.

        Args:
            destination: The folder.

        Returns:
            One entry for each package, in the order of their folders' names.
        """
        found = []
        for sidecar in sorted(Path(destination.path).glob(f"*/{SIDECAR}")):
            facts = json.loads(sidecar.read_text(encoding="utf-8"))
            found.append(
                ExportedPackage(
                    name=sidecar.parent.name,
                    design=SamplingDesign(facts["design"]),
                    destination=destination.path,
                    validated_against=str(facts["validated_against"]),
                    locked=bool(facts["locked"]),
                )
            )
        return found

    def analysis_files_at(self, destination: ExportDestination) -> list[AnalysisInputFile]:
        """List the analysis input files of a folder; no operation writes any yet, so none exists.

        The files for R of UC-11 V3 come with the task that writes them, which also gives this
        method its reader.

        Args:
            destination: The folder.

        Returns:
            An empty list.
        """
        del destination  # No analysis input file has been written to any folder yet.
        return []

    # pylint: disable-next=useless-return,redundant-returns-doc  # The port's type allows a record, which the task that writes the files will give.
    def release_record_at(self, destination: ExportDestination) -> ReleaseRecord | None:
        """Give the signed record beside a folder's analysis files; no operation writes one yet.

        Args:
            destination: The folder.

        Returns:
            Never a record yet, since no folder holds analysis input files until the task that
            writes them.
        """
        del destination  # No analysis input file, and no record beside it, exists yet.
        return None  # The port's type allows a record, which the writer will give.
