"""Publication and analysis in a folder of its own, over an organisation founded for the test.

The world founds an invented organisation through the real service of Synchronisation and
membership, so its file holds the organisation and a founder who holds the coordinator role.
Publication's service appends to that computer's outbox and hands its records to the same bus, so
Synchronisation's real subscriber sets the rows that Publication reads back through the real,
read-only views (D-1056, D-1057). A test makes the waiting records arrive with ``arrive``, as the
exchange does once the cloud store accepts them (D-370); an accepting world lands each act at
once. The contract bindings and the tests of the module arrange their states here.
"""

import contextlib
import dataclasses
import datetime as dt
import hashlib
import uuid
from collections.abc import Iterator
from pathlib import Path

from pacha.publication.levels import NO_AUTOMATION
from pacha.publication.ports import PublicationPorts
from pacha.publication.rows import PackageSources
from pacha.publication.service import Publication
from pacha.publication.sources import read_packages
from pacha.shared_kernel.dtos import DefaultLicences, ExportScope
from pacha.shared_kernel.enumerations import EvidenceLevel, Role
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module, database_digest
from pacha.shared_kernel.identifiers import PersonId, SurveyId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import PersonReading
from pacha.shared_kernel.views import (
    AnalysisFiles,
    DeploymentView,
    OrganisationView,
    OwnerFile,
    PeopleView,
)
from pacha.synchronisation import records
from tests.support.bus import arrival
from tests.support.founding import SHARED, FoundingWorld, waiting_records
from tests.support.module_files import ModuleFiles
from tests.support.people import founded_world
from tests.support.publication_season import SEASON, Season, arrange_season


@dataclasses.dataclass
class LandingOutbox:
    """Keeps each act's records in the founder's outbox, hands them on, and lands them if asked.

    Attributes:
        founding: The founder's computer, whose outbox, bus and arrived records the act joins.
        accepting: Whether the cloud store accepts each act at once, so its records arrive and
            count before the command returns.
        made: Every record that Publication made, in order.
    """

    founding: FoundingWorld
    accepting: bool = False
    made: list[Record] = dataclasses.field(default_factory=list)

    def append(self, *records: Record) -> None:
        """Keep and hand on the records of one act, land them when accepting, move the clock.

        Args:
            *records: The records of one act.
        """
        self.founding.outbox.append(*records)
        self.founding.bus.hand_on_waiting(records)
        self.made.extend(records)
        if self.accepting:
            self.land(records)
        # Two acts of a test never share a millisecond, so their records keep their order (D-371).
        self.founding.clock.advance(dt.timedelta(seconds=1))

    def land(
        self, landed: tuple[Record, ...] | list[Record], verdict: Verdict = Verdict.COUNTS
    ) -> None:
        """Make records arrive after every earlier arrival, with one verdict, and catch up.

        Args:
            landed: The records, in the order of their arrival.
            verdict: The verdict of the arrival check for each of them.
        """
        arrivals = self.founding.arrivals
        start = len(arrivals.arrivals)
        arrivals.land(*(arrival(r, start + n, verdict) for n, r in enumerate(landed)))
        self.founding.bus.catch_up()


@dataclasses.dataclass
class PublicationWorld:
    """Publication and analysis in one test: the founder's computer, the service and the views.

    Attributes:
        founding: The founder's computer, with Synchronisation's file, outbox and bus.
        coordinator: The founder, who holds the coordinator role.
        service: The service under test.
        outbox: The outbox that the service appends to.
        organisations: Synchronisation's view of the organisation, which Publication reads.
        people: Synchronisation's view of each person's status and roles.
        files: The helper that writes rows into the files of the other modules, in the same
            folder as Synchronisation's file.
    """

    founding: FoundingWorld
    coordinator: PersonId
    service: Publication
    outbox: LandingOutbox
    organisations: OrganisationView
    people: PeopleView
    files: ModuleFiles

    @classmethod
    @contextlib.contextmanager
    def open(cls, folder: Path, *, accepting: bool = False) -> Iterator["PublicationWorld"]:
        """Open a fresh world in a folder, found the organisation, and close the files at the end.

        The founding's records arrive and count before the world opens, so the organisation and
        the founder's grant are part of the arrival order that later records follow.

        Args:
            folder: A folder of the test's own.
            accepting: Whether the cloud store accepts each act at once.

        Yields:
            The world.
        """
        folder.mkdir(parents=True, exist_ok=True)
        with founded_world(folder) as (founding, founder):
            outbox = LandingOutbox(founding, accepting=accepting)
            outbox.land(founding.outbox.records_for(SHARED))
            synchronisation = OwnerFile.of(folder, Module.SYNCHRONISATION)
            organisations = OrganisationView(synchronisation)
            founding_body = records.read_body(
                records.FoundingBody, waiting_records(founding)[records.FOUNDING_RECORD]
            )
            ports = PublicationPorts(
                outbox=outbox,
                clock=founding.clock,
                key=founding_body.computer_key,
                organisations=organisations,
            )
            yield cls(
                founding,
                founder,
                Publication(ports),
                outbox,
                organisations,
                PeopleView(synchronisation, founding.clock),
                ModuleFiles(folder),
            )

    def arrive(self, verdict: Verdict = Verdict.COUNTS) -> None:
        """Make every record of Publication that has not arrived yet arrive, with one verdict.

        Args:
            verdict: The verdict of the arrival check.
        """
        arrived = {item.record.identifier for item in self.founding.arrivals.arrivals.values()}
        self.outbox.land([r for r in self.outbox.made if r.identifier not in arrived], verdict)

    def season(self) -> Season:
        """Arrange an invented season in the files of the Field register, Media and Annotation.

        The season holds one survey, two stations and four sequences (publication_season.py).

        Returns:
            The identifiers of the season.
        """
        return arrange_season(self.files)

    def analysis_files(self, extensions: Path) -> AnalysisFiles:
        """Name the files that an export reads, which DuckDB opens read-only (D-1050).

        Args:
            extensions: The folder that holds DuckDB's sqlite extension.

        Returns:
            The files of the Field register, Media and Annotation.
        """
        modules = [Module.FIELD_REGISTER, Module.MEDIA, Module.ANNOTATION]
        return AnalysisFiles(self.files.folder, modules, extensions)

    def season_package(self, extensions: Path) -> PackageSources:
        """Read the one package that the season's survey reaches, as an export reads it.

        Args:
            extensions: The folder that holds DuckDB's sqlite extension.

        Returns:
            The rows of the package, which the season's survey gives under one sampling design.
        """
        scope = ExportScope(
            surveys=frozenset({SurveyId(SEASON.survey)}), deployments=frozenset(), period=None
        )
        designs = self.deployments().sampling_designs_of(scope)
        ((_, package),) = read_packages(
            self.analysis_files(extensions),
            scope,
            designs,
            level=EvidenceLevel.FINAL_FIELDS,
            automated=NO_AUTOMATION,
        ).items()
        return package

    def deployments(self) -> DeploymentView:
        """Give the Field register's view of deployments, which an export reads."""
        return DeploymentView(self.files.owner_file(Module.FIELD_REGISTER))

    def licences(self) -> DefaultLicences:
        """Read the organisation's default licences through Synchronisation's view.

        Returns:
            Both licences, each an empty text while none is set.
        """
        return self.organisations.default_licences()

    def exists(self, person: object) -> bool:
        """Tell whether Synchronisation's file holds a person.

        Args:
            person: The person, as a call's argument gives it.

        Returns:
            Whether the person exists in the organisation.
        """
        return self._reading(person) is not None

    def holds_role(self, person: object, role: Role) -> bool:
        """Tell whether a person exists and holds a role in force at the trusted time.

        Args:
            person: The person, as a call's argument gives it.
            role: The role.

        Returns:
            Whether Synchronisation's file holds the person with the role in force.
        """
        reading = self._reading(person)
        return reading is not None and role in reading.roles_in_force

    def _reading(self, person: object) -> PersonReading | None:
        assert isinstance(person, uuid.UUID)  # A PersonId is a UUID at run time.
        try:
            return self.people.get_person(PersonId(person))
        except UnknownIdentifierError:
            return None

    def snapshot(self) -> bytes:
        """Digest Synchronisation's file and the records that Publication made.

        Returns:
            A digest that changes when either changes.
        """
        digest = hashlib.sha256()
        digest.update(str(database_digest(self.founding.own.connection)).encode())
        for record in self.outbox.made:
            digest.update(record.model_dump_json().encode())
        return digest.digest()
