"""The contract tests of undo_deployment_restore, an operation of FieldRegister.

The coordinator undoes the restore of a deployment and its fixes in one act, until something
recorded since depends on them. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="undo_deployment_restore",
    query=False,
    definitions=(
        Definition(
            "a_dep",
            ocl="deployments[deployment]",
            reads="own store",
        ),
        Definition(
            "beforeRestore",
            ocl="the deployment's record that the restore superseded",
            reads="own store",
        ),
        Definition(
            "restore_event",
            ocl="the retrieval event that the restore created for the end it gave",
            reads="own store",
        ),
        Definition(
            "restore_period",
            ocl="the period without work that the restore added with a failed retrieval",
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
                "A deployment with this identifier exists and is not deleted (UC-13 V10.undo.3, "
                "UC-13 E13.undo.3)."
            ),
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->isEmpty()"
            ),
            param="deployment",
        ),
        Clause.precondition(
            "P3",
            (
                "The deployment was restored, and no undo has reversed that restore (UC-13 "
                "V10.undo.1, UC-13 E13.undo.1)."
            ),
            ocl="restoreStands(a_dep)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.RestoreUndoBlocked,
            (
                "A record made after the restore depends on it (UC-13 V10.undo.2, UC-13 "
                "E13.undo.2, D-674, D-711)."
            ),
            ocl="restoreHasDependents(a_dep) IMPLIES raise RestoreUndoBlocked",
        ),
        Clause.postcondition(
            "Q1",
            "The deployment is deleted again, with the time of its first deletion.",
            ocl="a_dep^set_deletedAt(beforeRestore.deletedAt)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The deployment takes back the end it had before the fixes.",
            ocl="a_dep^set_period(beforeRestore.period)",
            guard="the restore gave it an end",
        ),
        Clause.postcondition(
            "Q3",
            "The deployment takes back the code it had before the fixes.",
            ocl="a_dep^set_code(beforeRestore.code)",
            guard="the restore changed its code",
        ),
        Clause.postcondition(
            "Q4",
            "The deployment loses the ending event that the restore gave it.",
            ocl="a_dep^remove_endingEvent()",
            guard="the restore gave it an end",
        ),
        Clause.postcondition(
            "Q5",
            (
                "A correcting event undoes the retrieval that the restore recorded, and both stay "
                "in the camera's history (D-612)."
            ),
            ocl="new_correction.new_instance_of(CameraEvent)",
            guard="the restore gave it an end",
        ),
        Clause.postcondition(
            "Q6",
            "The new event is a correction.",
            ocl="new_correction^set_kind(#correction)",
            guard="the restore gave it an end",
        ),
        Clause.postcondition(
            "Q7",
            "The correction is dated today by PACHA's clock.",
            ocl="new_correction^set_date(TrustedClock.now().date)",
            guard="the restore gave it an end",
        ),
        Clause.postcondition(
            "Q8",
            "The correction belongs to the deployment's camera.",
            ocl="new_correction^add_camera(a_dep.camera)",
            guard="the restore gave it an end",
        ),
        Clause.postcondition(
            "Q9",
            "The correction undoes the retrieval that the restore recorded.",
            ocl="new_correction^add_corrected(restore_event)",
            guard="the restore gave it an end",
        ),
        Clause.postcondition(
            "Q10",
            (
                "The period without work that the restore added is removed, and its nights return "
                "to the effort."
            ),
            ocl="restore_period^destroy()",
            guard="the restore gave it an end with the result retrieved and failed",
        ),
    ),
)

TestContract = CONTRACT.tests()
