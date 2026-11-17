"""The contract tests of list_date_conflicts, an operation of FieldRegister.

The operation lists the clashes between the given dates and the camera's other deployments. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_date_conflicts",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-13 pre, "
                "QA-5)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "The camera exists, and a deployment named exists (UC-13 E2.1).",
            ocl=(
                "cameras[dates.camera]->notEmpty() and (dates.deployment->notEmpty() implies "
                "deployments[dates.deployment]->notEmpty())"
            ),
            param="dates",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: kind, conflicting_deployment.",
            ocl="conflictsOf(dates)",
        ),
    ),
)

TestContract = CONTRACT.tests()
