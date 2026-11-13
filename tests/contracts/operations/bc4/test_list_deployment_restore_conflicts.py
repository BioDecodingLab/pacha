"""The contract tests of list_deployment_restore_conflicts, an operation of FieldRegister.

The operation lists what stops a deleted deployment from coming back, each with a proposed fix. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_deployment_restore_conflicts",
    query=True,
    definitions=(
        Definition(
            "a",
            ocl="deployments[deployment]",
            reads="own store",
        ),
    ),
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
            "A deployment with this identifier exists and is deleted (UC-13 E13.1).",
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->notEmpty()"
            ),
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: kind, camera_status, "
                "conflicting_deployment, proposed_fix."
            ),
            ocl=(
                "restoreConflicts(a)->collect(c | Tuple{kind = c.kind, camera_status = "
                "c.cameraStatus, conflicting_deployment = c.deployment, proposed_fix = "
                "c.proposed_fix})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
