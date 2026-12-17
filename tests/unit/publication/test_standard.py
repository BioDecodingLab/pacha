"""Unit tests of the copy of Camtrap DP 1.0.2 that travels with PACHA (QA-7, C17 of D-1066).

The copy is the standard's own files, byte for byte, so a test pins each file's digest: an edit by
hand, or a copy of another version, fails here before it changes what an export accepts.
"""

import hashlib
from importlib.resources import files
from typing import cast

import pytest

from pacha.publication import standard
from pacha.publication.standard import Table

DIGESTS = {
    "camtrap-dp-profile.json": ("daea4da7d64531e17986daad30bd3852701c7326a79b1b5e49a213c5489a8652"),
    "data-package.json": ("228ddc7336b2237779958548caa9688a6b421601bff7cbf8579127fdb5c9a0c9"),
    "deployments-table-schema.json": (
        "2893074dbc0a2331f038bca22626cfdc65614c7d2009df908adbb403281f4dfa"
    ),
    "media-table-schema.json": ("79b3acb6e4431dd748829364b6df17c120774127a0091b9eaa7a012d9fae3867"),
    "observations-table-schema.json": (
        "b008021a15c575f38468f511d8a3fd6468d2a670c952f3914481fb3379e6232a"
    ),
}


@pytest.mark.parametrize(("name", "digest"), sorted(DIGESTS.items()))
def test_each_file_of_the_copy_is_the_standards_own_unedited_file(name: str, digest: str) -> None:
    content = files("pacha.publication").joinpath("camtrap_dp_1_0_2", name).read_bytes()

    assert hashlib.sha256(content).hexdigest() == digest


def test_the_copy_is_the_version_that_the_addresses_name() -> None:
    assert standard.VERSION == "1.0.2"
    assert standard.profile()["$defs"] == {"version": {"pattern": "1\\.0\\.2"}}
    assert standard.PROFILE_ADDRESS.split("/")[-2] == standard.VERSION
    assert {table.schema_address.split("/")[-2] for table in Table} == {standard.VERSION}


def test_a_table_names_its_file_and_the_address_of_its_schema() -> None:
    assert Table.MEDIA.file_name == "media.csv"
    assert Table.MEDIA.schema_address == (
        "https://raw.githubusercontent.com/tdwg/camtrap-dp/1.0.2/media-table-schema.json"
    )


def test_the_columns_of_a_table_come_in_the_order_of_its_schema() -> None:
    assert standard.column_names(Table.MEDIA)[:3] == ("mediaID", "deploymentID", "captureMethod")
    assert len(standard.column_names(Table.DEPLOYMENTS)) == 24


def test_the_profile_refers_to_the_two_profiles_that_the_check_registers_by_address() -> None:
    references = str(standard.profile())

    assert standard.DATA_PACKAGE_ADDRESS in references
    assert standard.GEOJSON_ADDRESS in references
    assert standard.geojson_profile()["title"] == "Geo JSON object"


def test_the_table_of_media_types_refuses_a_change() -> None:
    table = cast("dict[str, str]", standard.MEDIA_TYPES)

    with pytest.raises(TypeError):
        table[".xyz"] = "image/x-invented"
