"""The copy of Camtrap DP 1.0.2 that travels with PACHA, read as plain JSON.

Camtrap DP is the published standard for camera-trap data, and PACHA's export follows it (D-083,
D-084, TC-5). The standard names its schemas by web address, and PACHA fetches no code or schema
while it runs, since an export must work without a connection (C17 of D-1066, QA-7, ADR-0029).
This module therefore reads the copies in ``camtrap_dp_1_0_2/``, whose README names their source
and licence. It holds the standard's addresses too, because a package names them and the check
swaps each for its copy.
"""

import json
from collections.abc import Mapping
from enum import StrEnum
from importlib.resources import files
from types import MappingProxyType
from typing import Final, cast

type Schema = dict[str, object]
"""A JSON document of the standard, as the JSON library reads it."""

VERSION: Final = "1.0.2"
"""The version of Camtrap DP that PACHA writes and checks against."""

_FOLDER: Final = "camtrap_dp_1_0_2"
_BASE: Final = f"https://raw.githubusercontent.com/tdwg/camtrap-dp/{VERSION}"

PROFILE_ADDRESS: Final = f"{_BASE}/camtrap-dp-profile.json"
"""The address that a package's ``profile`` names."""

DATA_PACKAGE_ADDRESS: Final = "https://specs.frictionlessdata.io/schemas/data-package.json"
"""The address of the Data Package profile, which the Camtrap DP profile extends."""

GEOJSON_ADDRESS: Final = "http://json.schemastore.org/geojson.json"
"""The address of the GeoJSON profile, which the Camtrap DP profile gives to ``spatial``."""

DESCRIPTOR_FILE: Final = "datapackage.json"
"""The name of the file that describes a package, as the Data Package standard fixes it."""

MEDIA_TYPES: Final[Mapping[str, str]] = MappingProxyType(
    {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".tif": "image/tiff",
        ".tiff": "image/tiff",
        ".bmp": "image/bmp",
        ".webp": "image/webp",
        ".heic": "image/heic",
        ".heif": "image/heif",
        ".3gp": "video/3gpp",
        ".avi": "video/x-msvideo",
        ".m2ts": "video/mp2t",
        ".m4v": "video/x-m4v",
        ".mkv": "video/x-matroska",
        ".mov": "video/quicktime",
        ".mp4": "video/mp4",
        ".mts": "video/mp2t",
        ".webm": "video/webm",
        ".wmv": "video/x-ms-wmv",
    }
)
"""The media type of each file that Media reads (D-1048), by extension in lower case.

Camtrap DP requires a type for each file, and a writer falls back to the family of the medium's
kind for an extension outside this table, which the standard's pattern accepts. The table is
read-only, so the writer and the scan of a package read the same entries.
"""


class Table(StrEnum):
    """The three tables of a Camtrap DP package, in the order of the standard's resources.

    Each value is the table's name in the descriptor and in its file name.
    """

    DEPLOYMENTS = "deployments"
    MEDIA = "media"
    OBSERVATIONS = "observations"

    @property
    def file_name(self) -> str:
        """The name of the CSV file that holds the table."""
        return f"{self.value}.csv"

    @property
    def schema_address(self) -> str:
        """The address that a package names as the schema of the table."""
        return f"{_BASE}/{self.value}-table-schema.json"

    @property
    def resource(self) -> dict[str, str]:
        """The entry that a package's descriptor gives this table, key by key.

        The writer puts this entry into ``datapackage.json``, and the check compares each entry
        of a package with it whole, so a receiver reads the table as the writer wrote it: a CSV
        file in UTF-8 that follows the standard's schema.
        """
        return {
            "name": self.value,
            "path": self.file_name,
            "profile": "tabular-data-resource",
            "format": "csv",
            "mediatype": "text/csv",
            "encoding": "utf-8",
            "schema": self.schema_address,
        }


def table_schema(table: Table) -> Schema:
    """Read the standard's schema of a table.

    Args:
        table: The table.

    Returns:
        The Table Schema, which lists the columns in the order that the CSV file follows.
    """
    return _read(f"{table.value}-table-schema.json")


def column_names(table: Table) -> tuple[str, ...]:
    """Name the columns of a table in the order that the standard fixes.

    Args:
        table: The table.

    Returns:
        The names; a CSV file of the table holds a header with exactly these labels.
    """
    fields = cast("list[dict[str, object]]", table_schema(table)["fields"])
    return tuple(str(field["name"]) for field in fields)


def profile() -> Schema:
    """Read the Camtrap DP profile, the JSON Schema that a package descriptor must satisfy."""
    return _read("camtrap-dp-profile.json")


def data_package_profile() -> Schema:
    """Read the Data Package profile that the Camtrap DP profile extends."""
    return _read("data-package.json")


def geojson_profile() -> Schema:
    """Read the GeoJSON profile that ``frictionless`` carries, for the package's ``spatial``."""
    text = files("frictionless").joinpath("assets", "profiles", "geojson.json").read_text("utf-8")
    return cast("Schema", json.loads(text))


def _read(name: str) -> Schema:
    text = files("pacha.publication").joinpath(_FOLDER, name).read_text("utf-8")
    return cast("Schema", json.loads(text))
