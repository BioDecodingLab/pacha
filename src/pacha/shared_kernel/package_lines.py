"""The one rule that numbers the next version of a published package (UC-11 V2.2, D-766).

A package that a coordinator publishes again is a new version of an earlier one. The packages that
name each other through «new version of», whichever way, form a line, and each sampling design
keeps its own numbers on the line. For example, a line that holds 1.0 and 1.1 of the simple random
design and 1.0 of the targeted design offers 1.2 to the first design and 1.1 to the second. The
view of Publication's packages reads the rows and calls ``next_number``, so the rule lives apart
from the SQL that feeds it and the view's file keeps only views.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

FIRST_VERSION: Final = "1.0"
"""The version number of a package that is no new version of another (UC-11 V2.2)."""


@dataclass(frozen=True, slots=True)
class PublishedFacts:
    """The facts of one published package that its next version number needs.

    Attributes:
        version: The package's version number, two whole numbers joined by a point.
        design: The package's sampling design, as the column holds it.
        new_version_of: The identifier of the package that it replaces, or None.
    """

    version: str
    design: str
    new_version_of: str | None


def _version_key(version: str) -> tuple[int, int]:
    """Read a version number «major.minor» as the pair that orders it."""
    major, minor = version.split(".")
    return int(major), int(minor)


def _line_of(start: str, packages: Mapping[str, PublishedFacts]) -> set[str]:
    """Find every package that is linked to the first by «new version of», in either direction."""
    linked: dict[str, set[str]] = {name: set() for name in packages}
    for name, package in packages.items():
        if package.new_version_of in packages:
            linked[name].add(str(package.new_version_of))
            linked[str(package.new_version_of)].add(name)
    line, waiting = {start}, [start]
    while waiting:
        for other in linked[waiting.pop()] - line:
            line.add(other)
            waiting.append(other)
    return line


def next_number(earlier: str, design: str | None, packages: Mapping[str, PublishedFacts]) -> str:
    """Give the version number that the next package of the earlier package's line takes.

    The next number is the minor number after the highest one that the line holds for the design,
    so 1.1 follows 1.0 and 2.1 follows 2.0. A design that the line holds no package of starts at
    1.0.

    Args:
        earlier: The identifier of the package that the new one is a version of.
        design: The design of the new package; None takes the earlier package's own design.
        packages: Every published package, by identifier, which includes the earlier one.

    Returns:
        The number, two whole numbers joined by a point.
    """
    line = _line_of(earlier, packages)
    wanted = packages[earlier].design if design is None else design
    held = [
        _version_key(packages[name].version) for name in line if packages[name].design == wanted
    ]
    if not held:
        return FIRST_VERSION
    major, minor = max(held)
    return f"{major}.{minor + 1}"
