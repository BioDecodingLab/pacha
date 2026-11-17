"""The contract tests of list_review_assignments, an operation of Annotation.

The operation lists the review and escalation assignments that the specialist holds. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_review_assignments",
    query=True,
    definitions=(
        Definition(
            "open_ones",
            ocl=(
                "assignments[specialist]->select(a | (a.state = #Issued or a.state = #BeingWorked) "
                "and (a.kind = #escalation or a.batch.oclIsKindOf(ReviewBatch)))"
            ),
            reads="own store, Assignment.holder",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-16 V9.1).",
            ocl="PeopleView[specialist]->notEmpty()",
            param="specialist",
        ),
        Clause.precondition(
            "P2",
            "The person holds the specialist role (UC-16 V9).",
            ocl="PeopleView[specialist].rolesInForce->includes(#specialist)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, batch, field, "
                "time_limit, assigned_by."
            ),
            ocl=(
                "open_ones->collect(a | Tuple{assignment = a.id, batch = a.batchId(), field = "
                "a.firstFieldId(), time_limit = a.timeLimitDate(), assigned_by = "
                "PeopleView[a.assignedBy.id].displayName})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
