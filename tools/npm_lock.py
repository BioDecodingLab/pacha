"""Read which packages of the window's lock file require each install of another package.

The filter of ``tools/npm_audit_exceptions.py`` asks, for a flagged install such as tar
7.5.24, which packages require it. ``window/package-lock.json`` lists every installed
package under its folder, such as ``node_modules/pacote``, with the ranges it declares, and
Node finds each required package by climbing those folders.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final

from pydantic import BaseModel, ConfigDict, Field

from tools.npm_registry import DeclaredRanges

_FOLDER: Final = "node_modules/"


@dataclass(frozen=True, slots=True)
class Requirer:
    """A package of the lock file that requires a flagged install of another package.

    Attributes:
        folder: Its folder in the lock file, such as ``node_modules/pacote``. A folder outside
            ``node_modules``, such as the empty one, holds the window's own package.json.
        package: Its name on the registry, such as ``pacote``.
        installed: The flagged version that it requires, such as ``7.5.24`` of tar.
    """

    folder: str
    package: str
    installed: str

    @property
    def owned_by_the_window(self) -> bool:
        """True when the window's own package.json declares the requirement."""
        return _name_in(self.folder) is None


class _LockedPackage(DeclaredRanges):
    # The lock file writes a name only where it differs from the folder, as for an alias,
    # and no version for a link to a folder. Only the window's own package.json and its
    # workspaces list development dependencies there.
    name: str | None = None
    version: str | None = None
    dev_dependencies: dict[str, str] = Field(default_factory=dict, alias="devDependencies")

    def requires(self, package: str) -> bool:
        """Tell whether the locked package declares a range for another package."""
        return bool(self.ranges_for(package)) or package in self.dev_dependencies


class LockFile(BaseModel):
    """The packages that ``window/package-lock.json`` installs, by their folder.

    Attributes:
        packages: Each locked package under its folder, such as ``node_modules/pacote``. The
            empty folder holds the window's own package.json.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")

    packages: dict[str, _LockedPackage]

    def requirers(self, package: str, flagged: Callable[[str], bool]) -> tuple[Requirer, ...]:
        """Find each package that requires a flagged install of another package.

        Args:
            package: The flagged package, such as ``tar``.
            flagged: Tells whether an installed version, such as ``7.5.24``, is flagged.

        Returns:
            Each requirer whose requirement resolves to a flagged install, in the lock file's
            order.
        """
        installs = {
            folder: entry.version
            for folder, entry in self.packages.items()
            if entry.version is not None and _name_in(folder) == package
        }
        found: list[Requirer] = []
        for folder, entry in self.packages.items():
            install = _resolve(folder, package, installs) if entry.requires(package) else None
            if install is not None and flagged(installs[install]):
                name = entry.name or _name_in(folder) or folder
                found.append(Requirer(folder=folder, package=name, installed=installs[install]))
        return tuple(found)


def read_lock(text: str) -> LockFile:
    """Read the packages of ``window/package-lock.json``.

    Args:
        text: The lock file, of version 2 or later, which lists its packages by folder.

    Returns:
        The lock file's packages.

    Raises:
        ValidationError: The file lists no packages by folder, as a lock file of version 1
            does.
    """
    return LockFile.model_validate_json(text)


def _name_in(folder: str) -> str | None:
    # A package installed under node_modules takes its name from its folder there; the
    # window's own folders install no package of the registry.
    _, separator, name = folder.rpartition(_FOLDER)
    return name if separator else None


def _resolve(folder: str, package: str, installs: Mapping[str, str]) -> str | None:
    # Node looks for a required package in the requirer's own node_modules folder first,
    # then in each enclosing one up to the window's, and the lock file records that tree.
    while True:
        install = f"{folder}/{_FOLDER}{package}" if folder else f"{_FOLDER}{package}"
        if install in installs:
            return install
        if not folder:
            return None
        folder = folder[: max(folder.rfind(_FOLDER), 0)].rstrip("/")
