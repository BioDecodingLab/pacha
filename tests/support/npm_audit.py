"""The fake registry and the builders that the tests of npm audit's filter share.

The filter's tests sit in two files, one for the conditions as a whole and one for the
packages that require a flagged install, and both arrange their scenes from these parts.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Final

from tools.npm_audit_exceptions import AdvisoryId, ExceptedAdvisory, FixSources
from tools.npm_lock import LockFile, read_lock
from tools.npm_registry import RegistryError, Requirements

ADVISORY: Final = "GHSA-fc5q-39xc-vjpf"
"""The advisory of picomatch that the first exception named, on 17 November 2026."""

ADDED: Final = date(2026, 11, 17)
"""The day on which the tests' entries enter the exceptions file."""

LAPSES: Final = date(2026, 12, 17)
"""The lapse date of the tests' entries, 30 days after they enter."""


@dataclass
class FakeRegistry:
    """A registry that answers from tables and fails on any question they lack.

    Attributes:
        latest: The latest release of each package.
        requirements: What the latest release of each package requires.
        within: The releases that each package's range admits, by package and range.
    """

    latest: dict[str, str]
    requirements: dict[str, Requirements] = field(default_factory=dict)
    within: dict[tuple[str, str], tuple[str, ...]] = field(default_factory=dict)

    def latest_release(self, package: str) -> str:
        """Name the package's latest release, as the registry would."""
        if package not in self.latest:
            msg = f"npm view {package} named no release"
            raise RegistryError(msg)
        return self.latest[package]

    def latest_requirements(self, package: str) -> Requirements:
        """Describe what the package's latest release requires, as the registry would."""
        if package not in self.requirements:
            msg = f"npm view {package} described no release"
            raise RegistryError(msg)
        return self.requirements[package]

    def releases_within(self, package: str, version_range: str) -> tuple[str, ...]:
        """List the releases that a range admits, as the registry would."""
        if (package, version_range) not in self.within:
            msg = f"npm view {package}@{version_range} named no release"
            raise RegistryError(msg)
        return self.within[package, version_range]


def lock_file(packages: Mapping[str, Mapping[str, object]]) -> LockFile:
    """Read a lock file of version 3 that installs these packages by folder."""
    return read_lock(json.dumps({"lockfileVersion": 3, "packages": packages}))


NO_REQUIRER: Final = lock_file({"": {"name": "window"}})
"""A lock file in which no package requires the flagged install."""


def fix_sources(registry: FakeRegistry, lock: LockFile = NO_REQUIRER) -> FixSources:
    """Pair the fake registry with a lock file, as the filter reads them."""
    return FixSources(registry=registry, lock=lock)


def excepted(**changes: object) -> ExceptedAdvisory:
    """Build an entry of the exceptions file for picomatch's advisory, with some fields changed.

    Args:
        **changes: The fields that differ from the entry of 17 November 2026.

    Returns:
        The entry, checked as the exceptions file checks it.
    """
    fields: dict[str, object] = {
        "advisory": AdvisoryId(ADVISORY),
        "package": "picomatch",
        "reason": "Only the build and test tools require it.",
        "issue": 324,
        "added": ADDED,
        "lapses": LAPSES,
    }
    fields.update(changes)
    return ExceptedAdvisory.model_validate(fields)


# Condition 2's scene of 2 December 2026: tar 7.5.24 is flagged below 8.0.2, tar 8 exists,
# and the tools that require tar accept only tar 7.

TAR_ADVISORY: Final = "GHSA-7c32-79xj-j3jp"
"""An advisory of tar that flags every release before 8.0.2."""

TAR_7: Final = tuple(f"7.5.{patch}" for patch in range(25))
"""The releases of tar 7 up to the install of 2 December 2026, 7.5.24."""

TAR_8: Final = ("8.0.0", "8.0.1", "8.0.2", "8.1.0")
"""Some releases of tar 8, of which 8.0.2 is the first fixed one."""

TOOLS: Final[dict[str, dict[str, object]]] = {
    "": {"name": "window", "devDependencies": {"app-builder-lib": "^26.0.0", "pacote": "^21"}},
    "node_modules/app-builder-lib": {"version": "26.18.0", "dependencies": {"tar": "^7.5.7"}},
    "node_modules/pacote": {"version": "21.5.3", "dependencies": {"tar": "^7.4.3"}},
    "node_modules/tar": {"version": "7.5.24"},
}
"""The scene of 2 December 2026: two tools of the window require tar 7.5.24."""


def tar_entry() -> ExceptedAdvisory:
    """Build the entry of the exceptions file for tar's advisory, tracked in issue 633."""
    return excepted(advisory=AdvisoryId(TAR_ADVISORY), package="tar", issue=633)


def tar_registry(pacote: Requirements | None = None) -> FakeRegistry:
    """Answer as the registry did on 2 December 2026, with pacote's latest release replaceable."""
    pacote_release = pacote or Requirements(version="22.0.1", ranges={"tar": ("^7.4.3",)})
    return FakeRegistry(
        {"tar": "8.1.0"},
        requirements={
            "app-builder-lib": Requirements(version="26.18.0", ranges={"tar": ("^7.5.7",)}),
            "pacote": pacote_release,
        },
        within={
            ("tar", "^7.5.7"): TAR_7[7:],
            ("tar", "^7.4.3"): TAR_7,
            ("tar", "^8.0.0"): TAR_8,
            ("tar", ">=7.5.0 <9.0.0"): TAR_7 + TAR_8,
        },
    )
