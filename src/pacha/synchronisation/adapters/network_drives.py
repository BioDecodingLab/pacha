"""The adapters of a storage without accounts: this computer's network drives and their places.

The computer reaches a network drive with the office's network account, as it reaches any shared
folder, so the operating system already knows each drive (D-812). Linux lists the drives among
its mounts, macOS among the lines of its command «mount», and Windows among its logical disks of
the network type. A test or a journey names folders of its own in the environment variable
PACHA_NETWORK_DRIVES instead, as PACHA_DATA_DIR names the data folder (D-1119). rclone's local
backend serves each drive from the root of the file system that holds it, as it serves a web
storage from the root of a remote, so the cloud store reads a drive's folders as it reads any
folder (D-263). Linux and macOS have one root, «/», while Windows gives each drive its own.
"""

import os
import platform
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import Final, Self

from pacha.shared_kernel.dtos import ConnectionState, StoragePlace
from pacha.shared_kernel.enumerations import PlaceKind
from pacha.shared_kernel.identifiers import StoragePlaceId
from pacha.synchronisation.adapters.disk_lock import CommandRunner, run_command
from pacha.synchronisation.ports import (
    CloudStore,
    CloudStoreError,
    CloudStoreRefusedError,
    NetworkDrives,
)

NETWORK_DRIVES_VARIABLE: Final = "PACHA_NETWORK_DRIVES"
"""The variable that names the drives' folders, joined by the separator of PATH on this system."""

MOUNTS: Final = Path("/proc/self/mounts")
"""The file in which Linux lists every file system mounted for this process."""

# The file systems that Linux mounts from another computer: NFS, SMB under its three kernel
# names, AFS, Ceph and SSHFS through FUSE. A local disk never appears among them.
_LINUX_NETWORK_TYPES: Final = frozenset(
    {"nfs", "nfs4", "cifs", "smb3", "smbfs", "afs", "ceph", "fuse.sshfs"}
)
# The file systems that macOS mounts from a server: SMB, NFS, AFP and WebDAV.
_MAC_NETWORK_TYPES: Final = frozenset({"smbfs", "nfs", "afpfs", "webdav"})
# macOS writes each mount as «//ana@office/share on /Volumes/share (smbfs, nodev, nosuid)». A
# mount point may hold spaces and the word «on», so the point runs to the last parenthesis.
_MAC_MOUNT: Final = re.compile(r"^.+? on (?P<target>/.*) \((?P<type>[^,()]+)[,)]")
# Linux writes a space, a tab, a line feed and a backslash of a mount point as «\040» and the like.
_OCTAL_ESCAPE: Final = re.compile(r"\\([0-7]{3})")
# Windows gives a logical disk the type 4 when it lies on another computer of the network.
_WINDOWS_COMMAND: Final = (
    "Get-CimInstance -ClassName Win32_LogicalDisk -Filter 'DriveType = 4'"
    " | ForEach-Object { $_.DeviceID }"
)
_WINDOWS_DRIVE: Final = re.compile(r"^[A-Za-z]:$")
# Each line of Linux's list holds the source, the mount point and the type, in that order.
_POINT_FIELD: Final = 1
_TYPE_FIELD: Final = 2


class SystemNetworkDrives(NetworkDrives):
    """Names the network drives that the operating system has mounted, or those a test names.

    A drive that the variable names counts only while its folder exists, since a folder that does
    not exist is no drive of this computer. A reading that fails gives no drive, so PACHA lists
    no place rather than a wrong one.
    """

    def __init__(
        self,
        environment: Mapping[str, str] | None = None,
        system: str | None = None,
        run: CommandRunner = run_command,
        mounts: Path = MOUNTS,
    ) -> None:
        """Read the drives of this computer, or of the system and readings that a test gives.

        Args:
            environment: The variables to read; this process's own by default, read at each call.
            system: The operating system, as ``platform.system()`` names it; this computer's by
                default.
            run: The runner of system commands; a test passes one with set answers.
            mounts: Linux's list of mounted file systems; a test passes a file of its own.
        """
        self._environment = os.environ if environment is None else environment
        self._system = system or platform.system()
        self._run = run
        self._mounts = mounts

    def drives(self) -> list[PurePath]:
        """List the folder of each network drive, or the folders that the variable names instead.

        Returns:
            Each drive's folder as an absolute path, once each, in the order the source gives.
        """
        named = self._environment.get(NETWORK_DRIVES_VARIABLE, "")
        if named:
            return _once(_named_folders(named))
        readers: Mapping[str, Callable[[], list[PurePath]]] = {
            "Linux": self._linux,
            "Darwin": self._mac,
            "Windows": self._windows,
        }
        reader = readers.get(self._system)
        return [] if reader is None else _once(reader())

    def _linux(self) -> list[PurePath]:
        try:
            listed = self._mounts.read_text(encoding="utf-8")
        except OSError:
            return []
        drives: list[PurePath] = []
        for line in listed.splitlines():
            fields = line.split(" ")
            if len(fields) > _TYPE_FIELD and fields[_TYPE_FIELD] in _LINUX_NETWORK_TYPES:
                drives.append(PurePosixPath(_unescaped(fields[_POINT_FIELD])))
        return drives

    def _mac(self) -> list[PurePath]:
        listed = self._run(["mount"]) or ""
        drives: list[PurePath] = []
        for line in listed.splitlines():
            found = _MAC_MOUNT.match(line)
            if found is not None and found["type"] in _MAC_NETWORK_TYPES:
                drives.append(PurePosixPath(found["target"]))
        return drives

    def _windows(self) -> list[PurePath]:
        # Windows' shell lists the logical disks without the administrator rights that PACHA
        # never has (C46 of D-1075).
        command = ["powershell", "-NoProfile", "-NonInteractive", "-Command", _WINDOWS_COMMAND]
        listed = self._run(command)
        drives: list[PurePath] = []
        for line in (listed or "").splitlines():
            letter = line.strip()
            if _WINDOWS_DRIVE.match(letter):
                drives.append(PureWindowsPath(f"{letter}\\"))
        return drives


class DrivePlaces:
    r"""Reads the places of this computer's network drives through the cloud store.

    A place of a network drive is a folder of this computer's file system, named by its path,
    because the computer reaches the drive with the office's network account (D-812). The store
    reads the folder «/mnt/office/Proyectos» at «mnt/office/Proyectos», and «Z:\Proyectos» at
    «Z:/Proyectos».
    """

    def __init__(self, store: CloudStore, drives: NetworkDrives) -> None:
        """Read the drives through a store that reads each folder at its path in «/» form.

        Args:
            store: The cloud store, which serves each path from the root of its drive, as
                ``SignedInStore`` does through rclone's local backend.
            drives: The network drives of this computer.
        """
        self._store = store
        self._drives = drives

    def places(self) -> list[StoragePlace]:
        """List the folders directly inside each drive.

        A drive that does not answer gives no place, and the listing fails only when every drive
        fails, so one drive that is off hides no other. A drive that denies this computer its
        folder answered, so it gives no place and is no failure.

        Returns:
            Each folder inside a drive, drive by drive in the order the system names them.

        Raises:
            CloudStoreError: When the computer has network drives and none answers (UC-46 E3).
        """
        places: list[StoragePlace] = []
        failure: CloudStoreError | None = None
        answered = False
        for drive in self._drives.drives():
            try:
                names = self._store.list_folders(store_path(drive))
            except CloudStoreRefusedError:
                names = []
            except CloudStoreError as error:
                failure = error
                continue
            answered = True
            places.extend(_place_in(drive, name) for name in names)
        if failure is not None and not answered:
            raise failure
        return places

    def connection_state(self) -> ConnectionState:
        """Tell whether a drive answers a listing, for the network and for the storage alike.

        A network drive lies on the office's network, and PACHA reaches that network only through
        the drive. A listing that answers therefore shows both answering. A listing that fails
        cannot tell a network that dropped from a drive that is off (UC-46 E3). When no drive
        answers, PACHA therefore reports that neither the network nor the drive answers, although
        it asked only the drive.

        Returns:
            The same answer twice; neither answers on a computer without a network drive.
        """
        answers = any(self._answers(drive) for drive in self._drives.drives())
        return ConnectionState(network_answers=answers, storage_answers=answers)

    def holds(self, path: str) -> bool:
        """Tell whether a path from the store's root lies inside one of the drives.

        Args:
            path: The path, such as the organisation's folder «mnt/office/Proyectos/PACHA · X».

        Returns:
            True when a drive holds it; a drive whose name only starts alike holds nothing.
        """
        return any(_lies_in(path, store_path(drive)) for drive in self._drives.drives())

    def folder_opened(self, opened: PurePath) -> str | None:
        r"""Give the path in the store of a folder that a person opened inside one of the drives.

        Windows reads «z:\Proyectos» and «Z:\Proyectos» as one folder, while every path in the
        store starts with its drive as the system lists it. The folder therefore takes the
        drive's own text, so the store and ``drive_root_of`` find its drive.

        Args:
            opened: The folder, as a path of this computer's system, such as «z:\Proyectos\X».

        Returns:
            The folder's path in the store, such as «Z:/Proyectos/X»; None when no drive holds
            it, as for a drive's own root.
        """
        for drive in self._drives.drives():
            if opened != drive and opened.is_relative_to(drive):
                return store_path(drive / opened.relative_to(drive))
        return None

    def _answers(self, drive: PurePath) -> bool:
        try:
            self._store.list_folders(store_path(drive))
        except CloudStoreRefusedError:
            return True
        except CloudStoreError:
            return False
        return True


def store_path(folder: PurePath | str) -> str:
    r"""Give a folder's path in the store: its path in «/» form, with no slash at either end.

    Args:
        folder: The folder, as a path of this computer or as a place's text.

    Returns:
        The path, such as «mnt/office/Proyectos» for «/mnt/office/Proyectos» and «Z:/Proyectos»
        for «Z:\Proyectos».
    """
    text = folder.as_posix() if isinstance(folder, PurePath) else folder
    return text.strip("/")


@dataclass(frozen=True, slots=True)
class DriveRoot:
    r"""The root of the file system that holds a network drive, from which rclone serves the drive.

    Linux and macOS have one root, «/», for every drive. Windows gives each drive a root of its
    own, such as «Z:\», and reads «/» as the root of the current drive only, so a store at «/»
    reaches no folder of drive Z:. The store cuts the root off only in its calls to rclone, so a
    store path keeps the root's text in front, such as «Z:/Proyectos». A place therefore keeps
    the identifier that ``places_for`` gave it, its folder's path in «/» form, and a place that
    a computer kept still reads after a restart.

    Attributes:
        remote: rclone's name of the root, such as «/» or «Z:/».
        prefix: The root's path in the store, which starts every path under the root: empty for
            «/», and «Z:» for «Z:\».
    """

    remote: str
    prefix: str

    @classmethod
    def of(cls, drive: PurePath) -> Self:
        r"""Give the root of the file system that holds a drive's folder.

        Args:
            drive: The drive's folder as an absolute path, such as «/mnt/office» or «Z:\».

        Returns:
            The root: «/» on Linux and macOS, and the drive's own root, such as «Z:\», on Windows.
        """
        root = type(drive)(drive.anchor)
        return cls(remote=root.as_posix(), prefix=store_path(root))

    def inside(self, path: str) -> str:
        """Cut this root from a store path, which rclone then reads at the root.

        Args:
            path: The path in the store, which lies under this root, such as «Z:/Proyectos».

        Returns:
            The path from the root, such as «Proyectos» under «Z:/», the whole path under «/»,
            and an empty path for the root itself.
        """
        return path.removeprefix(self.prefix).removeprefix("/")

    def outside(self, path: str) -> str:
        """Put this root back in front of a path that rclone gives from the root.

        Args:
            path: The path from the root, such as «Proyectos/PACHA · Bosque».

        Returns:
            The path in the store, such as «Z:/Proyectos/PACHA · Bosque».
        """
        return "/".join(part for part in (self.prefix, path) if part)


def drive_root_of(path: str, drives: Iterable[PurePath]) -> DriveRoot | None:
    """Find the drive that holds a store path, and give the root of the drive's file system.

    Args:
        path: The path in the store, such as «Z:/Proyectos/PACHA · Bosque/shared».
        drives: The folder of each network drive of this computer.

    Returns:
        The root of the first drive that is the path or holds it; None when no drive holds it.
    """
    for drive in drives:
        folder = store_path(drive)
        # A drive mounted at the root of the file system holds every path.
        if not folder or path == folder or path.startswith(f"{folder}/"):
            return DriveRoot.of(drive)
    return None


def _place_in(drive: PurePath, name: str) -> StoragePlace:
    # The place keeps the path in «/» form, which the store reads. The name shows the whole path
    # in the system's own form, because two drives may hold folders of one name and the founder
    # must tell them apart.
    folder = drive / name
    return StoragePlace(
        place=StoragePlaceId(folder.as_posix()),
        name=str(folder),
        kind=PlaceKind.NETWORK_DRIVE_FOLDER,
    )


def _lies_in(path: str, folder: str) -> bool:
    return not folder or path.startswith(f"{folder}/")


def _named_folders(named: str) -> list[PurePath]:
    folders: list[PurePath] = []
    for entry in named.split(os.pathsep):
        folder = Path(entry.strip())
        if entry.strip() and folder.is_dir():
            folders.append(folder.absolute())
    return folders


def _unescaped(mount_point: str) -> str:
    return _OCTAL_ESCAPE.sub(lambda found: chr(int(found[1], 8)), mount_point)


def _once(drives: Iterable[PurePath]) -> list[PurePath]:
    # A drive mounted twice at one point, as a mount over an earlier one is, counts once.
    return list(dict.fromkeys(drives))
