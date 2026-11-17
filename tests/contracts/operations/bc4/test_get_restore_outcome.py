"""The contract tests of get_restore_outcome, an operation of FieldRegister.

The operation returns what the restoring of a deployment did: the deployment, whether the restore
can be undone, what the undo would change, and what blocks it. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="get_restore_outcome",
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
            (
                "A deployment with this identifier exists and is not deleted (UC-13 V10.2, UC-13 "
                "E13.3)."
            ),
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, "
                "undo_available, undo_changes, undo_blocked_by."
            ),
            ocl=(
                "Tuple{deployment = detailOf(a), undo_available = not restoreHasDependents(a), "
                "undo_changes = undoChanges(a), undo_blocked_by = blockers(a)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
