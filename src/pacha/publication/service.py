"""The operations of Publication and analysis, one method of Publication each.

Each operation keeps the catalog's name and signature, and its docstring states its design contract:
the preconditions, the postconditions and the exceptions, each with the use-case steps and decisions
behind it. A body raises NotImplementedError until the task that builds the operation fills it
(D-1114).
"""

# pylint: disable=duplicate-code  # Every skeleton has the same body until its task fills it.
# pylint: disable=too-many-lines  # The generator writes every item of the design here.

import datetime as dt

from pacha.publication import domain
from pacha.publication.domain import Detection, Grouping, LicenceRecord, Metric
from pacha.publication.ports import PublicationPorts
from pacha.publication.records import RECORD_VERSION, RecordType, licence_body
from pacha.shared_kernel import dtos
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
    HeightBandMetrics,
    HumanDisturbance,
    IndividualHistory,
    LeftOut,
    LevelDetectionCount,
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
from pacha.shared_kernel.enumerations import EvidenceLevel, MapMetric, TimeGrouping
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    PersonId,
    PublishedPackageId,
    SpeciesId,
    SurveyId,
)
from pacha.shared_kernel.records import make_record
from pacha.shared_kernel.views import Deployment, Sequence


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

    def export_package(self, coordinator: PersonId, request: ExportRequest) -> None:
        """Writes the Camtrap DP package of the request to the destination.

        The operation writes one package for each sampling design, and creates a published package
        with its version number only when the request is for publication.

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
        """
        raise NotImplementedError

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
        raise NotImplementedError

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
        raise NotImplementedError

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
        raise NotImplementedError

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
        raise NotImplementedError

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
        raise NotImplementedError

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
        raise NotImplementedError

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
            make_record(
                self._ports.clock,
                record_type=RecordType.LICENCE,
                version=RECORD_VERSION,
                author=coordinator,
                key=self._ports.key,
                body=licence_body(new_licence),
            )
        )

    def _validates_against_camtrap_dp(self, request: ExportRequest) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: export_package 3.
        """
        raise NotImplementedError

    def _scan_finds_exact_coordinate(self, request: ExportRequest) -> bool:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: export_package 4.
        """
        raise NotImplementedError

    def _find_view(self, expert: PersonId, name: str) -> domain.NamedView | None:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: keep_view 2, get_opened_view 2 and get_view 2.
        """
        raise NotImplementedError

    def _left_out(self, request: ExportRequest) -> list[LeftOut]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_export_preview 5.
        """
        raise NotImplementedError

    def _check_metadata(self, request: ExportRequest) -> list[ExportProblem]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_export_problems 2.
        """
        raise NotImplementedError

    def _last_run_problems(self, request: ExportRequest) -> list[ExportProblem]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: list_export_problems 3.
        """
        raise NotImplementedError

    def _build_input_files(self, request: ExportRequest) -> list[AnalysisInputFile]:
        """Derived query: computes its answer from stored data and changes nothing.

        Steps that call it: get_analysis_input_files 4.
        """
        raise NotImplementedError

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
