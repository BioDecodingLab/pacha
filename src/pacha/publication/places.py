"""Keep each station's exact place and a protected station's name out of a package (QA-0, D-355).

Every file that leaves PACHA shows every station at about 11 km, except a package that a
coordinator locks with the exact places (D-951, D-952). A station that an answer or a program's
guess tied to a sensitive species stays protected, and a package for publication hides its name
and its code as well (UC-11 V1; D-949). This module turns the rows of a package into rows that
already follow those rules, so the writer of the tables writes them as they are and decides nothing.

For example, a station at -0.4512, -78.1406 goes out at -0.5, -78.1 with an uncertainty of 11,000 m.
A protected station coded «ST09» goes out as «X7Q2», its deployment «ST09_R1» as «X7Q2_R1», and
its location name goes out empty. The code goes too wherever another row mentions it: an
observation at an open station that says «same tapir as at ST09» says «same tapir as at X7Q2».
"""

import dataclasses
import re
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import Final

from pacha.publication.metadata import Places
from pacha.publication.rows import (
    DeploymentRow,
    MediumRow,
    ObservationRow,
    ObservationTag,
    PackageSources,
    StationRow,
)
from pacha.shared_kernel.dtos import ExportRequest, Position
from pacha.shared_kernel.enumerations import ExportPurpose
from pacha.shared_kernel.identifiers import StationId

PUBLISHED_UNCERTAINTY_METRES: Final = 11_000
"""The coordinate uncertainty of a place at 0.1 degree, in metres: the width of its cell.

A circle around the cell's centre that holds the whole cell has a radius of about 7,900 m at the
equator, so the width errs on the safe side (D-952).
"""
_GRID: Final = Decimal("0.1")


class ProtectedStationWithoutCodeError(ValueError):
    """A protected station has no random code, so no package for publication can hide its code."""


def rounded(position: Position) -> Position:
    """Round a place to 0.1 degree, about 11 km (UC-11 V1; D-949, D-952).

    The rounding reads the shortest decimal text of each coordinate and sends a half away from
    zero, so -0.45 gives -0.5 and 0.25 gives 0.3 as a person who rounds by hand would give them.

    Args:
        position: The place, in degrees.

    Returns:
        The place on the grid of 0.1 degree. A coordinate that rounds to zero is zero, never -0.0.
    """
    return Position(latitude=_tenth(position.latitude), longitude=_tenth(position.longitude))


def _tenth(degrees: float) -> float:
    cell = Decimal(repr(degrees)).quantize(_GRID, rounding=ROUND_HALF_UP)
    return float(cell) + 0.0  # Adding zero turns -0.0 into 0.0.


def places_of(request: ExportRequest) -> Places:
    """Say how the tables of the request's package carry the deployments' places.

    Args:
        request: The export's request.

    Returns:
        Exact places without an uncertainty for an internal package that asks for them, and the
        generalised places with the uncertainty of 0.1 degree for every other package.
    """
    if _carries_exact_places(request):
        return Places(exact=True)
    return Places(exact=False, uncertainty=PUBLISHED_UNCERTAINTY_METRES)


def exact_places(sources: PackageSources) -> tuple[Position, ...]:
    """List the exact place of each station of a package, which the scan looks for in its files.

    Args:
        sources: The rows of the package as the reads gave them, before ``protect`` took the
            exact places out of them.

    Returns:
        The places, one for each station that has one, in the order of the deployments.
    """
    found = {item.station.id: item.station.position for item in sources.deployments}
    return tuple(place for place in found.values() if place is not None)


def protect(sources: PackageSources, request: ExportRequest) -> PackageSources:
    """Make the rows of a package carry only the places and names that its request lets out.

    A package without the exact places holds no exact place in its rows, only the place rounded to
    0.1 degree. A package for publication also hides each protected station's name and replaces
    its code with its random code in every text of every row of the package, whichever station
    the row belongs to, so a row of an open station that mentions the code loses it too
    (UC-11 V1.4). The texts are the following:

    - A deployment's code and feature type, its camera's identifier, make and model, and its
      station's code and name.
    - A medium's file name.
    - An observation's scientific name, life stage, sex, behaviour, individual, comments and tags.

    The rows are all that this function sees. The descriptor's title and description are no row,
    so the task that writes the descriptor must replace the code there too.

    Args:
        sources: The rows of one package, from ``read_packages``.
        request: The export's request.

    Returns:
        The rows with the places and names changed. A file's name in a row is a reference and
        names no file that leaves, so the change never renames a file that a package copies.

    Raises:
        ProtectedStationWithoutCodeError: When a package for publication holds a protected station
            that has no random code, since nothing could take the station's code out of it.
    """
    hiding = _Hiding(
        item.station
        for item in sources.deployments
        if request.purpose is ExportPurpose.PUBLICATION and item.station.protected
    )
    return dataclasses.replace(
        sources,
        deployments=tuple(_deployment(item, request, hiding) for item in sources.deployments),
        media=tuple(_medium(item, hiding) for item in sources.media),
        observations=tuple(_observation(item, hiding) for item in sources.observations),
    )


def _carries_exact_places(request: ExportRequest) -> bool:
    """Tell whether the request's package may carry exact places: only an internal one that asks."""
    return request.exact_places and request.purpose is ExportPurpose.INTERNAL


class _Hiding:
    """The protected stations that a package for publication hides, each with its random code.

    The constructor keeps the rule that makes the hiding possible: every station that it takes has
    a random code. Without one, a text could not lose the station's code, so the package would
    leak it (D-949).
    """

    def __init__(self, stations: Iterable[StationRow]) -> None:
        by_station: dict[StationId, str] = {}
        by_code: dict[str, str] = {}
        for station in stations:
            if not station.random_code:
                message = f"the protected station {station.code} has no random code"
                raise ProtectedStationWithoutCodeError(message)
            by_station[station.id] = station.random_code
            by_code[station.code] = station.random_code
        self._by_station = by_station
        # One group for each code, as the station writes it, so the group that matched names the
        # random code. A lookup by the folded case of the match fails in two ways: «ß» folds to
        # «ss», so a pattern of folded codes never matches «STß1», and a dotless i matches «i»
        # in the pattern but keeps its own fold (D-949).
        self._replacements = tuple(by_code.values())
        # The code counts only as a whole: «ST09» is inside «ST09_R1» and «IMG_ST09_0001.JPG»,
        # where an underscore or a dot borders it, and is not inside «ST090», another station's
        # code. The borders also settle two codes where one starts the other, «ST1» and «ST10».
        joined = "|".join(f"({re.escape(code)})" for code in by_code)
        self._pattern = re.compile(
            rf"(?<![A-Za-z0-9])(?:{joined})(?![A-Za-z0-9])", flags=re.IGNORECASE
        )

    def random_code_of(self, station: StationId) -> str | None:
        """Give the random code of a protected station, or None for a station that stays open."""
        return self._by_station.get(station)

    def text(self, text: str) -> str:
        """Replace each protected station's code in a text by its random code, whatever its case."""
        if not self._replacements:
            return text
        return self._pattern.sub(self._replacement, text)

    def _replacement(self, found: re.Match[str]) -> str:
        """Give the random code of the one code that matched, since the codes are alternatives."""
        groups = zip(self._replacements, found.groups(), strict=True)
        return next(random_code for random_code, group in groups if group is not None)

    def optional(self, text: str | None) -> str | None:
        """Do the same for a text that a row may lack."""
        return None if text is None else self.text(text)


def _deployment(
    deployment: DeploymentRow, request: ExportRequest, hiding: _Hiding
) -> DeploymentRow:
    station = deployment.station
    if not _carries_exact_places(request):
        place = station.position or station.generalised_position
        station = dataclasses.replace(
            station, position=None, generalised_position=None if place is None else rounded(place)
        )
    camera = deployment.camera
    return dataclasses.replace(
        deployment,
        code=hiding.text(deployment.code),
        camera=dataclasses.replace(
            camera,
            identifier=hiding.text(camera.identifier),
            make=hiding.optional(camera.make),
            model=hiding.optional(camera.model),
        ),
        station=_station(station, hiding),
        feature_type=hiding.optional(deployment.feature_type),
    )


def _station(station: StationRow, hiding: _Hiding) -> StationRow:
    random_code = hiding.random_code_of(station.id)
    if random_code is not None:
        return dataclasses.replace(station, code=random_code, location_name=None)
    return dataclasses.replace(
        station,
        code=hiding.text(station.code),
        location_name=hiding.optional(station.location_name),
    )


def _medium(medium: MediumRow, hiding: _Hiding) -> MediumRow:
    return dataclasses.replace(medium, file_name=hiding.text(medium.file_name))


def _observation(observation: ObservationRow, hiding: _Hiding) -> ObservationRow:
    return dataclasses.replace(
        observation,
        scientific_name=hiding.optional(observation.scientific_name),
        life_stage=hiding.optional(observation.life_stage),
        sex=hiding.optional(observation.sex),
        behavior=hiding.optional(observation.behavior),
        individual=hiding.optional(observation.individual),
        comments=hiding.optional(observation.comments),
        tags=tuple(
            ObservationTag(hiding.text(tag.name), hiding.text(tag.value), tag.field)
            for tag in observation.tags
        ),
    )
