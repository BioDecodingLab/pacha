"""The contract tests of list_escalation_history, an operation of Annotation.

The operation lists the earlier escalations of the field with who raised and who held each. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_escalation_history",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-19 E3.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A field of a sequence with this identifier exists in Annotation's store (UC-19 E3.1).",
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assigned_by, holder, "
                "escalated_at, doubt."
            ),
            ocl=(
                "a_field.escalations->sortedBy(e | e.issuedAt)->collect(e | Tuple{assigned_by = "
                "PeopleView[e.assignedBy.id].displayName, holder = "
                "PeopleView[e.holder.id].displayName, escalated_at = e.issuedAt, doubt = "
                "Tuple{reason = None, text = e.doubtOf(a_field).text}})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
