"""What one export reads before it builds, and what it decided for each package.

The core's thread reads the job, and the thread apart builds from it, so neither changes what the
other reads (C8 of D-1066). A stopped export keeps both with its finished files, so its retry
builds from what the export read when it started (UC-11 E6.2).
"""

import datetime as dt
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from typing import NewType

from pacha.publication.destination import PackageLock
from pacha.publication.domain import PublishedPackage
from pacha.publication.facts import RestartFacts
from pacha.publication.metadata import Contributor
from pacha.publication.package import FilePlan, OrganisationChoices
from pacha.publication.rows import PackageSources
from pacha.shared_kernel.copied_tables import CopiedTables
from pacha.shared_kernel.dtos import ExportRequest, Position
from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    ObservationFieldId,
    PersonId,
    RuleVersionNumber,
    SurveyId,
)

ExportAttemptId = NewType("ExportAttemptId", uuid.UUID)
"""The identifier of one start of an export, which names the folder of its kept files."""


@dataclass(frozen=True, slots=True)
class PackagePlan:
    """What the export decided for one package before it moves a file.

    Attributes:
        exact: The exact place of each station, which the scan for exact coordinates looks for.
        sources: The rows of the package after the stations were protected.
        contributors: The people and institutions that the package's surveys credit.
        files: The files that leave and the reason for each that stays.
        published: The package that PACHA keeps for it when it is for publication, else None.
        boxed: The deployments whose box rows PACHA keeps for the package, in the order that it
            writes them.
    """

    exact: tuple[Position, ...]
    sources: PackageSources
    contributors: tuple[Contributor, ...]
    files: FilePlan
    published: PublishedPackage | None
    boxed: tuple[DeploymentId, ...]


type PlanSource = CopiedTables | tuple[PackagePlan, ...]
"""What the export's thread takes its plans from.

An export that starts, or starts again, plans from the rows of the session that its call opened. A
retry that goes on has the plans that the stopped export kept, reads no row and opens no session
(UC-11 E6.2)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ExportJob:  # pylint: disable=too-many-instance-attributes  # One per fact that the thread apart needs from the core's thread.
    """What the export reads on the core's thread before its work goes apart.

    The thread apart reads no view of another module and no clock: every answer that it needs
    from them is here, so the work that runs apart only copies the rows that DuckDB
    reads, builds the packages in the staging folder and writes the destination. The session that
    shows it those rows is no part of the job, because PACHA keeps the job on disk for a retry.

    Attributes:
        coordinator: The person who exports, who signs the records.
        request: The export's request.
        designs: The surveys of each sampling design that the scope reaches (D-766).
        rule: The version of the consensus rule in force, which «classifiedBy» names (Q8).
        files_used: The record files that count, which the release record names (Q8).
        created: The moment of the export, which ends the deployments that still run.
        choices: The organisation's two choices about the files that may leave.
        tags: The observation fields that Annotation offers as tags (Q7).
        versions: The version number of each design's package; empty for an internal package.
        facts: What a retry compares (UC-11 E6.2), read before any row.
        attempt: An identifier that each start draws anew. A stopped export keeps its finished
            files under it, so no retry takes back a file that an earlier start left behind,
            such as one that another program held open while PACHA deleted it.
        locks: What locks each package that carries exact places or people's files, in the order
            of the designs; empty for a package without a lock. A retry holds no password, so it
            locks with these (QA-0, D-951).
    """

    coordinator: PersonId
    request: ExportRequest
    designs: Mapping[SamplingDesign, frozenset[SurveyId]]
    rule: RuleVersionNumber
    files_used: tuple[str, ...]
    created: dt.datetime
    choices: OrganisationChoices
    tags: frozenset[ObservationFieldId]
    versions: Mapping[SamplingDesign, str]
    facts: RestartFacts
    attempt: ExportAttemptId
    locks: tuple[PackageLock, ...] = ()
