"""The facts about a package that no table holds: its title, contributors, licences and version.

The coordinator gives most of these in the export request and her surveys give the rest. A task
that exports gathers them into one ``PackageMetadata`` for each package, and the writer of the
descriptor and of the tables reads that value alone (UC-11 main.1; Q2 to Q7 of ``export_package``).
"""

import datetime as dt
from dataclasses import dataclass, field

from pacha.publication.rows import StationRow
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.enumerations import EvidenceLevel
from pacha.shared_kernel.identifiers import PublishedPackageId


@dataclass(frozen=True, slots=True)
class Contributor:
    """A person or an institution that took part in the survey, named without an e-mail (D-762).

    Attributes:
        name: The person's name or the institution's name, as the survey keeps it.
        role: The role as the survey keeps it. The descriptor writes it as Camtrap DP's term when
            it names one of the five terms, and as «contributor» otherwise.
    """

    name: str
    role: str


@dataclass(frozen=True, slots=True)
class Licences:
    """The two licences of a package (UC-11 main.1).

    Attributes:
        data: The licence of the tables and the descriptor, such as «CC BY 4.0».
        media: The licence of the media files, which a package that names references only still
            carries.
    """

    data: str
    media: str


@dataclass(frozen=True, slots=True)
class Places:
    """How the deployments' places go into the table, which the rules of what leaves decide.

    Attributes:
        exact: Whether the table carries each station's exact place, its ``position``. Without
            it the table carries the station's ``generalised_position``, so a task that rounds
            the places or hides a protected station hands the writer rows that already say so.
        uncertainty: The coordinate uncertainty in metres that the table records for every
            deployment, or None to leave the column empty (UC-11 V1).
    """

    exact: bool = False
    uncertainty: int | None = None

    def of(self, station: StationRow) -> Position | None:
        """Give the place that the table writes for a station.

        Args:
            station: The station of a deployment.

        Returns:
            The exact place or the generalised one, as ``exact`` says; None while the station has
            none, which the validation then reports.
        """
        return station.position if self.exact else station.generalised_position


@dataclass(frozen=True, slots=True)
class PublishedVersion:
    """What a package for publication keeps of its version (UC-11 V2, Q2 and Q6).

    Attributes:
        package: The identifier of this package, which a later version names as its earlier one.
        number: The version number, such as «1.0» or «1.1».
        earlier: The package that this one is a new version of, or None for a first version.
    """

    package: PublishedPackageId
    number: str
    earlier: PublishedPackageId | None = None


@dataclass(frozen=True, slots=True)
class PackageMetadata:  # pylint: disable=too-many-instance-attributes  # One per fact of the descriptor that no table holds.
    """Everything that the descriptor and the tables need beyond the rows of the export.

    Attributes:
        title: The title that the coordinator gave.
        contributors: The people and institutions of the surveys that the package holds.
        licences: The data licence and the media licence.
        evidence_level: The level of evidence of the observations, which the description names.
        classified_by: The method that classified the observations, which every observation row
            names, such as «PACHA, regla de consenso v7». It names no person.
        created: The moment that the export made the package, with its time zone.
        published: The version of a package for publication, or None for an internal package,
            which takes no number (UC-11 V2).
        places: How the deployments' places go into the table.
    """

    title: str
    contributors: tuple[Contributor, ...]
    licences: Licences
    evidence_level: EvidenceLevel
    classified_by: str
    created: dt.datetime
    published: PublishedVersion | None = None
    places: Places = field(default_factory=Places)

    def __post_init__(self) -> None:
        """Refuse a creation moment without its time zone.

        Raises:
            ValueError: When ``created`` carries no time zone. The descriptor writes the moment
                in UTC, and Python would read such a moment as the time of the computer that
                runs the export.
        """
        if self.created.utcoffset() is None:
            message = "the creation moment of a package must carry its time zone"
            raise ValueError(message)
