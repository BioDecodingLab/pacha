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
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

from pacha.desktop_shell.tables import open_own_file as open_shell_file
from pacha.desktop_shell.work import ShellWork
from pacha.local_api.publication_parts import STAGING_FOLDER
from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.publication.destination import FolderDestination
from pacha.publication.facts import DataFolderFacts
from pacha.publication.levels import NO_AUTOMATION
from pacha.publication.ports import ExportDestinationPort, PublicationPorts
from pacha.publication.rows import PackageSources
from pacha.publication.service import Publication
from pacha.publication.sources import read_packages
from pacha.publication.staging import Staging
from pacha.publication.subscriber import PublicationSubscriber
from pacha.publication.tables import open_own_file as open_publication_file
from pacha.shared_kernel.dtos import DefaultLicences, ExportRequest, ExportScope
from pacha.shared_kernel.enumerations import (
    EvidenceLevel,
    Role,
    SamplingDesign,
    SynchronisationScope,
    SynchronisationTrigger,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module, OwnFile, database_digest, to_column
from pacha.shared_kernel.identifiers import PersonId, SurveyId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import Interval, PersonReading
from pacha.shared_kernel.views import (
    AnalysisFiles,
    DeploymentView,
    OrganisationView,
    OwnerFile,
    PeopleView,
)
from pacha.shared_kernel.work import BackgroundWork, WorkApart
from pacha.synchronisation import records
from pacha.synchronisation.exchange_store import ExchangeOutcome
from tests.support.bus import arrival
from tests.support.clock import START
from tests.support.export_fakes import FakeCloud, export_ports, plain_request
from tests.support.founding import SHARED, FoundingWorld, waiting_records
from tests.support.module_files import ModuleFiles
from tests.support.people import founded_world
from tests.support.publication_season import ORGANISATION, SEASON, Season, arrange_season

RULE_VERSION = 7
"""The version of the consensus rule that the world's Annotation file holds in force."""
SEASON_COORDINATOR = PersonId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071b1"))
"""The coordinator of the data folder that ``arrange_season_folder`` fills."""
TITLE = "Highland survey 2025"
"""The title that a request of the world gives."""


@dataclasses.dataclass(frozen=True)
class PackageKept:
    """One published package as Publication's file keeps it.

    Attributes:
        id: The package's identifier.
        version: The version number.
        design: The sampling design's name.
        title: The title.
        surveys: The identifiers of the surveys of the design.
        tags: The identifiers of the observation fields that the package carries as tags.
        earlier: The identifier of the package it is a new version of, or None.
    """

    id: str
    version: str
    design: str
    title: str
    surveys: frozenset[str]
    tags: frozenset[str]
    earlier: str | None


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


def arrange_earlier_package(files: ModuleFiles, identifier: uuid.UUID) -> None:
    """Keep version 1.0 of the season's survey, as an earlier export left it in Publication's file.

    Args:
        files: The test's files.
        identifier: The package's identifier, which a new version names as its earlier package.
    """
    files.arrange(
        Module.PUBLICATION,
        "published_package",
        {
            "id": identifier,
            "version_number": "1.0",
            "title": TITLE,
            "sampling_design": SamplingDesign.SIMPLE_RANDOM,
            "surveys": [SEASON.survey],
            "observation_tags": [],
        },
    )


def arrange_season_folder(folder: Path) -> ModuleFiles:
    """Make a data folder that holds all that a core reads to export a season.

    Args:
        folder: The data folder, which the call creates when it is missing.

    Returns:
        The folder's module files: an organisation, its coordinator, the season of
        publication_season.py, a consensus rule in force and some accepted record files.
    """
    folder.mkdir(parents=True, exist_ok=True)
    files = ModuleFiles(folder)
    files.arrange_coordinator(str(ORGANISATION), SEASON_COORDINATOR, START)
    arrange_season(files)
    arrange_export_reads(files)
    return files


def arrange_export_reads(files: ModuleFiles, *, record_files: int = 3) -> None:
    """Give Annotation a consensus rule in force and Synchronisation an exchange that completed.

    Args:
        files: The test's files.
        record_files: How many record files this computer has read and accepted.
    """
    # A package for publication needs the last exchange to have completed (UC-11 E7).
    exchanged = dt.datetime(2025, 4, 1, tzinfo=dt.UTC)
    files.arrange(
        Module.SYNCHRONISATION,
        "exchange_log",
        {
            "id": uuid.UUID(int=900),
            "computer_key": "an invented key",
            "started_at": exchanged,
            "finished_at": exchanged,
            "trigger": SynchronisationTrigger.REQUEST,
            "scope": SynchronisationScope.RECORDS_AND_MEDIA,
            "sent_files": 0,
            "sent_records": 0,
            "received_files": record_files,
            "received_records": 0,
            "outcome": ExchangeOutcome.COMPLETED,
        },
    )
    files.arrange(
        Module.ANNOTATION,
        "consensus_rule",
        {
            "number": RULE_VERSION,
            "organisation": ORGANISATION,
            "organisation_ruled": ORGANISATION,
            "in_force": Interval(dt.datetime(2025, 1, 1, tzinfo=dt.UTC), None),
        },
    )
    for number in range(record_files):
        files.arrange(
            Module.SYNCHRONISATION,
            "received_file",
            {
                "path": f"records/{number}.jsonl",
                "fingerprint": f"{number:064x}",
                "state": "accepted",
                "seen_at": dt.datetime(2025, 4, 1, tzinfo=dt.UTC),
            },
        )


@dataclasses.dataclass
class PublicationWorld:  # pylint: disable=too-many-instance-attributes  # One per part that a test reads or arranges.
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
        own: Publication's own file, which its subscriber writes.
        staging: The staging folder of the export.
        destination: The destination that the export writes to.
        shell: The Desktop shell's own file, which lists the background work.
        out: The folder that a request of the world names as its destination.
        cloud: How the computer stands with the cloud store; synchronised until a test says
            otherwise.
    """

    founding: FoundingWorld
    coordinator: PersonId
    service: Publication
    outbox: LandingOutbox
    organisations: OrganisationView
    people: PeopleView
    files: ModuleFiles
    own: OwnFile
    staging: Staging
    destination: ExportDestinationPort
    shell: OwnFile
    out: Path
    cloud: FakeCloud

    @classmethod
    @contextlib.contextmanager
    # pylint: disable-next=too-many-locals  # One local per part that the world wires and keeps.
    def open(
        cls,
        folder: Path,
        *,
        accepting: bool = False,
        destination: Callable[[Staging], ExportDestinationPort] = FolderDestination,
        work: Callable[[ShellWork], BackgroundWork] | None = None,
        apart: WorkApart | None = None,
    ) -> Iterator["PublicationWorld"]:
        """Open a fresh world in a folder, found the organisation, and close the files at the end.

        The founding's records arrive and count before the world opens, so the organisation and
        the founder's grant are part of the arrival order that later records follow. Publication's
        own file and the Desktop shell's own file open beside it, and Publication's real
        subscriber takes its records from the same bus.

        Args:
            folder: A folder of the test's own.
            accepting: Whether the cloud store accepts each act at once.
            destination: Makes the destination from the staging folder; the real adapter by default.
            work: Makes the list of background work from the shell's real list; the real list by
                default.
            apart: The runner of the export's long work; one that runs it at once, on the calling
                thread, by default.

        Yields:
            The world.
        """
        folder.mkdir(parents=True, exist_ok=True)
        with contextlib.ExitStack() as stack:
            founding, founder = stack.enter_context(founded_world(folder))
            own = stack.enter_context(open_publication_file(folder))
            shell = stack.enter_context(open_shell_file(folder))
            founding.bus.subscribe(PublicationSubscriber(own).subscriber)
            outbox = LandingOutbox(founding, accepting=accepting)
            outbox.land(founding.outbox.records_for(SHARED))
            synchronisation = OwnerFile.of(folder, Module.SYNCHRONISATION)
            organisations = OrganisationView(synchronisation)
            founding_body = records.read_body(
                records.FoundingBody, waiting_records(founding)[records.FOUNDING_RECORD]
            )
            staging = Staging(folder / STAGING_FOLDER)
            written = destination(staging)
            shell_work = ShellWork(shell, founding.clock)
            out = folder / "destination"
            cloud = FakeCloud()
            people = PeopleView(synchronisation, founding.clock)
            ports = PublicationPorts(
                outbox=outbox,
                clock=founding.clock,
                key=founding_body.computer_key,
                organisations=organisations,
                export=export_ports(
                    folder,
                    files=AnalysisFiles(
                        folder,
                        [Module.FIELD_REGISTER, Module.MEDIA, Module.ANNOTATION],
                    ),
                    staging=staging,
                    destination=written,
                    work=shell_work if work is None else work(shell_work),
                    apart=apart,
                    media_store=folder / MEDIA_STORE_FOLDER,
                    cloud=cloud,
                    facts=DataFolderFacts(folder, people, organisations),
                    roles=people,
                ),
            )
            yield cls(
                founding,
                founder,
                Publication(ports),
                outbox,
                organisations,
                people,
                ModuleFiles(folder),
                own,
                staging,
                written,
                shell,
                out,
                cloud,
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

    def arrange_export(self, *, record_files: int = 3) -> None:
        """Give Annotation a consensus rule in force and Synchronisation some accepted files.

        An export names the version of the rule and the files it read in its release record, so
        a state that exports needs both (D-587).

        Args:
            record_files: How many record files this computer has read and accepted.
        """
        arrange_export_reads(self.files, record_files=record_files)

    def request(self, **changes: object) -> ExportRequest:
        """Make the request of an internal package of the season, with references only.

        Args:
            **changes: The fields to change, such as ``purpose`` or ``earlier_package``.

        Returns:
            The request, which names the world's destination folder.
        """
        request = plain_request(self.out)
        return request.model_copy(update=changes)

    def packages(self) -> list[PackageKept]:
        """Read the package records that Publication's file keeps.

        Returns:
            One entry for each published package, in the order of its version and title.
        """
        rows = self.own.connection.execute(
            "SELECT id, version_number, sampling_design, title, surveys, observation_tags,"
            " new_version_of FROM published_package ORDER BY version_number, title"
        ).fetchall()
        return [
            PackageKept(
                id=str(identifier),
                version=str(version),
                design=str(design),
                title=str(title),
                surveys=frozenset(json.loads(surveys)),
                tags=frozenset(json.loads(tags)),
                earlier=None if earlier is None else str(earlier),
            )
            for identifier, version, design, title, surveys, tags, earlier in rows
        ]

    def change(self, module: Module, table: str, identifier: object, **columns: object) -> None:
        """Change columns of one row that a module's file holds, as a later act would.

        Args:
            module: The module that owns the file.
            table: The table, such as ``deployment``.
            identifier: The row's ``id``.
            **columns: Each column to change with its new value.
        """
        sets = ", ".join(f'"{name}" = ?' for name in columns)
        values = [to_column(value) for value in columns.values()]
        with closing(open_file(self.files.path(module))) as connection:
            # The table and the column names are the test's own literals; the values bind below.
            sql = f'UPDATE "{table}" SET {sets} WHERE "id" = ?'  # noqa: S608  # nosec B608  # Fixed names only.
            connection.execute(sql, (*values, str(identifier)))
            connection.commit()

    def releases(self) -> list[tuple[int, list[str]]]:
        """Read the rule version and the record files of each release record kept.

        Returns:
            One pair for each record, in the order of the files' texts.
        """
        rows = self.own.connection.execute(
            "SELECT consensus_rule_version, record_files_read FROM release_record"
        ).fetchall()
        return [(int(version), list(json.loads(files))) for version, files in rows]

    def survey_exists(self, survey: object) -> bool:
        """Tell whether the Field register's file holds a survey.

        Args:
            survey: The survey, as a call's argument gives it.

        Returns:
            Whether the file holds it.
        """
        found = self.files.owner_file(Module.FIELD_REGISTER).rows(
            'SELECT 1 FROM "survey" WHERE "id" = ?', (str(survey),)
        )
        return bool(found)

    def analysis_files(self) -> AnalysisFiles:
        """Name the files that an export reads, which it copies into DuckDB's memory (D-1050).

        Returns:
            The files of the Field register, Media and Annotation.
        """
        modules = [Module.FIELD_REGISTER, Module.MEDIA, Module.ANNOTATION]
        return AnalysisFiles(self.files.folder, modules)

    def season_package(self) -> PackageSources:
        """Read the one package that the season's survey reaches, as an export reads it.

        Returns:
            The rows of the package, which the season's survey gives under one sampling design.
        """
        scope = ExportScope(
            surveys=frozenset({SurveyId(SEASON.survey)}), deployments=frozenset(), period=None
        )
        ((_, package),) = self.packages_of(scope).items()
        return package

    def packages_of(self, scope: ExportScope) -> dict[SamplingDesign, PackageSources]:
        """Read the package of each design that a scope reaches, at the level of Final fields.

        Args:
            scope: The surveys, deployments and period to read.

        Returns:
            The rows of each design's package, as an export that starts now reads them.
        """
        designs = self.deployments().sampling_designs_of(scope)
        with self.analysis_files().reading() as session:
            return read_packages(
                session,
                scope,
                designs,
                level=EvidenceLevel.FINAL_FIELDS,
                automated=NO_AUTOMATION,
            )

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
