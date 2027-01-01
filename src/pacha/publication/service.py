"""The operations of Publication and analysis, one method of Publication each.

Each operation keeps the catalog's name and signature, and its docstring states its design contract:
the preconditions, the postconditions and the exceptions, each with the use-case steps and decisions
behind it. A body raises NotImplementedError until the task that builds the operation fills it
(D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import contextlib
import datetime as dt
import uuid
from collections.abc import Iterator
from functools import partial
from types import MappingProxyType
from typing import Final

from pydantic import JsonValue

from pacha.publication import domain
from pacha.publication.analysis_files import files_for, species_name
from pacha.publication.box_rows import read_box_rows
from pacha.publication.checks import Problem, scan_for_exact_coordinates
from pacha.publication.destination import PackageLock
from pacha.publication.domain import (
    Detection,
    ExportDestination,
    Grouping,
    LicenceRecord,
    Metric,
    PublishedPackage,
    ReleaseRecord,
    checked_version,
)
from pacha.publication.errors import (
    CloudStoreNotSynchronised,
    ExactCoordinateFound,
    PackageFailsValidation,
)
from pacha.publication.export_run import EXPORT_WORK, ExportRun, closing_session
from pacha.publication.exporting import (
    ExportStopped,
    contributors_of,
    ended_at,
    is_publication,
    metadata_of,
    published_version,
    refusal_text,
    showing_failure,
)
from pacha.publication.jobs import ExportAttemptId, ExportJob, PackagePlan, PlanSource
from pacha.publication.kept import KeptExport, KeptExports
from pacha.publication.levels import NO_AUTOMATION
from pacha.publication.package import OrganisationChoices, marks_of, plan_files
from pacha.publication.places import (
    ProtectedStationWithoutCodeError,
    carries_exact_places,
    exact_places,
    protect,
)
from pacha.publication.ports import PublicationPorts
from pacha.publication.preview import preview_of
from pacha.publication.problems import (
    LastRuns,
    coordinate_problems,
    metadata_problems,
    stopped_problem,
    unsynchronised_problem,
    validation_problems,
)
from pacha.publication.records import (
    RECORD_VERSION,
    RecordType,
    licence_body,
    package_body,
    release_body,
)
from pacha.publication.resume import ExportSteps, StoppedExports
from pacha.publication.sources import read_packages
from pacha.publication.staging import FileCopy, StagedExport
from pacha.publication.survey_reads import read_surveys
from pacha.shared_kernel import dtos
from pacha.shared_kernel.copied_tables import CopiedTables
from pacha.shared_kernel.dtos import (
    ActivityPattern,
    AnalysisFiles,
    AnalysisFilters,
    AnalysisInputFile,
    AnalysisInputs,
    AnalysisInputsRequest,
    AnalysisResults,
    BehaviourAndStructure,
    DefaultLicences,
    DeploymentMap,
    DetectionRateReport,
    DetectionsOverTime,
    ExportedPackage,
    ExportPreview,
    ExportProblem,
    ExportRequest,
    ExportScope,
    FileStateWarning,
    HeightBandMetrics,
    HumanDisturbance,
    IndividualHistory,
    LevelDetectionCount,
    MediaSelection,
    MetricMap,
    ModelOnlyAnalysis,
    OpenedView,
    OverlapCoefficient,
    RateRequest,
    RInputs,
    RInputsRequest,
    ScopeComparison,
    SpeciesBins,
    SpeciesDetections,
    SpeciesInventory,
    SpeciesRate,
)
from pacha.shared_kernel.enumerations import (
    EvidenceLevel,
    FileState,
    MapMetric,
    SamplingDesign,
    TaskKind,
    TimeGrouping,
)
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    PersonId,
    PublishedPackageId,
    RuleVersionNumber,
    SpeciesId,
    SurveyId,
    TaskId,
)
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.views import Deployment, Sequence
from pacha.shared_kernel.work import TaskProgress, ThreadApart

_SCOPE_INPUT: Final = "request"
"""The input of ``export_package`` that a refused scope names."""
_DESTINATION_INPUT: Final = "destination"
"""The input of ``get_analysis_inputs`` that a folder without analysis files names."""


def _names_any(scope: ExportScope) -> bool:
    """Tell whether a scope names a survey or a deployment."""
    return bool(scope.surveys or scope.deployments)


# pylint: disable-next=too-many-public-methods  # The design gives each method.
class Publication:
    """Runs the 29 operations of the catalog that Publication and analysis owns.

    Each public method is one operation of the operations catalog, with the catalog's signature and
    the design contract in its docstring; the local API gives each operation an address of its own
    (S1 of D-1061). The private methods are the internal steps that the class diagram gives this
    class, and only this class calls them.
    """

    def __init__(self, ports: PublicationPorts) -> None:
        """Keep the ports through which the operations reach outside the module.

        Args:
            ports: The outbox, the clock, this computer's key and the views of other modules.
        """
        self._ports = ports
        # The last run of each request, which the list of problems reads (UC-11 E3.1, E6.1, E8.1).
        self._last_runs = LastRuns()
        self._kept = KeptExports(ports.export.staging.folder)
        # The retry of a stopped export is no operation of the catalog, so it hangs beside them
        # and the core calls it (UC-11 E6.2).
        self.stopped = StoppedExports(
            ports,
            self._kept,
            ExportSteps(self._prepared, self._export_apart, self._require_the_cloud_store),
        )

    def export_analysis_inputs(self, coordinator: PersonId, request: AnalysisInputsRequest) -> None:
        """Writes the files for R of the request to the destination, all together.

        PACHA keeps one signed release record of the export. Use-case steps: UC-11 V3.2.

        Preconditions:
            P3: A password is given when the files carry the exact places (UC-11 V3.1, D-951,
                D-1002).

        Postconditions:
            Q1: The files stand at the destination together, or none of them does.
            Q2: The export carries one signed record of the rule version and the record files it
                used (D-587, TC-12).

        Effects outside PACHA's files:
            Writes the files with their short R scripts to the destination, all together, with every
            place moved unless she asked for the exact ones (UC-11 V3.2, UC-11 E6, D-765, D-982).
            Locks every file with the password she gave when they carry the exact places, and marks
            each one «interno: coordenadas exactas» (D-951, D-1002).

        Records:
            ReleaseRecord (D-587, D-580).

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role in
                force (UC-11 pre, UC-11 V3.2, D-190).
            request: The request names at least one kind of file, and its occasion length is above
                zero days (UC-11 V3.1, D-1114).
        """
        raise NotImplementedError

    def export_package(self, coordinator: PersonId, request: ExportRequest) -> None:
        """Writes the Camtrap DP package of the request to the destination.

        The operation writes one package for each sampling design, and creates a published package
        with its version number only when the request is for publication.

        The call lists the export as background work and returns once the export's thread starts,
        since a long export must not hold the core's thread (UC-11 E6, UC-50 E2; D-1055, D-1059).
        A refusal that the work finds, such as X1, X2 and a protected station without its random
        code, shows in the list as the task's failure, and the work raises it from the call only
        when it runs on the calling thread, as the tests run it.

        A package for publication is refused before the list shows a task while the last exchange
        did not complete or a record still waits to be sent, and then the last run holds
        CloudStoreUnreachable (UC-11 E7, B2 of the contract). The window synchronises first. An
        export that stops keeps its finished files, locked, for a retry (UC-11 E6, D-880).

        Use-case steps: UC-11 main.3.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-11 main.3).
            P4: The scope reaches the evidence level, the metadata are complete, and the data
                licence of a package for publication is CC0, CC BY 4.0 or CC BY-NC 4.0 (UC-11 E1,
                UC-11 E4, D-385).
            P5: A password is given when the package carries exact places or the files of media
                showing people, and the people files are chosen only for a package not for
                publication and only when the organisation allows them (UC-11 main.1, UC-11 E2,
                D-951, D-961, D-1005).

        Postconditions:
            Q1: If request.purpose = #Publication: one published package exists for each sampling
                design of the request.
            Q2: If request.purpose = #Publication: the package takes the version number she typed,
                or the next in order for the package she names: 1.0, then 1.1, 1.2 (UC-11 V2.2).
            Q3: If request.purpose = #Publication: the package holds the title she gave.
            Q4: If request.purpose = #Publication: the package holds its design, one for each
                package.
            Q5: If request.purpose = #Publication: the package names the surveys of its design.
            Q6: If request.purpose = #Publication and request.earlier_package->notEmpty(): the
                package names the earlier package it is a new version of.
            Q7: If request.purpose = #Publication: the package names the observation fields it
                carries as observation tags.
            Q8: Every export carries a signed record of the rule version and the record files it
                used (D-587, TC-12).

        Effects outside PACHA's files:
            Scans every file for exact coordinates, strips the GPS metadata of the media, and writes
            the package whole to the destination, validated against Camtrap DP (UC-11 main.4, QA-0,
            QA-7).
            Locks a package that carries exact places or the files of media showing people with the
            password she gave, and marks it «interno» (UC-11 E2.2, D-951, D-1005).

        Records:
            PublishedPackage (D-265, D-580).
            ReleaseRecord (D-587, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 pre).
            request: Every survey, deployment and earlier package that the request names exists
                (UC-11 main.1, UC-11 main.3, UC-11 V2.1).

        Raises:
            PackageFailsValidation: The package fails Camtrap DP validation (UC-11 E3, QA-7).
            ExactCoordinateFound: The scan finds an exact coordinate in a package that does not
                carry the exact places by her choice (UC-11 E8, QA-0).
            ValueError: Another export still runs, the scope reaches no sampling design, or a
                typed version is no number (UC-11 V2.2, D-766).
            ConnectionError: The package is for publication and this computer is not
                synchronised with the cloud store, as ``CloudStoreNotSynchronised`` (UC-11 E7).
        """
        ports = self._ports.export
        designs = ports.deployments.sampling_designs_of(request.scope)
        # Two exports at once would number one line from the same rows and write one hidden folder
        # of the destination, so the second waits. The refusal comes before the list shows a task
        # (UC-11 V2.2, E6; D-766).
        if ports.apart.runs(EXPORT_WORK):
            problem = "another export is still running; export again when it ends"
            raise InvalidInputError(_SCOPE_INPUT, problem)
        if is_publication(request):
            self._require_the_cloud_store(request)
        progress = ports.work.start(TaskKind.EXPORT, coordinator, None)
        with showing_failure(progress):
            job, session = self._prepared(coordinator, request, designs)
            with closing_session(session) as closings:
                # Kept before the work goes apart, so that a stop at any later moment leaves a
                # request that a retry starts from (UC-11 E6.2, UC-50 V2.2).
                self._kept.save(progress.task, KeptExport(job, None))
                # The long part, which builds, copies, validates, scans and writes, runs on a
                # thread of its own and hands its reports and its records back to this thread
                # (D-1055, D-1059).
                build = partial(self._export_apart, job, progress, session)
                if ports.apart.run_apart(EXPORT_WORK, build):
                    closings.pop_all()
                else:
                    # Only a core that closes refuses, and nothing was built yet. The task ends
                    # cancelled, which nobody can retry, so the kept request goes too (D-1059).
                    self._kept.discard(progress.task)
                    progress.stopped()

    def get_activity_pattern(
        self, expert: PersonId, filters: AnalysisFilters, species: str, other_species: str | None
    ) -> ActivityPattern:
        """Returns the daily activity of a species.

        The result adds its overlap with a second species when one is named.

        Use-case steps: UC-21 V4.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V4.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V4.1, UC-21 E3,
                UC-21 E5).
            species: The contract states no precondition on this argument.
            other_species: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            species: the species of the call.
            clock_time_curve: the diel activity curve in clock time, one count for each bin of the
                day.
            sun_time_curve: the same curve in sun time, from the deployments' positions and dates.
            overlap: the overlap coefficient with its bootstrap interval, when a second species is
                named (UC-21 V4.2).
        """
        raise NotImplementedError

    def get_analysis(
        self, expert: PersonId, filters: AnalysisFilters, *, public_mode: bool
    ) -> AnalysisResults:
        """Returns the map, species list and detection figures for the filters.

        The result is in public mode when asked.

        Use-case steps: UC-21 main.1, UC-21 V10.1, UC-21 E2.2.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 main.1).
            P4: Every deployment she includes is among the deployments of the scope (UC-21 E2, UC-21
                E2.2).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 main.1, UC-21
                E3, UC-21 E5, UC-21 E1).
            public_mode: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            map: the deployments of the scope with their station, position and mark; positions
                generalised to about 11 km unless the expert is also a coordinator, and in public
                mode for everyone (QA-0, D-354, D-952).
            detections: the independent detections of each species and its detection rate per 100
                trap-nights with a bootstrap interval, counted as in UC-23 (D-261, D-313); nothing
                in the scope meets the evidence level when no species has a detection (UC-21 E1.1).
            species_list: the species seen with their counts.
            detections_by_month: the independent detections for each month.
            detections_by_hour: the independent detections for each hour of the day.
            naive_occupancy: the share of stations where each species was detected.
            main_finding: the sentence PACHA writes about the main finding, empty when none stands
                out.
            warnings: too few stations with effort, too few independent detections, or naive
                occupancy that underestimates (WarningKind).
            methods: the methods the result names (D-757).
            evidence_level: filters.evidence_level.
            independence_interval: filters.independence_interval.
        """
        raise NotImplementedError

    def get_analysis_files(self, expert: PersonId, filters: AnalysisFilters) -> AnalysisFiles:
        """Returns the files that hold the analysis of the scope.

        Use-case steps: UC-21 V14.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V14.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V14.1, UC-21 E3,
                UC-21 E5).

        Returns:
            Each field of the result and the data it comes from:
            pdf: the PDF to read: the analyses shown, every station at about 11 km, no restricted
                field, no locality name, no habitat, no height finer than its band (UC-21 post).
            spreadsheet: the spreadsheet to reuse, with the same content.
            stamp: the date, the survey, the evidence level, the methods, the rule version, the
                calibration version and the Final fields read (UC-21 V14.2).
        """
        raise NotImplementedError

    def get_analysis_input_files(
        self, coordinator: PersonId, request: AnalysisInputsRequest
    ) -> list[AnalysisInputFile]:
        """Returns the analysis input files of the request.

        Use-case steps: UC-11 V3.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-11 V3.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 pre).
            request: Every survey and deployment that the request names exists, and a species is
                given for detection and capture histories (UC-11 V3.1).

        Returns:
            Each field of the result and the data it comes from:
            name: the file name, such as the detection history of a species or the camtrapR record
                table.
            kind: DetectionHistory, CaptureHistory, CameraFile, CamtrapRRecordTable, CameraTable or
                CameraOperationMatrix.
            evidence_level: request.evidence_level.
            script: the short R script that reads the file (UC-11 V3.2).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        self._refuse_unknown(request.scope, None)
        return self._build_input_files(request)

    def get_analysis_inputs(self, coordinator: PersonId, destination: str) -> AnalysisInputs:
        """Returns the analysis input files written to the destination.

        Use-case steps: UC-11 V3.2.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-11 V3.2).
            P3: The destination holds analysis input files written by this computer (UC-11 V3.2).

        Effects outside PACHA's files:
            Reads the analysis input files written at the destination and their release record
            (UC-11 V3.2).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 pre).
            destination: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            files: the analysis input files that export wrote at the destination, each with its R
                script (UC-11 V3.2).
            release_record: the signed release record: the rule version, the record files read, the
                last cloud connection and who signed (D-587).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        port = self._ports.export.destination
        place = ExportDestination(destination)
        files = port.analysis_files_at(place)
        record = port.release_record_at(place)
        # A folder without files, or without the record that signs them, holds no analysis input
        # that this computer wrote, which the precondition P3 assures (UC-11 V3.2, D-587).
        if not files or record is None:
            problem = "no analysis input file was written to this destination"
            raise InvalidInputError(_DESTINATION_INPUT, problem)
        return AnalysisInputs(files=tuple(files), release_record=record)

    def get_behaviour_and_structure(
        self, expert: PersonId, filters: AnalysisFilters, species: str
    ) -> BehaviourAndStructure:
        """Returns the behaviour spans and group structure of a species in the scope.

        Use-case steps: UC-21 V7.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V7.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V7.1, UC-21 E3,
                UC-21 E5).
            species: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            behaviour_shares: the share of time in each behaviour, from the behaviour spans of the
                species (C50).
            mean_group_size: the mean group size at the detections of the species.
            sex_ratio: the males per female with its interval.
            life_stages: the count of each life stage.
        """
        raise NotImplementedError

    def get_default_licences(self, coordinator: PersonId) -> DefaultLicences:
        """Returns the licences that every export starts with.

        Use-case steps: UC-11 V4.2.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-11 V4.2).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 pre).

        Returns:
            Each field of the result and the data it comes from:
            data_licence: Organisation.defaultDataLicence (C20.defaultDataLicence), as stored.
            media_licence: Organisation.defaultMediaLicence (C20.defaultMediaLicence), as stored.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return self._ports.organisations.default_licences()

    def get_detection_rate_report(
        self, expert: PersonId, rate_request: RateRequest, included_deployments: set[DeploymentId]
    ) -> DetectionRateReport:
        """Returns the detections per 100 trap nights of each species of a survey.

        Use-case steps: UC-23 main.1, UC-23 E3.2.

        Preconditions:
            P2: The actor holds the expert role in force (UC-23 main.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-23 pre).
            rate_request: The survey exists, the period lies inside its own dates, and the
                independence interval is more than 0 minutes (UC-23 main.1, UC-23 E4, UC-23 E7,
                UC-23 E2).
            included_deployments: Every deployment she includes belongs to the survey (UC-23 E3.2,
                UC-23 E3).

        Returns:
            Each field of the result and the data it comes from:
            survey: rate_request.survey (C4).
            period: rate_request.period, inside the survey's own dates.
            evidence_level: rate_request.evidence_level.
            independence_interval: rate_request.independence_interval, 30 minutes unless she changes
                it (D-261).
            rates: one SpeciesRate for each species: independent detections, trap-nights, the rate
                per 100 trap-nights with its bootstrap interval, a plain-words reading, the stations
                and deployments, and the warnings (D-313, IFR-9); nothing in the survey meets the
                evidence level when the list is empty (UC-23 E2.1).
            stations_with_effort: the stations of the survey that kept effort in the period, counted
                per station (UC-22).
            sequences_without_boxes: the sequences of the scope that hold no box.
            not_found_deployments: the deployments the report could not find in the survey.
            methods: the methods the result names (D-757).
            model_only: the models used and the sequences listed apart, at the model-only level
                (D-316, D-835).

        Raises:
            FewerThanTwoStationsWithEffort: The survey has fewer than two stations with effort
                (UC-23 E1).
        """
        raise NotImplementedError

    def get_detection_rate_report_files(
        self, expert: PersonId, rate_request: RateRequest, included_deployments: set[DeploymentId]
    ) -> AnalysisFiles:
        """Returns the files that hold the detection rates of the request.

        Use-case steps: UC-23 V2.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-23 V2.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-23 pre).
            rate_request: The survey exists, the period lies inside its own dates, and the
                independence interval is more than 0 minutes (UC-23 V2.1, UC-23 E4, UC-23 E7).
            included_deployments: Every deployment she includes belongs to the survey (UC-23 V2.1,
                UC-23 E3).

        Returns:
            Each field of the result and the data it comes from:
            pdf: the PDF to read, every station at about 11 km (UC-23 post, D-792, D-952).
            spreadsheet: the spreadsheet to reuse.
            stamp: the date, the survey, the evidence level, the methods, the rule version, the
                calibration version and the Final fields read (UC-23 V2.2).
        """
        raise NotImplementedError

    def get_detections_over_time(
        self, expert: PersonId, filters: AnalysisFilters, grouping: TimeGrouping
    ) -> DetectionsOverTime:
        """Returns the detections of the filters grouped by the chosen time unit.

        Use-case steps: UC-21 V1.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V1.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V1.1, UC-21 E3,
                UC-21 E5).
            grouping: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            grouping: the grouping of the call: Month or HourOfDay.
            species: one SpeciesBins for each species: its independent detections in each bin (UC-21
                V1.2).
        """
        raise NotImplementedError

    def get_export_preview(self, coordinator: PersonId, request: ExportRequest) -> ExportPreview:
        """Returns what the package would hold for the request, with its warnings.

        Use-case steps: UC-11 main.1, UC-11 V1.3, UC-11 E1.1, UC-11 E2.2, UC-11 E5.2.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-11 main.1).
            P4: The files of media showing people are chosen only when the organisation allowed them
                with a signed choice, and a password is given then (UC-11 E2, D-961).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 pre).
            request: Every survey, deployment and earlier package that the request names exists
                (UC-11 main.1, UC-11 V1.3, UC-11 E1).

        Returns:
            Each field of the result and the data it comes from:
            evidence_level: request.evidence_level (A fixed list of C42 values read at that level,
                D-170).
            packages: one PackagePreview for each sampling design (C78.samplingDesign), counting the
                deployments, media, observations, species and individuals in the scope (D-761,
                D-766); nothing in the scope reaches the evidence level when the list is empty
                (UC-11 E1.1).
            left_out: the counts left out for each reason: media showing people, exact coordinates,
                fields below the evidence level, restricted fields, media in Papelera or erased, a
                protected station, clip sound, unclassified sequences (UC-11 main.2).
            observation_tags: the observation fields the package carries as tags (A229, C41).
            package_marks: InternalPeople or InternalExactCoordinates, when the package carries the
                people files or the exact places (D-961, D-1005).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        self._refuse_unknown(request.scope, request.earlier_package)
        return self._preview(request)

    def get_file_state_warning(
        self, coordinator: PersonId, media: MediaSelection, state: FileState
    ) -> FileStateWarning:
        """Returns what stops counting if the files take the new state.

        The warning also names the dataset versions that could no longer be trained again, and PACHA
        shows it before a coordinator changes the state of the files. Use-case steps: UC-10 V7.1.

        Args:
            coordinator: A person with this identifier exists and holds the coordinator role in
                force (UC-10 V7.1, D-190, D-1009).
            media: The selection names at least one medium, and each medium that it names exists
                (UC-10 V7.1).
            state: The state that the files would take. A restore gives a warning with three empty
                parts.

        Returns:
            Each field of the result and the data it comes from:
            nights: each deployment with the nights of its whole cards in the selection, the fourth
                kind of a period worked without data (UC-22 main.2). Single files take no night
                away, because that rule names cards.
            detections: each species with the independent detections that would leave its count
                (UC-23 main.2), with no rate.
            versions: the dataset versions that hold one of the files and could no longer be trained
                again (D-968, D-872).
        """
        raise NotImplementedError

    def get_human_disturbance(self, expert: PersonId, filters: AnalysisFilters) -> HumanDisturbance:
        """Returns the people and vehicle detections of the scope.

        Use-case steps: UC-21 V9.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V9.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V9.1, UC-21 E3,
                UC-21 E5).

        Returns:
            Each field of the result and the data it comes from:
            people_rate: the detection rate of people per 100 trap-nights for each camera.
            vehicle_rate: the detection rate of vehicles per 100 trap-nights for each camera.
            overlap_with_species: the overlap in time with each species.
        """
        raise NotImplementedError

    def get_map_by_metric(
        self, expert: PersonId, filters: AnalysisFilters, metric: MapMetric
    ) -> MetricMap:
        """Returns the deployment map coloured by the chosen metric.

        Use-case steps: UC-21 V3.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V3.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V3.1, UC-21 E3,
                UC-21 E5).
            metric: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            metric: the metric of the call.
            deployments: one MetricDeployment for each deployment: its station, the value of the
                metric, whether it lies below the minimum effort, and whether a rate at one camera
                or one deployment is only descriptive (UC-21 V3.2).
        """
        raise NotImplementedError

    def get_model_only_analysis(
        self, expert: PersonId, filters: AnalysisFilters
    ) -> ModelOnlyAnalysis:
        """Returns the analysis that rests on model proposals alone, for the scope.

        Use-case steps: UC-21 V12.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V12.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V12.1, UC-21 E3,
                UC-21 E5).

        Returns:
            Each field of the result and the data it comes from:
            label: the label «solo modelo» that marks the analysis (UC-21 V12.2).
            models_used: each model used, with its name, whether it is untested, and its precision
                and recall per category at the test stations (C13, C65).
            counted_sequences: the sequences the models labelled for automated categories.
            disagreements: the sequences where the models disagree.
            sequences_without_result: the sequences without a stored result.
            not_automated_labels: the labels of categories that are not automated, counted apart.
            untested_labels: the labels of untested models, counted apart.
        """
        raise NotImplementedError

    def get_next_package_version(
        self, coordinator: PersonId, new_version_of: PublishedPackageId
    ) -> str:
        """Returns the version number that a new version of the package would take.

        Use-case steps: UC-11 V2.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-11 V2.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 pre).
            new_version_of: A published package with this identifier exists (UC-11 V2.1).

        Returns:
            Each field of the result and the data it comes from:
            version: the published versions of the package she names, in order: 1.0, then 1.1, 1.2
                (C78.versionNumber, A176).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return self._ports.export.packages.next_version_number(new_version_of, None)

    def get_opened_view(self, expert: PersonId, name: str) -> OpenedView:
        """Returns a kept view with the filters that no longer apply.

        Use-case steps: UC-21 E5.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 E5.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            name: The expert keeps a view of this name (UC-21 E5.1).

        Returns:
            Each field of the result and the data it comes from:
            filters: the filters of the kept view that still apply: a survey, a deployment or an
                individual that exists, and a field she may still see.
            not_applied: each filter that could not be applied, with the reason: SurveyGone,
                DeploymentGone, IndividualDeleted or FieldRestricted (UC-21 E5.1).
        """
        raise NotImplementedError

    def get_r_inputs(
        self, expert: PersonId, filters: AnalysisFilters, request: RInputsRequest
    ) -> RInputs:
        """Returns the input tables that an R script needs for the scope.

        Use-case steps: UC-21 V11.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V11.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V11.1, UC-21 E3,
                UC-21 E5).
            request: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            files: the tables in the formats of unmarked, secr and camtrapR, one ExportFile each.
            r_script: the short R script that reads them (UC-21 V11.2, UC-11 V3).
        """
        raise NotImplementedError

    def get_scope_comparison(
        self, expert: PersonId, filters: AnalysisFilters, second_scope: AnalysisFilters
    ) -> ScopeComparison:
        """Returns the analysis of two scopes side by side.

        Use-case steps: UC-21 V2.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V2.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V2.1, UC-21 E3,
                UC-21 E5).
            second_scope: Every survey, deployment, camera, card and individual that the filters
                name exists, and the independence interval is more than 0 minutes (UC-21 V2.1).

        Returns:
            Each field of the result and the data it comes from:
            first: the AnalysisResults of the first scope, as get_analysis builds them.
            second: the AnalysisResults of the second scope, with the same results and charts (UC-21
                V2.2).
        """
        raise NotImplementedError

    def get_species_inventory(self, expert: PersonId, filters: AnalysisFilters) -> SpeciesInventory:
        """Returns the species seen in the scope with their counts.

        Use-case steps: UC-21 V5.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V5.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V5.1, UC-21 E3,
                UC-21 E5).

        Returns:
            Each field of the result and the data it comes from:
            species_list: the species seen with their counts.
            observed_richness: the number of species seen.
            accumulation_curve: the species accumulated over stations.
            chao2: the Chao2 estimate of richness.
            sample_coverage: the share of the community the sample covers.
            hill_numbers: the Hill numbers of order 0, 1 and 2.
            similarities: the similarity between height bands.
        """
        raise NotImplementedError

    def get_view(self, expert: PersonId, name: str) -> dtos.NamedView:
        """Returns a kept view with its filters.

        Use-case steps: UC-21 V13.2, UC-21 E6.3.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V13.2).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            name: The expert keeps a view of this name (UC-21 V13.2, UC-21 E6.3).

        Returns:
            Each field of the result and the data it comes from:
            name: NamedView.name (strike S14).
            filters: NamedView.filters, as kept.
            kept_on_this_computer: true: a view is kept on the computer where she made it (UC-21
                V13.2).
        """
        raise NotImplementedError

    def keep_view(self, expert: PersonId, name: str, filters: AnalysisFilters) -> None:
        """Keeps the filters under a name on this computer.

        Use-case steps: UC-21 V13.1, UC-21 E6.2.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V13.1).

        Postconditions:
            Q1: A named view exists for the expert with her filters, kept on this computer (UC-21
                V13.2).

        Records:
            NamedView (D-265, D-580).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            name: The name is not empty (UC-21 V13.1).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V13.1).

        Raises:
            ViewNameTaken: She already keeps a view of that name (UC-21 E6).
        """
        raise NotImplementedError

    def list_detection_counts_by_level(
        self, expert: PersonId, rate_request: RateRequest
    ) -> set[LevelDetectionCount]:
        """Counts the detections of the request for each evidence level.

        Use-case steps: UC-23 E2.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-23 E2.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-23 pre).
            rate_request: The survey exists, the period lies inside its own dates, and the
                independence interval is more than 0 minutes (UC-23 E2.1, UC-23 E4, UC-23 E7).

        Returns:
            Each field of the result and the data it comes from:
            level: each value of the EvidenceLevel enumeration.
            detections: the independent detections of the survey at that level (D-759).
        """
        raise NotImplementedError

    def list_detection_rate_reports(
        self,
        expert: PersonId,
        surveys: set[SurveyId],
        evidence_level: EvidenceLevel,
        independence_interval: dt.timedelta,
    ) -> list[DetectionRateReport]:
        """Lists the detection rate reports of several surveys.

        Use-case steps: UC-23 V1.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-23 V1.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-23 pre).
            surveys: Every survey exists, and the independence interval is more than 0 minutes
                (UC-23 V1.1, UC-23 E4).
            evidence_level: The contract states no precondition on this argument.
            independence_interval: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            survey: the survey of the report.
            period: the survey's own dates.
            evidence_level: the evidence level of the call.
            independence_interval: the independence interval of the call.
            rates: the rates of the survey, pooled over its own deployments and dates, each with its
                interval (UC-23 V1.2).
            stations_with_effort: the stations of the survey that kept effort.
            sequences_without_boxes: the sequences of the survey that hold no box.
            not_found_deployments: the deployments not found in the survey.
            methods: the methods the result names.
            model_only: the models used at the model-only level.
        """
        raise NotImplementedError

    def list_export_problems(
        self, coordinator: PersonId, request: ExportRequest
    ) -> list[ExportProblem]:
        """Lists the problems that stop the export, each with its cause.

        Use-case steps: UC-11 E3.1, UC-11 E4.1, UC-11 E6.1, UC-11 E7.1, UC-11 E8.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-11 E3.1).
            P4: The metadata check of step 2, or the last export attempt of this request, found a
                problem (UC-11 E3, UC-11 E4, UC-11 E8).

        Effects outside PACHA's files:
            Reads the result of the last validation and scan that export_package ran on this
            computer (UC-11 E3.1, UC-11 E8.1).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 pre).
            request: Every survey, deployment and earlier package that the request names exists
                (UC-11 E3.1, UC-11 E4.1, UC-11 E6.1, UC-11 E7.1, UC-11 E8.1).

        Returns:
            Each field of the result and the data it comes from:
            kind: ValidationError, MetadataIncomplete, LicenceNotAccepted, DestinationLacksRoom,
                ExportStopped, CloudStoreUnreachable or ExactCoordinateFound.
            file: the file of the package that holds the problem, when it has one.
            field: the field or the metadata that holds it.
            message: the cause, as PACHA says it.
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        self._refuse_unknown(request.scope, request.earlier_package)
        return [*self._check_metadata(request), *self._last_run_problems(request)]

    def list_exported_packages(
        self, coordinator: PersonId, destination: str
    ) -> list[ExportedPackage]:
        """Lists the packages written to the destination.

        Use-case steps: UC-11 main.4.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-11 main.4).

        Effects outside PACHA's files:
            Reads the packages that the last export wrote at the destination (UC-11 main.4).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 pre).
            destination: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            name: the name of the package folder at the destination.
            design: the sampling design of the package (C78.samplingDesign).
            destination: the destination of the call.
            validated_against: the Camtrap DP version it validated against, 1.0.2 (QA-7).
            locked: whether the package is locked with a password (D-951, D-1005).
        """
        # The local API lets only a coordinator call it, so the query reads no role (QA-5).
        del coordinator
        return self._ports.export.destination.packages_at(ExportDestination(destination))

    def list_height_band_metrics(
        self, expert: PersonId, filters: AnalysisFilters
    ) -> list[HeightBandMetrics]:
        """Lists richness, detection rate and naive occupancy for each altitude band of 500 m.

        Each band comes with its deployments.

        Use-case steps: UC-21 V6.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V6.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V6.1, UC-21 E3,
                UC-21 E5).

        Returns:
            Each field of the result and the data it comes from:
            band: the altitude band of 500 m: from and to, in metres.
            richness: the species seen at the deployments of the band.
            detection_rate: the detection rate per 100 trap-nights of the band.
            naive_occupancy: the share of the band's stations where a species was detected.
            deployments: the deployments in the band; a person who is not a coordinator places each
                station by its band only (UC-21 V6.2, QA-0).
        """
        raise NotImplementedError

    def list_individual_histories(
        self, expert: PersonId, filters: AnalysisFilters, species: str
    ) -> list[IndividualHistory]:
        """Lists the sightings of each known individual of a species.

        Use-case steps: UC-21 V8.1.

        Preconditions:
            P2: The actor holds the expert role in force (UC-21 V8.1).

        Args:
            expert: A person with this identifier exists in the organisation (UC-21 pre).
            filters: Every survey, deployment, camera, card and individual that the filters name
                exists, and the independence interval is more than 0 minutes (UC-21 V8.1, UC-21 E3,
                UC-21 E5).
            species: The contract states no precondition on this argument.

        Returns:
            Each field of the result and the data it comes from:
            individual: the individual's code (C46).
            detections: the detections of the individual.
            cameras: the cameras it visited.
            resightings: the surveys where it was seen again, with the detections in each.
            timeline: each detection with its time and camera.
            largest_distance_km: the largest distance between its cameras, shown to a coordinator
                only, since it needs exact places (UC-21 V8.2).
        """
        raise NotImplementedError

    def set_default_licences(
        self, coordinator: PersonId, default_data_licence: str, default_media_licence: str
    ) -> None:
        """Sets the licences that every export starts with, one for the data and one for the media.

        Use-case steps: UC-11 V4.1.

        Preconditions:
            P2: The actor holds the coordinator role in force (UC-11 V4.1).

        Postconditions:
            Q1: The organisation starts every export with this data licence.
            Q2: The organisation starts every export with this media licence.

        Records:
            Organisation (D-265, D-580).

        Args:
            coordinator: A person with this identifier exists in the organisation (UC-11 pre).
            default_data_licence: The contract states no precondition on this argument.
            default_media_licence: The contract states no precondition on this argument.
        """
        previous = self._ports.organisations.default_licences()
        new_licence = LicenceRecord.create(default_data_licence, default_media_licence, previous)
        # Only Synchronisation and membership writes the organisation, so the command appends a
        # record that her key signs, and that module's subscriber sets the two licences once the
        # record arrives and counts. While the cloud store does not answer, the record waits in
        # the outbox and the licences in force stay (D-1057, D-370; B1 of the contract).
        self._ports.outbox.append(
            self._record(coordinator, RecordType.LICENCE, licence_body(new_licence))
        )

    def _validates_against_camtrap_dp(self, request: ExportRequest) -> bool:
        """Tell whether every package of the request validates against Camtrap DP (QA-7).

        Steps that call it: export_package 3.

        Args:
            request: The export's request, whose packages the staging folder holds.

        Returns:
            True when no package has a problem.
        """
        return not self._problems_of(request)

    def _scan_finds_exact_coordinate(self, request: ExportRequest) -> bool:
        """Tell whether the scan finds an exact coordinate in a file of any package (QA-0).

        Steps that call it: export_package 4.

        Args:
            request: The export's request, whose packages the staging folder holds.

        Returns:
            True when a table, the descriptor, a still or a clip holds one.
        """
        return bool(self._exact_coordinates_in(request))

    def _problems_of(self, request: ExportRequest) -> list[Problem]:
        """List where the packages of the request break Camtrap DP, package by package."""
        staged = self._ports.export.staging.staged(request)
        return [problem for package in staged.packages for problem in package.problems]

    def _exact_coordinates_in(self, request: ExportRequest) -> list[Problem]:
        """List where the files of the request's packages hold an exact coordinate."""
        staged = self._ports.export.staging.staged(request)
        return [
            problem
            for package in staged.packages
            for problem in scan_for_exact_coordinates(package.folder, package.exact_places)
        ]

    def _prepared(
        self,
        coordinator: PersonId,
        request: ExportRequest,
        designs: dict[SamplingDesign, frozenset[SurveyId]],
    ) -> tuple[ExportJob, CopiedTables]:
        """Read, on the core's thread, what the work apart needs, and refuse what fails already.

        The rule and the record files are read here, and the session that shows the rows opens
        here too. No exchange is halfway while the core's thread runs this step, so the release
        record names the state that the packages hold, whatever an exchange writes before the
        thread apart reads the rows (Q8; D-587). An exchange that waited for the export would hold
        the answers of this computer back for minutes, and an export that read again after each
        exchange would never end (D-1114, the ruling of 31 December 2026). A scope without a
        sampling design and a typed version that is no number stop the call before any file is
        built.

        Args:
            coordinator: The person who exports.
            request: The export's request.
            designs: The surveys of each design that the scope reaches (D-766).

        Returns:
            What the work apart needs, and the open session. The caller closes the session unless
            the export's thread runs and closes it.

        Raises:
            InvalidInputError: When the scope reaches no survey with a sampling design, or a
                typed version is no number.
        """
        ports = self._ports.export
        if not designs:
            problem = "no survey of the scope has a sampling design, so no package can be written"
            raise InvalidInputError(_SCOPE_INPUT, problem)
        versions = {}
        if is_publication(request):
            for design in designs:
                versions[design] = checked_version(
                    request.version
                    or ports.packages.next_version_number(request.earlier_package, design)
                )
        # The facts and the rows show one moment, so any later change starts a retry again.
        facts = ports.facts.read()
        locks: tuple[PackageLock, ...] = ()
        if marks_of(request) and request.password:
            # One package for each design, and each draws a salt of its own.
            locks = tuple(PackageLock.of_password(request.password) for _ in designs)
        job = ExportJob(
            facts=facts,
            attempt=ExportAttemptId(uuid.uuid4()),
            locks=locks,
            coordinator=coordinator,
            request=request,
            designs=MappingProxyType(dict(designs)),
            rule=ports.rules.version(),
            files_used=tuple(ports.record_files.used()),
            created=self._ports.clock.now(),
            choices=OrganisationChoices(
                people_media=self._ports.organisations.includes_people_media(),
                clip_sound=self._ports.organisations.allows_clip_sound(),
            ),
            tags=ports.fields.observation_tags(request),
            versions=MappingProxyType(versions),
        )
        # The session opens last, so a refusal above leaves none to close.
        return job, ports.files.open_for_another_thread()

    def _require_the_cloud_store(self, request: ExportRequest) -> None:
        """Refuse a package for publication while this computer is not synchronised (UC-11 E7).

        Args:
            request: The export's request, whose last run keeps the problem.

        Raises:
            CloudStoreNotSynchronised: When the last exchange did not complete or a record still
                waits in the outbox.
        """
        cloud = self._ports.export.cloud
        if cloud.last_exchange_completed() and not cloud.records_waiting():
            return
        problem = unsynchronised_problem()
        self._last_runs.note(request, [problem])
        raise CloudStoreNotSynchronised(problem.message)

    def _export_apart(
        self,
        job: ExportJob,
        progress: TaskProgress,
        source: PlanSource,
        apart: ThreadApart,
    ) -> None:
        """Run the long part of an export on its own thread, and hand every write back.

        The thread reads files and writes the staging folder and the destination. The list of
        background work and the outbox belong to the core's thread, so each report and the
        records go back to it as steps (D-1057, D-1059).

        Args:
            job: What the core's thread read before the work went apart.
            progress: The export's report in the list of background work.
            source: The open session of a new start, or the plans that a stopped export kept.
            apart: The way back to the core's thread.

        Raises:
            Exception: The refusal or the failure that stopped the export, after the list shows it.
        """
        run = ExportRun(progress, apart)
        try:
            with closing_session(source):
                made = self._build_and_write(job, run, progress.task, source)
        except ExportStopped:
            self._last_runs.note(job.request, [stopped_problem(None)])
            run.stopped()
            return
        except Exception as error:
            run.failed(str(error))
            raise
        # The package is at the destination now, so its records are owed even if PACHA quits
        # before the core's thread runs this step: a plain hand-back would be dropped then, and
        # nothing would name the package (Q1, Q8; D-587, D-1059).
        apart.hand_back_conclusion(partial(self._conclude, job, progress, made))

    def _build_and_write(
        self,
        job: ExportJob,
        run: ExportRun,
        task: TaskId,
        source: PlanSource,
    ) -> list[PublishedPackage]:
        """Build, check and write the packages, and give the published package of each design.

        Everything that can fail is built and checked before the first byte reaches the
        destination (UC-11 main.4, E3, E8), so a refused export leaves nothing there.

        Args:
            job: What the core's thread read before the work went apart.
            run: The export's reports to the core's thread.
            task: The export's task, which names its folders.
            source: The open session of a new start, or the plans that a stopped export kept.

        Returns:
            The published package of each design when the request is for publication (Q1 to Q7).

        Raises:
            PackageFailsValidation: A package breaks Camtrap DP.
            ExactCoordinateFound: The scan finds an exact coordinate that her choice did not allow.
            ExportStopped: The coordinator cancelled the export, or PACHA is closing.
        """
        request = job.request
        staging = self._ports.export.staging
        with staging.export_for(request, task.hex) as staged, self._keeping(job, task, run):
            made = self._build_packages(job, staged, run, task, source)
            # A refusal keeps its problems for the list that the coordinator reads next, and a
            # run that gets past both checks and writes clears them (UC-11 E3.1, E8.1).
            if not self._validates_against_camtrap_dp(request):
                found = self._problems_of(request)
                self._last_runs.note(request, validation_problems(found))
                raise PackageFailsValidation(refusal_text(found))
            # A package for publication that asks for exact places carries them rounded, so its
            # scan runs too (QA-0).
            if not carries_exact_places(request) and self._scan_finds_exact_coordinate(request):
                found = self._exact_coordinates_in(request)
                self._last_runs.note(request, coordinate_problems(found))
                raise ExactCoordinateFound(refusal_text(found))
            # A quit of PACHA during the validation or the scan stops the export here, before the
            # long copy to the destination starts, and a quit during the build stopped it at its
            # next unit (UC-50 E2; D-1059). The copy itself runs to its end, and its records then
            # follow through the conclusion handed back below.
            run.stop_when_asked()
            self._write_package(request, job.locks or None)
            self._last_runs.note(request, [])
        return made

    @contextlib.contextmanager
    def _keeping(self, job: ExportJob, task: TaskId, run: ExportRun) -> Iterator[None]:
        """Lock the finished files of an export that stops, and drop them when nothing goes on.

        A refusal of the package is no stop, so the next export starts again (UC-11 E3, E8), and a
        cancelled export goes whole (UC-50 V1). The destination that failed, a quit of PACHA or a
        file that cannot be written leaves the finished files for a retry (UC-11 E6, D-880).

        Args:
            job: What the export read, which names the folder of this start's kept files.
            task: The export's task, which names its folders.
            run: The export's reports, which know whether its person cancelled it.

        Yields:
            Nothing; the block is the export.
        """
        try:
            yield
        except (PackageFailsValidation, ExactCoordinateFound, InvalidInputError):
            self._kept.discard(task)
            raise
        except Exception as stop:
            if isinstance(stop, ExportStopped) and run.cancelled:
                self._kept.discard(task)
            else:
                self._kept.lock_finished(task, job.attempt)
            raise
        self._kept.discard(task)

    def _conclude(
        self, job: ExportJob, progress: TaskProgress, made: list[PublishedPackage]
    ) -> None:
        """Run on the core's thread: append the records of the finished export, then end its task.

        Args:
            job: What the core's thread read before the work went apart.
            progress: The export's report in the list of background work.
            made: The published package of each design; none for an internal package.
        """
        with showing_failure(progress):
            records = [
                self._record(job.coordinator, RecordType.PACKAGE, package_body(package))
                for package in made
            ]
            records.append(self._release_record(job.coordinator, job.rule, job.files_used))
            # One act appends the package records and the release record together, so no record
            # file names a package without the files that it used (Q1 to Q8; D-265).
            self._ports.outbox.append(*records)
        progress.finish()

    def _build_packages(
        self,
        job: ExportJob,
        staged: StagedExport,
        run: ExportRun,
        task: TaskId,
        source: PlanSource,
    ) -> list[PublishedPackage]:
        """Build and check one package for each design in the staging folder (UC-11 main.4).

        Args:
            job: What the core's thread read before the work went apart.
            staged: The export's folder in the staging folder.
            run: The export's reports to the core's thread.
            task: The export's task, which names its folders.
            source: The open session of a new start, or the plans that a stopped export kept.

        Returns:
            The published package of each design when the request is for publication (Q1 to
            Q7); none for an internal package, which takes no number.

        Raises:
            InvalidInputError: When a protected station has no random code.
            ExportStopped: When the coordinator cancelled the export, or PACHA is closing.
        """
        ports = self._ports.export
        if isinstance(source, CopiedTables):
            # The copying and the writing can take half an hour, so the session closes before
            # they start and the core can empty the write-ahead logs again.
            with contextlib.closing(source):
                plans = self._plans(job, task, source)
            # Kept before the first copy, so that a stop at any file, a power cut included,
            # leaves what a retry goes on from (UC-11 E6.2).
            self._kept.save(task, KeptExport(job, plans))
        else:
            plans = source
        # A unit is a file that leaves and a package built, so the list shows how far it got.
        run.set_total(sum(len(plan.files.leaving) for plan in plans) + len(plans))
        for plan in plans:
            metadata = metadata_of(
                job.request,
                contributors=plan.contributors,
                rule=job.rule,
                created=job.created,
                published=None if plan.published is None else published_version(plan.published),
            )
            files = FileCopy(plan.files, ports.media_store, run.one_more)
            staged.add(
                ended_at(plan.sources, job.created),
                metadata,
                copy=files,
                exact_places=plan.exact,
                restore=partial(self._kept.restore, task, job.attempt),
                boxes=self._kept.read_boxes(task, job.attempt, plan.sources.design, plan.boxed),
            )
            run.one_more()
        return [plan.published for plan in plans if plan.published is not None]

    def _plans(
        self, job: ExportJob, task: TaskId, session: CopiedTables
    ) -> tuple[PackagePlan, ...]:
        """Read each design's rows and box rows, and decide what leaves, before a file moves."""
        request = job.request
        read = read_packages(
            session,
            request.scope,
            job.designs,
            level=request.evidence_level,
            automated=NO_AUTOMATION,
        )
        plans = []
        for design, package in read.items():
            try:
                protected = protect(package, request)
            except ProtectedStationWithoutCodeError as error:
                raise InvalidInputError(_SCOPE_INPUT, str(error)) from error
            # An internal package has no version, so it makes no published package (Q1).
            version = job.versions.get(design)
            published = None
            if version is not None:
                published = PublishedPackage.create(
                    design,
                    request.title,
                    version,
                    job.designs[design],
                    request.earlier_package,
                    job.tags & package.tag_fields,
                )
            plans.append(
                PackagePlan(
                    exact=exact_places(package),
                    sources=protected,
                    contributors=contributors_of(session, protected.surveys),
                    files=plan_files(protected, request, job.choices),
                    published=published,
                    boxed=self._kept.keep_boxes(
                        task,
                        job.attempt,
                        design,
                        read_box_rows(session, protected, request.evidence_level),
                    ),
                )
            )
        return tuple(plans)

    def _write_package(self, request: ExportRequest, locks: tuple[PackageLock, ...] | None) -> None:
        """Write the staged packages to the destination whole, locked when they must be.

        Args:
            request: The export's request.
            locks: What locks each package, in the order of its build, or None.

        Raises:
            OSError: When the destination lacks room or fails; nothing stays there (B1).
        """
        ports = self._ports.export
        try:
            ports.destination.write_package(request, locks)
            if marks_of(request):
                ports.destination.lock_package(request)
        except OSError as error:
            self._last_runs.note(request, [stopped_problem(error)])
            raise

    def _release_record(
        self, coordinator: PersonId, rule: RuleVersionNumber, files_used: tuple[str, ...]
    ) -> Record:
        """Make the signed record of the rule version and the record files that the export read."""
        release = ReleaseRecord.create(rule, list(files_used))
        return self._record(coordinator, RecordType.RELEASE, release_body(release))

    def _record(
        self, author: PersonId, record_type: RecordType, body: dict[str, JsonValue]
    ) -> Record:
        """Make one record of an act, dated by the trusted clock and signed by this computer."""
        return make_record(
            self._ports.clock,
            record_type=record_type,
            version=RECORD_VERSION,
            author=author,
            key=self._ports.key,
            body=body,
        )

    def _find_view(self, expert: PersonId, name: str) -> domain.NamedView | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: keep_view 2, get_opened_view 2 and get_view 2.
        """
        raise NotImplementedError

    def _preview(self, request: ExportRequest) -> ExportPreview:
        """Count what the request's packages would hold and leave out, as the export builds them.

        Steps that call it: get_export_preview 2 to 5.

        Args:
            request: The export's request.

        Returns:
            The preview. A scope that reaches no survey with a sampling design holds nothing.

        Raises:
            InvalidInputError: When a protected station of a package for publication has no random
                code, so the package could not hide its name.
        """
        ports = self._ports.export
        designs = ports.deployments.sampling_designs_of(request.scope)
        # A scope that reaches no survey with a sampling design holds nothing, and no file is read.
        read = {}
        if designs:
            with ports.files.reading() as session:
                read = read_packages(
                    session,
                    request.scope,
                    designs,
                    level=request.evidence_level,
                    automated=NO_AUTOMATION,
                )
        try:
            return preview_of(
                read, request, self._choices(), ports.fields.observation_tags(request)
            )
        except ProtectedStationWithoutCodeError as error:
            raise InvalidInputError(_SCOPE_INPUT, str(error)) from error

    def _refuse_unknown(
        self, scope: ExportScope, earlier_package: PublishedPackageId | None
    ) -> None:
        """Refuse a scope or an earlier package that names what does not exist (P3 of the queries).

        Args:
            scope: The scope that the request names.
            earlier_package: The package that the request is a new version of, or None.

        Raises:
            UnknownIdentifierError: When a survey, a deployment or the earlier package does not
                exist.
        """
        ports = self._ports.export
        surveys, deployments = ports.deployments.missing_in(scope)
        named = sorted([*(str(item) for item in surveys), *(str(item) for item in deployments)])
        if named:
            message = f"no survey or deployment has the identifier {named[0]}"
            raise UnknownIdentifierError(message)
        if earlier_package is not None:
            # A package that the file does not hold makes this call raise UnknownIdentifierError,
            # which is the refusal wanted here; the number that it returns is not used.
            ports.packages.next_version_number(earlier_package, None)

    def _choices(self) -> OrganisationChoices:
        """Read the organisation's two signed choices that decide which files may leave."""
        return OrganisationChoices(
            people_media=self._ports.organisations.includes_people_media(),
            clip_sound=self._ports.organisations.allows_clip_sound(),
        )

    def _check_metadata(self, request: ExportRequest) -> list[ExportProblem]:
        """List what the request and its surveys lack before any file is built (UC-11 E4, D-385).

        Steps that call it: list_export_problems 2.

        Args:
            request: The export's request.

        Returns:
            The problems of the metadata, empty when they are complete and right.
        """
        scope = request.scope
        # A scope that names nothing reaches no survey, and no file is read for it.
        surveys = read_surveys(self._ports.export.files, scope) if _names_any(scope) else []
        return metadata_problems(request, surveys, self._choices())

    def _last_run_problems(self, request: ExportRequest) -> list[ExportProblem]:
        """List what stopped the last export of this request on this computer (UC-11 E3, E6, E8).

        Steps that call it: list_export_problems 3.

        Args:
            request: The export's request.

        Returns:
            The problems that the last run met; empty when it never ran or it finished.
        """
        return self._last_runs.of(request)

    def _build_input_files(self, request: AnalysisInputsRequest) -> list[AnalysisInputFile]:
        """List the files that the request makes, each with its R script (UC-11 V3.1).

        Steps that call it: get_analysis_input_files 4.

        Args:
            request: The request for analysis inputs.

        Returns:
            The files in the order that the script reads them.

        Raises:
            InvalidInputError: When detection or capture histories are asked for without a species.
            UnknownIdentifierError: When Annotation holds no species of the request's identifier.
        """
        name = None
        if request.species is not None:
            name = species_name(self._ports.export.files, request.species)
        return files_for(request, name)

    def _independent_detections(
        self, sequences: list[Sequence], interval: dt.timedelta
    ) -> list[Detection]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_analysis 5 and get_detections_over_time 3.
        """
        raise NotImplementedError

    def _species_detections(
        self, detections: list[Detection], filters: AnalysisFilters
    ) -> list[SpeciesDetections]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_analysis 6.
        """
        raise NotImplementedError

    def _map_of(
        self, deployments: list[Deployment], expert: PersonId, *, public_mode: bool
    ) -> DeploymentMap:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_analysis 7.
        """
        raise NotImplementedError

    def _bins_of(self, detections: list[Detection], grouping: Grouping) -> list[SpeciesBins]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_detections_over_time 4.
        """
        raise NotImplementedError

    def _analysis_of(self, filters: AnalysisFilters, expert: PersonId) -> AnalysisResults:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_scope_comparison 4.
        """
        raise NotImplementedError

    def _metric_value(
        self, deployment: Deployment, metric: Metric, detections: list[Detection]
    ) -> float | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_map_by_metric 4.
        """
        raise NotImplementedError

    def _overlap_of(
        self, detections: list[Detection], species: SpeciesId, other_species: SpeciesId | None
    ) -> OverlapCoefficient | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_activity_pattern 4.
        """
        raise NotImplementedError

    def _inventory_of(
        self, detections: list[Detection], deployments: list[Deployment]
    ) -> SpeciesInventory:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_species_inventory 4.
        """
        raise NotImplementedError

    def _metrics_by_band(
        self, detections: list[Detection], deployments: list[Deployment]
    ) -> list[HeightBandMetrics]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_height_band_metrics 4.
        """
        raise NotImplementedError

    def _structure_of(
        self, detections: list[Detection], species: SpeciesId
    ) -> BehaviourAndStructure:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_behaviour_and_structure 4.
        """
        raise NotImplementedError

    def _disturbance_of(
        self, detections: list[Detection], deployments: list[Deployment]
    ) -> HumanDisturbance:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_human_disturbance 4.
        """
        raise NotImplementedError

    def _build_tables(self, filters: AnalysisFilters, request: ExportRequest) -> RInputs:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_r_inputs 4.
        """
        raise NotImplementedError

    def _render_files(
        self,
        source: AnalysisFilters | RateRequest,
        viewer: PersonId | None,
        included_deployments: set[DeploymentId] | None,
    ) -> AnalysisFiles:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_analysis_files 4 and get_detection_rate_report_files 3.
        """
        raise NotImplementedError

    def _species_rates(
        self,
        detections: list[Detection],
        survey: SurveyId,
        included_deployments: set[DeploymentId] | None,
    ) -> set[SpeciesRate]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_detection_rate_report 4 and list_detection_rate_reports 4.
        """
        raise NotImplementedError

    def _count_by_level(
        self, sequences: list[Sequence], interval: dt.timedelta
    ) -> set[LevelDetectionCount]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_detection_counts_by_level 3.
        """
        raise NotImplementedError
