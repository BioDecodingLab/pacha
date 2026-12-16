"""The domain classes of Publication and analysis: its entities, values and other classes.

Each class keeps the attributes and the method signatures of the class diagram. A value is a frozen
data class (C8 of D-1066), and a kind of a general class inherits from it, since it can replace the
general class everywhere (C11 of D-1066). A method's body raises NotImplementedError until the task
that needs it fills it (D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.

from dataclasses import dataclass
from typing import Self

from pacha.shared_kernel.dtos import AnalysisFilters, DefaultLicences
from pacha.shared_kernel.enumerations import SamplingDesign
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
    """The class diagrams name this type without its fields.

    ExportDestinationPort uses it. The task that first needs its fields gives them.
    """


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


class PublishedPackage:
    """One Camtrap DP package published from PACHA.

    PACHA keeps its version number, the package it is a new version of and the observation fields it
    carries as observation tags.
    """

    version_number: str
    title: str
    sampling_design: SamplingDesign
    surveys: frozenset[SurveyId]
    observation_tags: frozenset[ObservationFieldId]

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
        """
        raise NotImplementedError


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


class ReleaseRecord:
    """The signed record of the rule version and the record files that an export read.

    Each export carries one release record (strike S9, D-587, D-1097).
    """

    consensus_rule_version: RuleVersionNumber
    record_files_read: list[str]

    @classmethod
    def create(cls, rule_version: RuleVersionNumber, record_files: list[str]) -> Self:
        """Creates an object of this class with its mandatory attributes and links.

        Steps that call it: export_package 13.
        """
        raise NotImplementedError
