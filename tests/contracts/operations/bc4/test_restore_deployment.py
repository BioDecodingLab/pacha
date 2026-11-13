"""The contract tests of restore_deployment, an operation of FieldRegister.

The coordinator restores a deleted deployment after she applies the fixes that PACHA proposed for
each conflict. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register import errors
from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=FieldRegister,
    operation="restore_deployment",
    query=False,
    definitions=(
        Definition(
            "a_dep",
            ocl="deployments[deployment]",
            reads="own store",
        ),
        Definition(
            "after",
            ocl=(
                "Tuple{start = a_dep.period.start, end = if fixes->notEmpty() and "
                "fixes.ended_at->notEmpty() then fixes.ended_at else a_dep.period.end endif}"
            ),
            reads="own store",
        ),
        Definition(
            "end_kind",
            ocl=(
                "if fixes.retrieval_result = #RetrievedWorking then #retrievedAndWorking else "
                "#retrievedAndFailed endif"
            ),
            reads="own store",
        ),
        Definition(
            "last_working",
            ocl="lastKnownWorking(a_dep)",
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
            "A deployment with this identifier exists and is deleted (UC-13 V10.1, UC-13 E13.2).",
            ocl=(
                "deployments[deployment]->notEmpty() and "
                "deployments[deployment].deletedAt->notEmpty()"
            ),
            param="deployment",
        ),
        Clause.exception(
            "X1",
            errors.RestoreConflictUnresolved,
            "A conflict recorded since the deletion remains after the fixes (UC-13 E13, D-674).",
            ocl=(
                "list_deployment_restore_conflicts(coordinator, deployment)->exists(c | "
                "c.proposed_fix->isEmpty() or not fixApplied(c, fixes)) IMPLIES raise "
                "RestoreConflictUnresolved"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "The deployment leaves the deleted list, in the state it had before the deletion, "
                "and its media count again (D-674, D-390)."
            ),
            ocl="a_dep^set_deletedAt(None)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The deployment ends on the date she gave when a conflict required it.",
            ocl="a_dep^set_period(after)",
            guard="the fixes give the deployment an end",
        ),
        Clause.postcondition(
            "Q3",
            (
                "The deployment takes the other code she accepted, when another deployment now "
                "uses its code."
            ),
            ocl="a_dep^set_code(fixes.new_readable_code)",
            guard="the fixes give another code",
        ),
        Clause.postcondition(
            "Q4",
            "A retrieval event exists for the end she gave.",
            ocl="new_event.new_instance_of(CameraEvent)",
            guard="the fixes give the deployment an end",
        ),
        Clause.postcondition(
            "Q5",
            "The end is the camera's retrieval event, with the result she gave.",
            ocl="new_event^set_kind(end_kind)",
            guard="the fixes give the deployment an end",
        ),
        Clause.postcondition(
            "Q6",
            "The event carries the date of the end.",
            ocl="new_event^set_date(fixes.ended_at.date)",
            guard="the fixes give the deployment an end",
        ),
        Clause.postcondition(
            "Q7",
            "The event belongs to the deployment's camera.",
            ocl="new_event^add_camera(a_dep.camera)",
            guard="the fixes give the deployment an end",
        ),
        Clause.postcondition(
            "Q8",
            "The event ends the restored deployment.",
            ocl="a_dep^add_endingEvent(new_event)",
            guard="the fixes give the deployment an end",
        ),
        Clause.postcondition(
            "Q9",
            "A period without work exists that the sampling effort leaves out (D-666).",
            ocl="new_period.new_instance_of(PeriodWithoutWork)",
            guard="the fixes give the deployment an end with the result retrieved and failed",
        ),
        Clause.postcondition(
            "Q10",
            "The period runs from the last moment the camera is known to have worked to the end.",
            ocl="new_period^set_period(Tuple{start = last_working, end = fixes.ended_at})",
            guard="the fixes give the deployment an end with the result retrieved and failed",
        ),
        Clause.postcondition(
            "Q11",
            "The period belongs to the deployment.",
            ocl="new_period^add_deployment(a_dep)",
            guard="the fixes give the deployment an end with the result retrieved and failed",
        ),
    ),
)

TestContract = CONTRACT.tests()
