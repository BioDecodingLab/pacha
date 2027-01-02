"""What an export would hold and leave out, counted from the rows that the export itself builds.

The preview reads the packages as ``export_package`` does and applies the same rules to them, so
the numbers that the coordinator confirms are the numbers that the export then writes (UC-11
main.2). It moves no file and opens no file of its own: the rows come from ``read_packages``, and
``plan_files`` decides which media files stay out and why.

A package counts in the preview only when it holds an observation at the chosen level. A scope in
which no package does reaches no evidence level, which the screen says before it asks anything
else (UC-11 E1).
"""

from collections import Counter
from collections.abc import Mapping
from typing import Final

from pacha.publication.package import (
    FilePlan,
    Mark,
    OrganisationChoices,
    Withheld,
    marks_of,
    plan_files,
)
from pacha.publication.places import carries_exact_places, protect
from pacha.publication.rows import ObservationType, PackageSources
from pacha.shared_kernel.dtos import ExportPreview, ExportRequest, LeftOut, PackagePreview
from pacha.shared_kernel.enumerations import (
    ExportLeftOutReason,
    ExportPurpose,
    PackageMark,
    SamplingDesign,
)
from pacha.shared_kernel.identifiers import ObservationFieldId, StationId

# A file kept out for a reason that the preview names. A file that the local store lacks and one
# that carries GPS data have no reason of the preview's list, so they count under no reason: the
# first is the case of UC-11 E5, which its own query lists, and the second leaves with its row.
_FILE_REASONS: Final[Mapping[Withheld, ExportLeftOutReason]] = {
    Withheld.NO_PERSON_ANSWER: ExportLeftOutReason.NO_PERSON_ANSWER,
    Withheld.PROTECTED_STATION: ExportLeftOutReason.PROTECTED_STATION,
}
_MARKS: Final[Mapping[Mark, PackageMark]] = {
    Mark.PEOPLE: PackageMark.INTERNAL_PEOPLE,
    Mark.EXACT_PLACES: PackageMark.INTERNAL_EXACT_COORDINATES,
}


def preview_of(
    read: Mapping[SamplingDesign, PackageSources],
    request: ExportRequest,
    choices: OrganisationChoices,
    tags: frozenset[ObservationFieldId],
) -> ExportPreview:
    """Count what the packages of a request would hold, and what they would leave out.

    A medium that two packages hold counts in each, as it goes into each (D-766). A station counts
    once for its rounded place, and a restricted field once, since the coordinator restricted that
    field once (D-360), whatever the number of packages that hold them.

    Args:
        read: The rows of each design's package, as ``read_packages`` gives them.
        request: The export's request.
        choices: The organisation's two signed choices, which decide which files may leave.
        tags: The observation fields that PACHA lets a package carry as tags.

    Returns:
        The preview: a line for each package that holds an observation, the counts left out by
        reason in the order of the reasons' list, the tags the packages carry and the marks that
        make them internal.

    Raises:
        ProtectedStationWithoutCodeError: When a protected station of a package for publication
            has no random code, so the package could not hide its name.
    """
    left: Counter[ExportLeftOutReason] = Counter()
    packages = []
    carried: set[ObservationFieldId] = set()
    stations: set[StationId] = set()
    restricted: set[ObservationFieldId] = set()
    for design, package in read.items():
        protected = protect(package, request)
        plan = plan_files(protected, request, choices)
        _count_files(left, plan, request)
        left[ExportLeftOutReason.FIELD_BELOW_EVIDENCE_LEVEL] += (
            package.left_out.sequences_below_level
        )
        restricted |= package.left_out.restricted_fields
        left[ExportLeftOutReason.MEDIUM_IN_PAPELERA_OR_ERASED] += package.left_out.trashed_media
        # A behaviour with several spans gives one row for each, so the count is of sequences.
        left[ExportLeftOutReason.UNCLASSIFIED_SEQUENCE] += len(
            {
                row.sequence
                for row in package.observations
                if row.observation_type is ObservationType.UNCLASSIFIED
            }
        )
        stations |= {
            item.station.id for item in package.deployments if item.station.position is not None
        }
        if package.observations:
            packages.append(_package_line(design, package))
            carried |= tags & package.tag_fields
    if not carries_exact_places(request):
        left[ExportLeftOutReason.EXACT_COORDINATES] += len(stations)
    left[ExportLeftOutReason.RESTRICTED_FIELD] = len(restricted)
    return ExportPreview(
        evidence_level=request.evidence_level,
        packages=tuple(packages),
        left_out=tuple(
            LeftOut(reason=reason, count=left[reason])
            for reason in ExportLeftOutReason
            if left[reason]
        ),
        observation_tags=tuple(sorted(carried, key=str)),
        package_marks=frozenset(_MARKS[mark] for mark in marks_of(request)),
    )


def _count_files(
    left: Counter[ExportLeftOutReason], plan: FilePlan, request: ExportRequest
) -> None:
    """Add what stays out of one package's files to the counts, each under its reason."""
    # The same files stay out of an internal package by the coordinator's choice and out of a
    # package for publication by the rule of D-760, so the preview names the reason that fits the
    # purpose.
    people = (
        ExportLeftOutReason.PERSON_OR_VEHICLE_IN_ANSWER_OR_PROPOSAL
        if request.purpose is ExportPurpose.PUBLICATION
        else ExportLeftOutReason.MEDIA_SHOWING_PEOPLE
    )
    left[people] += plan.count(Withheld.PERSON_OR_VEHICLE)
    for withheld, reason in _FILE_REASONS.items():
        left[reason] += plan.count(withheld)
    # The sound stays out of a clip whose file goes in, so the preview counts those clips.
    left[ExportLeftOutReason.CLIP_SOUND] += len(plan.silenced)


def _package_line(design: SamplingDesign, package: PackageSources) -> PackagePreview:
    names = {row.scientific_name for row in package.observations if row.scientific_name}
    individuals = {row.individual for row in package.observations if row.individual}
    return PackagePreview(
        design=design,
        deployments=len(package.deployments),
        media=len(package.media),
        observations=len(package.observations),
        species=tuple(sorted(names)),
        individuals=len(individuals),
    )
