"""The next version number of a package, over the file that Publication keeps (UC-11 V2.2, D-766).

A line of versions is the packages that name each other as «new version of». Each sampling design
keeps its own numbers on the line, so 1.1 follows 1.0 for each of them.
"""

import uuid
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PublishedPackageId
from pacha.shared_kernel.views import OwnerFile, PackageView
from tests.support.module_files import ModuleFiles

RANDOM, GRID = SamplingDesign.SIMPLE_RANDOM, SamplingDesign.SYSTEMATIC_RANDOM


def _id(number: int) -> PublishedPackageId:
    return PublishedPackageId(uuid.UUID(int=number))


def _view(folder: Path, *packages: tuple[int, str, SamplingDesign, int | None]) -> PackageView:
    """Keep each package as (identifier, version, design, earlier) in a file and open the view."""
    files = ModuleFiles(folder)
    files.create(Module.PUBLICATION)
    for number, version, design, earlier in packages:
        files.arrange(
            Module.PUBLICATION,
            "published_package",
            {
                "id": _id(number),
                "version_number": version,
                "title": "A title",
                "sampling_design": design,
                "surveys": [],
                "observation_tags": [],
                "new_version_of": None if earlier is None else _id(earlier),
            },
        )
    return PackageView(OwnerFile.of(folder, Module.PUBLICATION))


def test_a_package_that_follows_no_other_starts_at_1_0(tmp_path: Path) -> None:
    assert _view(tmp_path).next_version_number(None, RANDOM) == "1.0"


def test_1_1_follows_1_0(tmp_path: Path) -> None:
    view = _view(tmp_path, (1, "1.0", RANDOM, None))

    assert view.next_version_number(_id(1), RANDOM) == "1.1"


def test_the_next_number_follows_the_highest_on_the_line_whichever_package_she_names(
    tmp_path: Path,
) -> None:
    view = _view(tmp_path, (1, "1.0", RANDOM, None), (2, "1.1", RANDOM, 1), (3, "1.9", RANDOM, 2))

    assert [view.next_version_number(_id(n), RANDOM) for n in (1, 2, 3)] == ["1.10"] * 3


def test_two_packages_that_name_the_same_earlier_one_share_its_line(tmp_path: Path) -> None:
    # Packages 2 and 3 are both new versions of 1, so each sees the other on the line through 1.
    view = _view(tmp_path, (1, "1.0", RANDOM, None), (2, "1.1", RANDOM, 1), (3, "1.2", RANDOM, 1))

    assert [view.next_version_number(_id(n), RANDOM) for n in (1, 2, 3)] == ["1.3"] * 3


def test_a_typed_major_number_starts_its_own_minor_numbers(tmp_path: Path) -> None:
    view = _view(tmp_path, (1, "1.0", RANDOM, None), (2, "2.0", RANDOM, 1))

    assert view.next_version_number(_id(1), RANDOM) == "2.1"


def test_two_designs_keep_their_own_numbers_on_one_line(tmp_path: Path) -> None:
    view = _view(
        tmp_path,
        (1, "1.0", RANDOM, None),
        (2, "1.1", RANDOM, 1),
        (3, "1.0", GRID, 1),
        (4, "3.0", RANDOM, None),
    )

    assert view.next_version_number(_id(1), RANDOM) == "1.2"
    assert view.next_version_number(_id(1), GRID) == "1.1"
    assert view.next_version_number(_id(1), SamplingDesign.OPPORTUNISTIC) == "1.0"


def test_a_package_of_another_line_does_not_count(tmp_path: Path) -> None:
    view = _view(tmp_path, (1, "1.0", RANDOM, None), (4, "3.0", RANDOM, None))

    assert view.next_version_number(_id(1), RANDOM) == "1.1"


def test_without_a_design_the_next_number_follows_the_design_of_the_package_she_names(
    tmp_path: Path,
) -> None:
    view = _view(tmp_path, (1, "1.0", RANDOM, None), (3, "1.4", GRID, 1))

    assert view.next_version_number(_id(3), None) == "1.5"
    assert view.next_version_number(_id(1), None) == "1.1"


def test_a_package_that_the_file_does_not_hold_is_unknown(tmp_path: Path) -> None:
    with pytest.raises(UnknownIdentifierError):
        _view(tmp_path, (1, "1.0", RANDOM, None)).next_version_number(_id(2), RANDOM)
