"""The contract tests of get_escalation_outcome, an operation of Annotation.

The operation returns who holds the escalation of the fields and what each field waits for. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_escalation_outcome",
    query=True,
    definitions=(
        Definition(
            "latest",
            ocl=(
                "assignments->select(a | a.oclIsKindOf(Escalation) and a.assignedBy.id = member "
                "and a.escalatedFields->exists(f | "
                "fields_of_a_sequence->includes(f.id)))->sortedBy(a | a.issuedAt)->last()"
            ),
            reads="own store, Assignment.assignedBy, Escalation.escalatedFields",
        ),
        Definition(
            "fs",
            ocl="fields_of_a_sequence->collect(i | fields[i])",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-19 main.2, UC-16 V13.2).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "Every field named exists in Annotation's store (UC-19 main.2, UC-19 V1.2, UC-19 "
                "V2.2, UC-19 V4.2, UC-16 V13.2, UC-19 E8)."
            ),
            ocl="fs->forAll(f | f->notEmpty())",
            param="fields_of_a_sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: assignment, holder, "
                "escalated, refused, escalated_count."
            ),
            ocl=(
                "Tuple{assignment = latest.id, holder = if latest->isEmpty() then None else "
                "PeopleView[latest.holder.id].displayName endif, escalated = fs->reject(f | "
                "f.heldBy(member))->collect(f | f.escalatedField()), refused = fs->select(f | "
                "f.heldBy(member))->collect(f | Tuple{field = f.id, reason = "
                "f.refusalFor(latest.holder.id)}), escalated_count = fs->reject(f | "
                "f.heldBy(member))->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
