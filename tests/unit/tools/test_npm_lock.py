"""Tests of the reading of the packages that require each install of the window's lock file."""

import json
from collections.abc import Mapping
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from tools.npm_lock import LockFile, Requirer, read_lock

_ROOT = Path(__file__).resolve().parents[3]
_WINDOW: dict[str, object] = {"name": "window", "devDependencies": {"pacote": "^21.0.0"}}


def _lock(packages: Mapping[str, Mapping[str, object]]) -> LockFile:
    return read_lock(json.dumps({"lockfileVersion": 3, "packages": packages}))


def _below_8(version: str) -> bool:
    # The tests flag every release of tar before 8, as most advisories of tar 7 do.
    return int(version.split(".", 1)[0]) < 8


def test_the_committed_lock_file_reads() -> None:
    lock = read_lock((_ROOT / "window" / "package-lock.json").read_text(encoding="utf-8"))

    assert "" in lock.packages


def test_a_lock_file_without_packages_by_folder_is_refused() -> None:
    with pytest.raises(ValidationError):
        read_lock(json.dumps({"lockfileVersion": 1, "dependencies": {}}))


def test_a_package_that_requires_the_flagged_install_is_its_requirer() -> None:
    lock = _lock(
        {
            "": _WINDOW,
            "node_modules/pacote": {"version": "21.5.3", "dependencies": {"tar": "^7.4.3"}},
            "node_modules/tar": {"version": "7.5.24"},
        }
    )

    requirers = lock.requirers("tar", _below_8)

    assert requirers == (
        Requirer(folder="node_modules/pacote", package="pacote", installed="7.5.24"),
    )
    assert not requirers[0].owned_by_the_window


def test_a_requirer_of_an_install_that_is_not_flagged_is_left_out() -> None:
    lock = _lock(
        {
            "": _WINDOW,
            "node_modules/pacote": {"version": "21.5.3", "dependencies": {"tar": "^7.4.3"}},
            "node_modules/tar": {"version": "7.5.24"},
            "node_modules/archiver": {"version": "9.0.0", "dependencies": {"tar": "^8.0.0"}},
            "node_modules/archiver/node_modules/tar": {"version": "8.0.2"},
        }
    )

    requirers = lock.requirers("tar", _below_8)

    assert [requirer.package for requirer in requirers] == ["pacote"]


def test_a_nested_requirer_takes_the_nearest_install_above_it() -> None:
    lock = _lock(
        {
            "": _WINDOW,
            "node_modules/a/node_modules/b": {"version": "1.0.0", "dependencies": {"tar": "*"}},
            "node_modules/a/node_modules/tar": {"version": "7.0.0"},
            "node_modules/tar": {"version": "7.5.24"},
        }
    )

    requirers = lock.requirers("tar", _below_8)

    assert [requirer.installed for requirer in requirers] == ["7.0.0"]


def test_a_scoped_requirer_keeps_its_scope_and_an_alias_its_registry_name() -> None:
    lock = _lock(
        {
            "": _WINDOW,
            "node_modules/@electron/rebuild": {"version": "4.0.1", "dependencies": {"tar": "*"}},
            "node_modules/packer": {
                "name": "@tools/packer",
                "version": "2.0.0",
                "dependencies": {"tar": "*"},
            },
            "node_modules/tar": {"version": "7.5.24"},
        }
    )

    requirers = lock.requirers("tar", _below_8)

    assert [requirer.package for requirer in requirers] == ["@electron/rebuild", "@tools/packer"]


@pytest.mark.parametrize("kind", ["optionalDependencies", "peerDependencies"])
def test_an_optional_or_peer_requirement_counts(kind: str) -> None:
    lock = _lock(
        {
            "": _WINDOW,
            "node_modules/pacote": {"version": "21.5.3", kind: {"tar": "^7.4.3"}},
            "node_modules/tar": {"version": "7.5.24"},
        }
    )

    assert len(lock.requirers("tar", _below_8)) == 1


def test_the_window_that_requires_the_package_itself_owns_its_requirement() -> None:
    lock = _lock(
        {
            "": {"name": "window", "devDependencies": {"tar": "^7.5.0"}},
            "node_modules/tar": {"version": "7.5.24"},
        }
    )

    requirers = lock.requirers("tar", _below_8)

    assert requirers == (Requirer(folder="", package="window", installed="7.5.24"),)
    assert requirers[0].owned_by_the_window


def test_a_workspace_of_the_window_looks_in_its_own_folder_first() -> None:
    lock = _lock(
        {
            "": _WINDOW,
            "packages/tools": {"name": "tools", "devDependencies": {"tar": "^7.0.0"}},
            "packages/tools/node_modules/tar": {"version": "7.1.0"},
            "node_modules/tar": {"version": "7.5.24"},
        }
    )

    requirers = lock.requirers("tar", _below_8)

    assert requirers == (Requirer(folder="packages/tools", package="tools", installed="7.1.0"),)
    assert requirers[0].owned_by_the_window


def test_a_link_without_a_version_is_no_install() -> None:
    lock = _lock(
        {
            "": _WINDOW,
            "node_modules/pacote": {"version": "21.5.3", "dependencies": {"tar": "^7.4.3"}},
            "node_modules/tar": {"link": True, "resolved": "vendor/tar"},
        }
    )

    assert lock.requirers("tar", _below_8) == ()


def test_a_package_that_nobody_requires_has_no_requirer() -> None:
    lock = _lock({"": _WINDOW, "node_modules/tar": {"version": "7.5.24"}})

    assert lock.requirers("tar", _below_8) == ()


@given(depth=st.integers(1, 5), data=st.data())
def test_a_requirer_resolves_to_the_deepest_install_at_or_above_its_folder(
    depth: int, data: st.DataObject
) -> None:
    # Level 0 installs tar beside the window's own packages; level k installs it inside the
    # k-th package of the chain, whose last package requires tar.
    levels = data.draw(st.sets(st.integers(0, depth), min_size=1))
    chain = [f"p{index}" for index in range(depth)]
    folders = [
        "/".join(f"node_modules/{name}" for name in chain[:level]) for level in range(depth + 1)
    ]
    packages: dict[str, dict[str, object]] = {"": _WINDOW}
    packages[folders[depth]] = {"version": "1.0.0", "dependencies": {"tar": "*"}}
    for level in levels:
        install = f"{folders[level]}/node_modules/tar" if level else "node_modules/tar"
        packages[install] = {"version": f"7.0.{level}"}

    requirers = _lock(packages).requirers("tar", _below_8)

    assert [requirer.installed for requirer in requirers] == [f"7.0.{max(levels)}"]
