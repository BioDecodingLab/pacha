"""The contract binding of export_package: a coordinator writes the packages of an invented season.

The season sits in the real files of the Field register, Media and Annotation, and the export
reads them through real DuckDB, validates the package with the real frictionless and writes it
whole to a folder of the test (QA-7, UC-11 main.3, main.4). A plain call exports an internal
package of references. Each clause that needs another state arranges it: a camera tilt of 120
degrees fails the validation, coordinates typed into a station's name reach the scan, and a
request for publication makes the package records (Q1 to Q7). Every call also leaves its release
record (Q8).
"""

import uuid

from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import ExportPurpose, Role, SamplingDesign
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PublishedPackageId
from tests.contract_bindings.publication.table import Arguments, Binding, opener
from tests.support.publication import (
    RULE_VERSION,
    TITLE,
    PackageKept,
    PublicationWorld,
    arrange_earlier_package,
)
from tests.support.publication_season import SEASON

EARLIER = PublishedPackageId(uuid.UUID(int=8000))
"""The package that a new version names: version 1.0 of the season's survey."""
EAST_STATION = uuid.UUID(int=11)
"""The open station of the season, whose name a person may type a place into."""
_LICENCES = frozenset({"CC0", "CC BY 4.0", "CC BY-NC 4.0"})


def _arguments(world: PublicationWorld, **changes: object) -> Arguments:
    """Arrange the season and what an export reads, and give the call's arguments."""
    world.season()
    world.arrange_export()
    return {"coordinator": world.coordinator, "request": world.request(**changes)}


def _plain(world: PublicationWorld) -> Arguments:
    return _arguments(world)


def _tilted(world: PublicationWorld) -> Arguments:
    arguments = _arguments(world)
    # Camtrap DP allows a tilt from -90 to 90 degrees, so 120 fails the validation (UC-11 E3).
    world.change(Module.FIELD_REGISTER, "deployment", SEASON.east, camera_tilt=120.0)
    return arguments


def _typed_coordinates(world: PublicationWorld) -> Arguments:
    arguments = _arguments(world)
    # A person typed the exact place into the station's name, which the table writes (UC-11 E8).
    world.change(
        Module.FIELD_REGISTER, "station", EAST_STATION, location_name="Cerca de -0.4512, -78.1406"
    )
    return arguments


def _publication(world: PublicationWorld) -> Arguments:
    return _arguments(world, purpose=ExportPurpose.PUBLICATION)


def _new_version(world: PublicationWorld) -> Arguments:
    arguments = _arguments(world, purpose=ExportPurpose.PUBLICATION, earlier_package=EARLIER)
    arrange_earlier_package(world.files, EARLIER)
    return arguments


def _request(args: Arguments) -> ExportRequest:
    request = args["request"]
    assert isinstance(request, ExportRequest)  # The binding's arrangers build it.
    return request


def _surveys_exist(world: PublicationWorld, args: Arguments) -> bool:
    request = _request(args)
    earlier = request.earlier_package
    return all(world.survey_exists(survey) for survey in request.scope.surveys) and (
        earlier is None
        or bool(
            world.files.owner_file(Module.PUBLICATION).rows(
                'SELECT 1 FROM "published_package" WHERE "id" = ?', (str(earlier),)
            )
        )
    )


def _ready(world: PublicationWorld, args: Arguments) -> bool:
    request = _request(args)
    reaches = bool(world.deployments().sampling_designs_of(request.scope))
    licensed = request.purpose is not ExportPurpose.PUBLICATION or request.data_licence in _LICENCES
    return reaches and request.title != "" and licensed


def _coordinator_exists(world: PublicationWorld, args: Arguments) -> bool:
    return world.exists(args["coordinator"])


def _coordinator_holds_the_role(world: PublicationWorld, args: Arguments) -> bool:
    return world.holds_role(args["coordinator"], Role.COORDINATOR)


def _password_given(world: PublicationWorld, args: Arguments) -> bool:
    request = _request(args)
    asked = request.exact_places or request.people_files
    people_ok = not request.people_files or (
        request.purpose is ExportPurpose.INTERNAL and world.organisations.includes_people_media()
    )
    return (not asked or request.password is not None) and people_ok


def _made(world: PublicationWorld) -> list[PackageKept]:
    """Read the package records that the call kept, not the earlier package that it followed."""
    return [package for package in world.packages() if package.id != str(EARLIER)]


def _kept(world: PublicationWorld) -> PackageKept:
    """Read the one package record that the call kept."""
    (found,) = _made(world)
    return found


open_world = opener(
    Binding(
        plain=_plain,
        meets={
            "P1": _coordinator_exists,
            "P2": _coordinator_holds_the_role,
            "P3": _surveys_exist,
            "P4": _ready,
            "P5": _password_given,
        },
        holds={
            "Q1": lambda world, _: len(_made(world)) == 1,
            "Q2": lambda world, _: _kept(world).version == "1.1",
            "Q3": lambda world, _: _kept(world).title == TITLE,
            "Q4": lambda world, _: _kept(world).design == SamplingDesign.SIMPLE_RANDOM,
            "Q5": lambda world, _: _kept(world).surveys == {str(SEASON.survey)},
            "Q6": lambda world, _: _kept(world).earlier == str(EARLIER),
            "Q7": lambda world, _: _kept(world).tags == {str(SEASON.fields["Coat"])},
            "Q8": lambda world, _: (
                world.releases() == [(RULE_VERSION, [f"{n:064x}" for n in range(3)])]
            ),
        },
        arranged={
            "X1": _tilted,
            "X2": _typed_coordinates,
            "Q1": _publication,
            "Q2": _new_version,
            "Q3": _publication,
            "Q4": _publication,
            "Q5": _publication,
            "Q6": _new_version,
            "Q7": _publication,
        },
    )
)
