"""The contract tests of escalate_fields, an operation of Annotation.

The operation hands the fields she doubts to the expert or specialist she names, or to nobody, and
keeps her doubt in each field's conversation. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="escalate_fields",
    query=False,
    definitions=(
        Definition(
            "fs",
            ocl="fields_of_a_sequence->collect(i | fields[i])",
            reads="own store",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[member]",
            reads="BC2 view",
        ),
        Definition(
            "mine",
            ocl="fs->select(f | f.heldBy(member))",
            reads="own store, ReviewBatch.fields, Escalation.escalatedFields",
        ),
        Definition(
            "receivable",
            ocl="mine->select(f | holder->isEmpty() or f.refusalFor(holder)->isEmpty())",
            reads="own store, BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-19 pre, UC-16 V13.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "Every field named exists in Annotation's store (UC-19 main.1, UC-19 V2.1, UC-16 "
                "V13.1)."
            ),
            ocl="fs->forAll(f | f->notEmpty())",
            param="fields_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            "When a person is named, she exists in the organisation (UC-19 main.1, UC-19 V1.1).",
            ocl="holder->isEmpty() or PeopleView[holder]->notEmpty()",
            param="holder",
        ),
        Clause.precondition(
            "P4",
            (
                "She holds the expert role, because a specialist answers what she receives or "
                "gives it back but never escalates (UC-19 QA-5, UC-16 V13.1, UC-48 V4)."
            ),
            ocl="a_person.rolesInForce->includes(#expert)",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "When the person named is the one who escalated a field to her, she has seen the "
                "warning and its history and confirmed (UC-19 E3)."
            ),
            ocl="mine->forAll(f | f.escalatedBy(member) = holder implies f.senderWarned())",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.RecipientCannotReceive,
            (
                "A person is named, and she cannot receive any of the fields (UC-19 E1, UC-19 E2, "
                "UC-19 E6)."
            ),
            ocl=(
                "holder->notEmpty() and fs->forAll(f | f.refusalFor(holder)->notEmpty()) IMPLIES "
                "raise RecipientCannotReceive"
            ),
        ),
        Clause.exception(
            "X2",
            errors.FieldNoLongerHeld,
            "She holds none of the fields (UC-19 E4).",
            ocl="fs->forAll(f | not f.heldBy(member)) IMPLIES raise FieldNoLongerHeld",
        ),
        Clause.postcondition(
            "Q1",
            "One new escalation exists over every field handed on, in the state Issued.",
            ocl="new_escalation.new_instance_of(Escalation)",
            guard="holder is named",
        ),
        Clause.postcondition(
            "Q2",
            "The person named works the escalation.",
            ocl="new_escalation^add_holder(holder)",
            guard="holder is named",
        ),
        Clause.postcondition(
            "Q3",
            "She issued it.",
            ocl="new_escalation^add_assignedBy(member)",
            guard="holder is named",
        ),
        Clause.postcondition(
            "Q4",
            "The escalation records when it was issued.",
            ocl="new_escalation^set_issuedAt(TrustedClock.now())",
            guard="holder is named",
        ),
        Clause.postcondition(
            "Q5",
            "The escalation holds the field.",
            ocl="new_escalation^add_escalatedFields(f)",
            guard="holder is named, for each field in receivable",
        ),
        Clause.postcondition(
            "Q6",
            (
                "A specialist's escalation carries the time limit her role grant gives for "
                "escalations (RoleGrant.escalationDays)."
            ),
            ocl="new_escalation^set_timeLimit(TimeLimitView[holder].escalationDays)",
            guard="the person named is a specialist",
        ),
        Clause.postcondition(
            "Q7",
            "A new message exists in the conversation of each field handed on.",
            ocl="new_doubt.new_instance_of(Message)",
            guard="for each field in receivable",
        ),
        Clause.postcondition(
            "Q8",
            "The message belongs to that field.",
            ocl="new_doubt^add_fieldOfASequence(f)",
            guard="for each field in receivable",
        ),
        Clause.postcondition(
            "Q9",
            "She wrote it.",
            ocl="new_doubt^add_author(member)",
            guard="for each field in receivable",
        ),
        Clause.postcondition(
            "Q10",
            "The message records when it was written.",
            ocl="new_doubt^set_writtenAt(TrustedClock.now())",
            guard="for each field in receivable",
        ),
        Clause.postcondition(
            "Q11",
            "The message records the role she holds.",
            ocl="new_doubt^set_authorRole(#expert)",
            guard="for each field in receivable",
        ),
        Clause.postcondition(
            "Q12",
            "The message keeps her doubt in her words.",
            ocl="new_doubt^set_text(doubt.text)",
            guard="doubt.text is given",
        ),
        Clause.postcondition(
            "Q13",
            "The message is the doubt of this escalation.",
            ocl="new_doubt^add_escalation(new_escalation)",
            guard="holder is named",
        ),
        Clause.postcondition(
            "Q14",
            "The review batch stops holding the field, so it leaves her batch.",
            ocl=(
                "her_held^set_period(Interval{start = her_held.period.start, end = "
                "TrustedClock.now()})"
            ),
            guard="for each field in receivable that she holds in a review batch",
        ),
    ),
)

TestContract = CONTRACT.tests()
