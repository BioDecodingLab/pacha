"""Tests of the rule that finds a GPL library among the packed core's files by its name (TC-2)."""

import pytest

from tests.support.packed_core import names_gpl_library


@pytest.mark.parametrize(
    "file_name",
    [
        pytest.param("libpostproc.so.58", id="libpostproc on Linux"),
        pytest.param("postproc-58.dll", id="libpostproc on Windows"),
        pytest.param("libpostproc.58.dylib", id="libpostproc on macOS"),
        pytest.param("libx264.so.164", id="x264 on Linux"),
        pytest.param("libx265-0a1b2c3d.so.215", id="x265 with the digest that a wheel adds"),
        pytest.param("libx265_main10.so", id="x265 for ten bits"),
    ],
)
def test_a_gpl_library_is_found_by_its_file_name(file_name: str) -> None:
    assert names_gpl_library(file_name)


@pytest.mark.parametrize(
    "file_name",
    [
        pytest.param("postprocess.cpython-312-x86_64-linux-gnu.so", id="on Linux"),
        pytest.param("postprocess.cp312-win_amd64.pyd", id="on Windows"),
    ],
)
def test_a_module_whose_name_only_begins_like_a_gpl_library_passes(file_name: str) -> None:
    assert not names_gpl_library(file_name)
