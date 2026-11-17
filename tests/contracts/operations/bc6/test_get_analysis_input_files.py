"""The contract tests of get_analysis_input_files, an operation of Publication.

The operation returns the analysis input files of the request. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Publication,
    operation="get_analysis_input_files",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-11 pre).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The actor holds the coordinator role in force (UC-11 V3.1).",
            ocl="PeopleView[coordinator].rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey and deployment that the request names exists, and a species is given "
                "for detection and capture histories (UC-11 V3.1)."
            ),
            ocl=(
                "request.scope.surveys->forAll(s | SurveyView[s]->notEmpty()) and "
                "request.scope.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "((request.kind = #DetectionHistories or request.kind = "
                "#CaptureHistoriesWithCameraFile) implies request.species->notEmpty())"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: name, kind, "
                "evidence_level, script."
            ),
            ocl=(
                "AnalysisInputKind.filesFor(request)->collect(f | Tuple{name = f.name, kind = "
                "f.kind, evidence_level = request.evidence_level, script = f.rScript})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
