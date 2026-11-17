"""The contract tests of give_back_field, an operation of Annotation.

The operation returns a field escalated to the specialist to the review queue, with her reason, and
counts no vote of hers on it. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="give_back_field",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "her_escalation",
            ocl=(
                "assignments[specialist]->select(a | a.oclIsKindOf(Escalation) and "
                "a.escalatedFields->includes(a_field) and (a.state = #Issued or a.state = "
                "#BeingWorked))->any(true)"
            ),
            reads="own store, Assignment.holder, Escalation.escalatedFields",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[specialist]",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-19 E8.1).",
            ocl="PeopleView[specialist]->notEmpty()",
            param="specialist",
        ),
        Clause.precondition(
            "P2",
            "A field of a sequence with this identifier exists in Annotation's store (UC-19 E8.1).",
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            "She holds the specialist role (UC-19 E8.1, UC-19 QA-5).",
            ocl="a_person.rolesInForce->includes(#specialist)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.FieldNoLongerHeld,
            (
                "The escalation no longer holds the field for her: it was closed, the time limit "
                "passed, or the field became Final or stopped being doubtful (UC-19 E5, UC-19 E7, "
                "UC-19 E10)."
            ),
            ocl="her_escalation->isEmpty() IMPLIES raise FieldNoLongerHeld",
        ),
        Clause.postcondition(
            "Q1",
            "A new give-back exists.",
            ocl="new_giveback.new_instance_of(GiveBack)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The give-back returns a field of her escalation.",
            ocl="new_giveback^add_escalation(her_escalation)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The give-back returns that field.",
            ocl="new_giveback^add_field(a_field)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The give-back records when she gave the field back.",
            ocl="new_giveback^set_givenBackAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The give-back keeps her reason, which the expert who escalated reads.",
            ocl="new_giveback^set_reason(reason)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
