"""The contract tests of get_effort_report, an operation of FieldRegister.

The operation returns the trap-nights of the scope and period, per deployment, per station and per
survey. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_effort_report",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-22 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "The survey and every deployment of the scope exist (UC-22 main.1).",
            ocl=(
                "(scope.survey->notEmpty() implies surveys[scope.survey]->notEmpty()) and "
                "scope.deployments->forAll(x | deployments[x]->notEmpty())"
            ),
            param="scope",
        ),
        Clause.precondition(
            "P3",
            (
                "The scope names a survey or at least one deployment; a scope in which no "
                "deployment counts a night inside the period is no error, and the query answers "
                "None (UC-22 E1, UC-22 main.1)."
            ),
            ocl="scope.survey->notEmpty() or scope.deployments->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: scope, period, "
                "evidence_level, deployments, stations, total, not_found_deployments, methods."
            ),
            ocl=(
                "let rows = scopeDeployments(scope)->collect(x | effortOf(x, period)) in if "
                "rows->forAll(r | r.nights = 0) then None else Tuple{scope = scope, period = "
                "period, evidence_level = evidence_level, deployments = rows, stations = "
                "stationEfforts(rows), total = totalOf(rows), not_found_deployments = "
                "notFound(scope), methods = methodsOf(evidence_level)} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
