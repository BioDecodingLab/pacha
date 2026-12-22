"""Tests that no two packages of the project's environment install the same file.

uv installs packages at the same time, so chance decides which of two packages keeps a file that
both install. Until 22 December 2026, Peewee and types-peewee both installed
`peewee-stubs/__init__.pyi`. mypy therefore read Peewee's file in some worktrees and the file of
types-peewee in others, and one commit passed in the first and failed in the others (D-1105).
"""

import importlib.metadata
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path


def _shared_files(packages: Iterable[importlib.metadata.Distribution]) -> dict[Path, set[str]]:
    """Give each file that more than one package installs, with the names of those packages.

    Args:
        packages: The installed packages, each with the list of files that its wheel installed.

    Returns:
        The names of the packages by the path of the file they share, empty when none share one.
    """
    owners: defaultdict[Path, set[str]] = defaultdict(set)
    for package in packages:
        # `name` reads the package's metadata from the disk at each call. The environment holds
        # about 28,000 files, so a call per file took 16 s where a call per package takes 1 s.
        name = package.name
        for file in package.files or ():
            owners[Path(file.locate())].add(name)
    return {file: names for file, names in owners.items() if len(names) > 1}


def _install(site_packages: Path, name: str, files: Iterable[str]) -> None:
    """Install an invented package as uv leaves one: its files, its name and its list of files."""
    metadata = site_packages / f"{name.replace('-', '_')}-1.0.dist-info"
    metadata.mkdir()
    (metadata / "METADATA").write_text(
        f"Metadata-Version: 2.4\nName: {name}\nVersion: 1.0\n", encoding="utf-8"
    )
    (metadata / "RECORD").write_text("".join(f"{file},,\n" for file in files), encoding="utf-8")
    for file in files:
        path = site_packages / file
        path.parent.mkdir(exist_ok=True)
        path.write_text("", encoding="utf-8")


def test_no_two_installed_packages_install_the_same_file() -> None:
    packages = importlib.metadata.distributions()

    shared = _shared_files(packages)

    assert shared == {}


def test_a_file_that_two_packages_install_is_found_with_both_names(tmp_path: Path) -> None:
    _install(tmp_path, "heron", ["heron.py", "heron-stubs/__init__.pyi"])
    _install(tmp_path, "types-heron", ["heron-stubs/__init__.pyi", "heron-stubs/py.typed"])

    shared = _shared_files(importlib.metadata.distributions(path=[str(tmp_path)]))

    assert shared == {tmp_path / "heron-stubs" / "__init__.pyi": {"heron", "types-heron"}}
