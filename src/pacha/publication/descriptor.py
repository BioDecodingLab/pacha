"""The descriptor of a Camtrap DP package, ``datapackage.json``.

The descriptor names the package, its resources and the facts that the profile of Camtrap DP 1.0.2
requires: the creation moment, the contributors, the project, the places, the dates and the taxa
(UC-11 main.4, QA-7). A package for publication adds its version and the package that it replaces
as ``IsNewVersionOf`` (UC-11 V2). A contributor carries a name and a role, and no e-mail (D-762).
"""

import datetime as dt
import re
import unicodedata
import uuid
from collections.abc import Iterable
from enum import StrEnum
from typing import Final

from pacha.publication.cell_text import instant_text
from pacha.publication.levels import level_name
from pacha.publication.metadata import PackageMetadata
from pacha.publication.rows import DeploymentRow, PackageSources
from pacha.publication.standard import PROFILE_ADDRESS, Table
from pacha.shared_kernel.enumerations import CaptureMethod, SamplingDesign

type Descriptor = dict[str, object]

_NO_NAME: Final = "camera-trap-data"
"""The package name for a title that holds no letter or digit."""

# The Data Package standard writes a licence by the name that its registry gives. A package for
# publication offers these three licences (UC-11 V1, D-385), which GBIF accepts.
_LICENCE_NAMES: Final = {
    "CC0": "CC0-1.0",
    "CC BY 4.0": "CC-BY-4.0",
    "CC BY-NC 4.0": "CC-BY-NC-4.0",
}

PUBLICATION_LICENCES: Final = frozenset(_LICENCE_NAMES)
"""The data licences that a package for publication may carry, as a coordinator writes them."""


class ContributorRole(StrEnum):
    """Camtrap DP's five contributor roles, each under the name that the standard writes."""

    CONTACT = "contact"
    PRINCIPAL_INVESTIGATOR = "principalInvestigator"
    RIGHTS_HOLDER = "rightsHolder"
    PUBLISHER = "publisher"
    CONTRIBUTOR = "contributor"


_ROLES: Final = {role.value.lower(): role for role in ContributorRole}
"""The roles by their names in lower case, which a coordinator's wording is matched against."""


def package_name(title: str, design: SamplingDesign) -> str:
    """Name a package from its title and its sampling design.

    The name is the Data Package standard's: lower-case letters, digits and hyphens. The design
    joins the title, because a request that spans several designs writes one package for each
    and every package of the request carries the same title (D-766).

    Args:
        title: The title that the coordinator gave.
        design: The package's sampling design.

    Returns:
        The name, such as «monitoreo-2025-simple-random».
    """
    words = re.sub(r"(?<=[a-z])(?=[A-Z])", "-", design.value).lower()
    return f"{_slug(title) or _NO_NAME}-{words}"


def _slug(text: str) -> str:
    """Spell a text with lower-case ASCII letters and digits, a hyphen between the words."""
    return re.sub(r"[^a-z0-9]+", "-", _ascii(text).lower()).strip("-")


def _ascii(text: str) -> str:
    """Drop the accents of a text and every character that has no ASCII form."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


def package_descriptor(
    sources: PackageSources, metadata: PackageMetadata, *, media_level: bool = False
) -> Descriptor:
    """Build the descriptor of one package.

    Args:
        sources: What the package holds.
        metadata: What no table holds.
        media_level: Whether ``observations.csv`` holds a row of the level «media», which the
            project's metadata then names.

    Returns:
        The descriptor, ready to write as JSON. A key that the facts cannot fill is left out, so
        the validation names it when the profile requires it, as with the places of a package
        whose deployments have none.
    """
    descriptor: Descriptor = {
        "profile": PROFILE_ADDRESS,
        "name": package_name(metadata.title, sources.design),
        "title": metadata.title,
        "description": _description(sources, metadata),
        "created": metadata.created.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "contributors": [_contributor(item.name, item.role) for item in metadata.contributors],
        "licenses": [
            _licence(metadata.licences.data, "data"),
            _licence(metadata.licences.media, "media"),
        ],
        "project": _project(sources, metadata, media_level=media_level),
        "taxonomic": [{"scientificName": name} for name in _scientific_names(sources)],
    }
    descriptor.update(_spatial(sources, metadata))
    descriptor.update(_temporal(sources.deployments))
    descriptor.update(_version(metadata))
    descriptor["resources"] = [table.resource for table in Table]
    return descriptor


def _description(sources: PackageSources, metadata: PackageMetadata) -> str:
    """Say what the package is, its level of evidence and the tags that its observations carry."""
    names = sorted({tag.name for row in sources.observations for tag in row.tags})
    tags = f" Observation tags: {', '.join(names)}." if names else ""
    return (
        "Camera-trap data exported from PACHA. "
        f"Evidence level: {level_name(metadata.evidence_level)}.{tags}"
    )


def _contributor(name: str, role: str) -> Descriptor:
    """Give a contributor the standard's role that the coordinator's wording names, if any."""
    named = _ROLES.get(re.sub(r"[^a-z]", "", role.lower()), ContributorRole.CONTRIBUTOR)
    return {"title": name, "role": named.value}


def _licence(text: str, scope: str) -> Descriptor:
    """Describe a licence by the name that the Data Package standard knows.

    The standard accepts letters, digits and the marks «-», «.» and «_» in a licence's name. A
    licence outside the registry keeps its words in the title and takes a name spelled with
    those characters, so an internal package can carry any licence text. Each run of other
    characters becomes one hyphen, and no hyphen stays at either end.
    """
    known = _LICENCE_NAMES.get(text)
    if known is not None:
        return {"name": known, "scope": scope}
    name = re.sub(r"[^a-zA-Z0-9._]+", "-", _ascii(text)).strip("-")
    return {"name": name, "title": text, "scope": scope}


def _project(
    sources: PackageSources, metadata: PackageMetadata, *, media_level: bool
) -> Descriptor:
    methods = {item.capture_method for item in sources.media}
    return {
        "title": metadata.title,
        "samplingDesign": sources.design.value,
        "captureMethod": [item.value for item in CaptureMethod if item in methods],
        "individualAnimals": any(row.individual for row in sources.observations),
        "observationLevel": ["media", "event"] if media_level else ["event"],
    }


def _scientific_names(sources: PackageSources) -> list[str]:
    return sorted({row.scientific_name for row in sources.observations if row.scientific_name})


def _spatial(sources: PackageSources, metadata: PackageMetadata) -> Descriptor:
    """Bound the package's places with the box that holds them, as GeoJSON writes a polygon."""
    places = [metadata.places.of(item.station) for item in sources.deployments]
    found = [place for place in places if place is not None]
    if not found:
        return {}
    west, east = min(p.longitude for p in found), max(p.longitude for p in found)
    south, north = min(p.latitude for p in found), max(p.latitude for p in found)
    corners = [[west, south], [east, south], [east, north], [west, north], [west, south]]
    return {"spatial": {"type": "Polygon", "coordinates": [corners]}}


def _temporal(deployments: Iterable[DeploymentRow]) -> Descriptor:
    """Give the days of the first start and of the last end, each at its deployment's offset."""
    starts = [(item.period.start, item.utc_offset) for item in deployments]
    ends = [(item.period.end, item.utc_offset) for item in deployments if item.period.end]
    temporal: Descriptor = {}
    if starts:
        temporal["start"] = instant_text(*min(starts))[:10]
    if ends:
        temporal["end"] = instant_text(*max(ends))[:10]
    return {"temporal": temporal} if temporal else {}


def _version(metadata: PackageMetadata) -> Descriptor:
    """Give a package for publication its identifier, number and earlier package (UC-11 V2)."""
    published = metadata.published
    if published is None:
        return {}
    descriptor: Descriptor = {"id": _urn(published.package), "version": published.number}
    if published.earlier is not None:
        descriptor["relatedIdentifiers"] = [
            {
                "relationType": "IsNewVersionOf",
                "relatedIdentifier": _urn(published.earlier),
                "relatedIdentifierType": "URN",
            }
        ]
    return descriptor


def _urn(package: uuid.UUID) -> str:
    return f"urn:uuid:{package}"
