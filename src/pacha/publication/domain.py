"""The domain classes of Publication and analysis: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.

import re
import uuid
from dataclasses import dataclass
from typing import Final, Self

from pacha.shared_kernel.dtos import AnalysisFilters, DefaultLicences
from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    PersonId,
    PublishedPackageId,
    RuleVersionNumber,
    SurveyId,
)


@dataclass(frozen=True, slots=True)
class Detection:
    """The class diagrams name this type without its fields.

    Publication uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class ExportDestination:
    """A folder or a drive that an export writes to, and that a person lists its packages from.

    Attributes:
        path: The folder's path as the coordinator typed it.
    """

    path: str


@dataclass(frozen=True, slots=True)
class Grouping:
    """The class diagrams name this type without its fields.

    Publication uses it. The task that first needs its fields gives them.
    """


@dataclass(frozen=True, slots=True)
class Metric:
    """The class diagrams name this type without its fields.

    Publication uses it. The task that first needs its fields gives them.
    """


_VERSION_NUMBER: Final = re.compile(r"\d+\.\d+")
"""A version number: two whole numbers joined by a point, such as 1.0 or 2.1 (UC-11 V2.2)."""
_VERSION_INPUT: Final = "version"
"""The field of the export request that a refused version number names."""


def checked_version(version: str) -> str:
    """Give the version number back after checking that it is two whole numbers and a point.

    PACHA offers the next number by adding one to the minor number (UC-11 V2.2), so any other
    text could not be numbered after. The export calls this before it goes apart, so a typed
    number that is no number stops the call (C9 of D-1066).

    Args:
        version: The version number, such as «1.1».

    Returns:
        The same text.

    Raises:
        InvalidInputError: When the version is not two whole numbers joined by a point.
    """
    if not _VERSION_NUMBER.fullmatch(version):
        problem = "a version number is two whole numbers joined by a point, such as 1.0"
        raise InvalidInputError(_VERSION_INPUT, problem)
    return version


@dataclass(frozen=True, slots=True, kw_only=True)
class PublishedPackage:
    """One Camtrap DP package published from PACHA.

    PACHA keeps its version number, the package it is a new version of and the observation fields it
    carries as observation tags. The class is frozen and its constructor checks the number, so no
    package ever holds a number that cannot be numbered after (C9 of D-1066).

    Attributes:
        id: The package's identifier, which a later version names as its earlier package.
        version_number: The package's version, such as «1.1».
        title: The title the coordinator gave.
        sampling_design: The design of the package; each design keeps its own line of versions.
        surveys: The surveys of the design that the package holds.
        observation_tags: The observation fields that the package carries as tags.
        new_version_of: The package that this one is a new version of, or None for a first one.
    """

    id: PublishedPackageId
    version_number: str
    title: str
    sampling_design: SamplingDesign
    surveys: frozenset[SurveyId]
    observation_tags: frozenset[ObservationFieldId]
    new_version_of: PublishedPackageId | None

    def __post_init__(self) -> None:
        """Refuse a version number that is no two whole numbers joined by a point.

        Raises:
            InvalidInputError: When the version is not two whole numbers joined by a point.
        """
        checked_version(self.version_number)

    @classmethod
    def create(  # noqa: PLR0913, PLR0917  # pylint: disable=too-many-arguments,too-many-positional-arguments  # The class diagram fixes this method's parameters.
        cls,
        design: SamplingDesign,
        title: str,
        version: str,
        surveys: frozenset[SurveyId],
        earlier_package: PublishedPackageId | None,
        observation_tags: frozenset[ObservationFieldId],
    ) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: export_package 9.

        Args:
            design: The package's sampling design (Q4).
            title: The title she gave (Q3).
            version: The version number she typed, or the next in order (Q2).
            surveys: The surveys of its design (Q5).
            earlier_package: The package it is a new version of, or None (Q6).
            observation_tags: The fields it carries as observation tags (Q7).

        Returns:
            The package, under a new identifier.

        Raises:
            InvalidInputError: When the version is not two whole numbers joined by a point.
        """
        return cls(
            id=PublishedPackageId(uuid.uuid4()),
            version_number=version,
            title=title,
            sampling_design=design,
            surveys=surveys,
            observation_tags=observation_tags,
            new_version_of=earlier_package,
        )


class NamedView:
    """The filters that an expert keeps under a name on this computer (UC-21 V13.2).

    Publication and analysis keeps each named view as a record in its own file (strike S14, D-1050,
    D-1057).
    """

    name: str
    filters: AnalysisFilters
    person: PersonId

    @classmethod
    def create(cls, expert: PersonId, name: str, filters: AnalysisFilters) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: keep_view 3.
        """
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """A figure of an analysis, computed when asked and never stored (D-204, D-792)."""


@dataclass(frozen=True, slots=True)
class LicenceRecord:
    """The default data licence and the default media licence of the organisation's exports.

    Each record supersedes the one before, and every export starts with the licences of the latest
    record (D-265). The record never changes once made, so the class is frozen (C8 of D-1066).

    Attributes:
        default_data_licence: The licence of the data, or None while the organisation has none.
        default_media_licence: The licence of the media files, or None while it has none.
    """

    default_data_licence: str | None
    default_media_licence: str | None

    @classmethod
    def create(
        cls,
        default_data_licence: str | None,
        default_media_licence: str | None,
        previous: DefaultLicences,
    ) -> Self:
        """Create the record that supersedes the licences in force.

        Steps that call it: set_default_licences 3.

        Args:
            default_data_licence: The new data licence, or None to keep the one in force.
            default_media_licence: The new media licence, or None to keep the one in force.
            previous: The licences in force, each an empty text while the organisation has none.

        Returns:
            The record, which carries both licences, so the latest record alone gives the pair.
        """
        # The record supersedes the pair it read (message 2 of the sequence diagram), so a
        # licence left out keeps the one in force, and an empty text there means none (D-265).
        return cls(
            default_data_licence=_kept(default_data_licence, previous.data_licence),
            default_media_licence=_kept(default_media_licence, previous.media_licence),
        )


def _kept(given: str | None, in_force: str) -> str | None:
    """Give the licence a record carries: the given one, else the one in force, else None."""
    if given is not None:
        return given
    return in_force or None


@dataclass(frozen=True, slots=True)
class ReleaseRecord:
    """The signed record of the rule version and the record files that an export read.

    Each export carries one release record (strike S9, D-587, D-1097). The record never changes
    once made, so the class is frozen (C8 of D-1066).

    Attributes:
        id: The record's own identifier, so a second handing of the record writes no second row.
        consensus_rule_version: The version of the consensus rule that weighed the answers.
        record_files_read: The fingerprint of each record file that the export read.
    """

    id: uuid.UUID
    consensus_rule_version: RuleVersionNumber
    record_files_read: list[str]

    @classmethod
    def create(cls, rule_version: RuleVersionNumber, record_files: list[str]) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: export_package 13.

        Args:
            rule_version: The version of the consensus rule in force (Q8).
            record_files: The record files that the export used (Q8).

        Returns:
            The record, under a new identifier.
        """
        return cls(uuid.uuid4(), rule_version, record_files)
