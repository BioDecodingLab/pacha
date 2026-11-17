"""The contract tests of list_export_problems, an operation of Publication.

The operation lists the problems that stop the export, each with its cause. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.publication.service import Publication
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Publication,
    operation="list_export_problems",
    query=True,
    definitions=(
        Definition(
            "problems",
            ocl=(
                "Publication.check_metadata(request)->union(Publication.last_run_problems(request))"
            ),
            reads=(
                "own service: the metadata rules of UC-11 E4 and D-385, and the result of the last "
                "validation and scan that export_package ran on this computer"
            ),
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
            "The actor holds the coordinator role in force (UC-11 E3.1).",
            ocl="PeopleView[coordinator].rolesInForce->includes(#coordinator)",
            param=None,
        ),
        Clause.precondition(
            "P3",
            (
                "Every survey, deployment and earlier package that the request names exists (UC-11 "
                "E3.1, UC-11 E4.1, UC-11 E6.1, UC-11 E7.1, UC-11 E8.1)."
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
                "The metadata check of step 2, or the last export attempt of this request, found a "
                "problem (UC-11 E3, UC-11 E4, UC-11 E8)."
            ),
            ocl="problems->notEmpty()",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: kind, file, field, message.",
            ocl=(
                "problems->collect(p | Tuple{kind = p.kind, file = p.file, field = p.field, "
                "message = p.message})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
