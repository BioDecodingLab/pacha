"""The contract tests of export_package, an operation of Publication.

The coordinator writes the Camtrap DP package of the request, one for each sampling design, and
PACHA keeps the version number of a package for publication. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication import errors
from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="export_package",
    query=False,
    definitions=(
        Definition(
            "designs",
            ocl="DeploymentView.samplingDesignsOf(request.scope)",
            reads="views of BC4",
        ),
        Definition(
            "the_org",
            ocl="OrganisationView[organisation]",
            reads="view of BC2",
        ),
        Definition(
            "valid",
            ocl="Publication.validates_against_camtrap_dp(request)",
            reads=(
                "own service: the package of the request checked against Camtrap DP before it is "
                "written"
            ),
        ),
        Definition(
            "exact_found",
            ocl="Publication.scan_finds_exact_coordinate(request)",
            reads="own service: the scan of every file of the package for exact coordinates",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-11 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the coordinator role in force (UC-11 main.3).",
            ocl="PeopleView[coordinator].rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, deployment and earlier package that the request names exists (UC-11 "
                "main.1, UC-11 main.3, UC-11 V2.1)."
            ),
            ocl=(
                "request.scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "(request.earlier_package->isEmpty() or "
                "PackageView[request.earlier_package]->notEmpty())"
            ),
            param="request",
        ),
        Clause.precondition(
            "P4",
            (
                "The scope reaches the evidence level, the metadata are complete, and the data "
                "licence of a package for publication is CC0, CC BY 4.0 or CC BY-NC 4.0 (UC-11 E1, "
                "UC-11 E4, D-385)."
            ),
            ocl=(
                "ExportPreview.of(request).packages->notEmpty() and request.title <> '' and "
                "(request.purpose <> #Publication or request.data_licence = 'CC0' or "
                "request.data_licence = 'CC BY 4.0' or request.data_licence = 'CC BY-NC 4.0')"
            ),
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "A password is given when the package carries exact places or the files of media "
                "showing people, and the people files are chosen only for a package not for "
                "publication and only when the organisation allows them (UC-11 main.1, UC-11 E2, "
                "D-951, D-961, D-1005)."
            ),
            ocl=(
                "(request.exact_places or request.people_files) implies "
                "request.password->notEmpty() and (request.people_files implies (request.purpose = "
                "#Internal and the_org.includesPeopleMedia))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.PackageFailsValidation,
            "The package fails Camtrap DP validation (UC-11 E3, QA-7).",
            ocl="not valid IMPLIES raise PackageFailsValidation",
        ),
        Clause.exception(
            "X2",
            errors.ExactCoordinateFound,
            (
                "The scan finds an exact coordinate in a package that does not carry the exact "
                "places by her choice (UC-11 E8, QA-0)."
            ),
            ocl="not request.exact_places and exact_found IMPLIES raise ExactCoordinateFound",
        ),
        Clause.postcondition(
            "Q1",
            "One published package exists for each sampling design of the request.",
            ocl="designs->forAll(d | new_package.new_instance_of(PublishedPackage))",
            guard="request.purpose = #Publication",
        ),
        Clause.postcondition(
            "Q2",
            (
                "The package takes the version number she typed, or the next in order for the "
                "package she names: 1.0, then 1.1, 1.2 (UC-11 V2.2)."
            ),
            ocl=(
                "new_package^set_versionNumber(if request.version->isEmpty() then "
                "nextVersionOf(request.earlier_package, d) else request.version endif)"
            ),
            guard="request.purpose = #Publication",
        ),
        Clause.postcondition(
            "Q3",
            "The package holds the title she gave.",
            ocl="new_package^set_title(request.title)",
            guard="request.purpose = #Publication",
        ),
        Clause.postcondition(
            "Q4",
            "The package holds its design, one for each package.",
            ocl="new_package^set_samplingDesign(d)",
            guard="request.purpose = #Publication",
        ),
        Clause.postcondition(
            "Q5",
            "The package names the surveys of its design.",
            ocl="new_package^add_surveys(s)",
            guard="request.purpose = #Publication",
        ),
        Clause.postcondition(
            "Q6",
            "The package names the earlier package it is a new version of.",
            ocl="new_package^add_newVersionOf(PackageView[request.earlier_package])",
            guard="request.purpose = #Publication and request.earlier_package->notEmpty()",
        ),
        Clause.postcondition(
            "Q7",
            "The package names the observation fields it carries as observation tags.",
            ocl=(
                "ExportPreview.of(request).observation_tags->forAll(f | "
                "new_package^add_observationTags(f))"
            ),
            guard="request.purpose = #Publication",
        ),
        Clause.postcondition(
            "Q8",
            (
                "Every export carries a signed record of the rule version and the record files it "
                "used (D-587, TC-12)."
            ),
            ocl=(
                "new_release.new_instance_of(ReleaseRecord) and "
                "new_release^set_consensus_rule_version(ConsensusRuleView.version()) and "
                "new_release^set_record_files_read(RecordFileView.used())"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
