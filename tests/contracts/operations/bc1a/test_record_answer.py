"""The contract tests of record_answer, an operation of Annotation.

The operation saves the expert's or specialist's answer on one field of a sequence as one more
Current answer, counted at her weight. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="record_answer",
    query=False,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "a_person",
            ocl="PeopleView[member]",
            reads="BC2 view",
        ),
        Definition(
            "her_hold",
            ocl="assignments[member]->select(a | a.holds(a_field))",
            reads="own store, Assignment.holder, ReviewBatch.fields, Escalation.escalatedFields",
        ),
        Definition(
            "her_open",
            ocl="her_hold->select(a | a.state = #Issued or a.state = #BeingWorked)->any(true)",
            reads="own store, Assignment.holder",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-16 pre, UC-18 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A field of a sequence with this identifier exists in Annotation's store (UC-16 "
                "main.1, UC-16 main.3, UC-18 main.1)."
            ),
            ocl="a_field->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "Every track, box, value and rank that the answer names exists, and every named "
                "track belongs to the field's sequence (UC-16 main.3, UC-16 V1.1, UC-18 main.1)."
            ),
            ocl=(
                "answer.tracks->forAll(t | t.track->isEmpty() or a_field.sequence.tracks->exists(k "
                "| k.id = t.track))"
            ),
            param="answer",
        ),
        Clause.precondition(
            "P4",
            (
                "The field is Final, or it waits in the review queue, or she holds it in a review "
                "batch or by escalation (UC-18 E1, UC-16 E6, UC-16 pre)."
            ),
            ocl=(
                "a_field.state = #Final or a_field.queueEntries->exists(e | e.waiting) or "
                "her_hold->notEmpty()"
            ),
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "The answer breaks no consistency rule at error level; a rule at warning level "
                "only asks for a second look (UC-16 E5, UC-18 E3, D-305)."
            ),
            ocl="ruleViolations(member, a_field, answer)->forAll(v | v.severity <> #Error)",
            param=None,
        ),
        Clause.exception(
            "X2",
            errors.AnswererLostRole,
            (
                "The person holds neither the expert nor the specialist role, or holds only the "
                "specialist role and the field is Final, or her access ended (UC-16 E7, UC-18 E6, "
                "UC-36, UC-16 V9)."
            ),
            ocl=(
                "a_person.status = #Inactive or not (a_person.rolesInForce->includes(#expert) or "
                "(a_person.rolesInForce->includes(#specialist) and a_field.state <> #Final)) "
                "IMPLIES raise AnswererLostRole"
            ),
        ),
        Clause.exception(
            "X3",
            errors.AssignmentNoLongerOpen,
            (
                "The review assignment that held the field was closed as Reassigned, Handed back "
                "or Cancelled, and no other open assignment of hers holds it (UC-16 E8, UC-07 V1, "
                "UC-07 V2, UC-05 V4, UC-19 E5)."
            ),
            ocl=(
                "her_hold->exists(a | a.state = #Reassigned or a.state = #HandedBack or a.state = "
                "#Cancelled) and not her_hold->exists(a | a.state = #Issued or a.state = "
                "#BeingWorked) IMPLIES raise AssignmentNoLongerOpen"
            ),
        ),
        Clause.exception(
            "X4",
            errors.AnswerLocked,
            (
                "She already answered this field and saw the earlier answers, so her answer is "
                "locked (UC-18 E5, UC-16 V12)."
            ),
            ocl=(
                "a_field.observations->exists(o | o.oclIsKindOf(Answer) and o.classifiedBy.id = "
                "member and o.locked) IMPLIES raise AnswerLocked"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new answer exists.",
            ocl="new_answer.new_instance_of(Answer)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "She is the person who classified.",
            ocl="new_answer^add_classifiedBy(member)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "The answer is for that field of the sequence, for that animal when the field is "
                "answered per animal."
            ),
            ocl="new_answer^add_fieldOfASequence(a_field)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The answer records when it was made.",
            ocl="new_answer^set_classificationTimestamp(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The answer is not visible or unknown, not a value.",
            ocl="new_answer^set_answerKind(answer.kind)",
            guard="answer.kind is not value",
        ),
        Clause.postcondition(
            "Q6",
            "The answer names the value she chose, at the rank she named.",
            ocl="new_answer^add_values(a_value)",
            guard="answer.kind is value and the field is a list field",
        ),
        Clause.postcondition(
            "Q7",
            "A number field answer gives its number, such as a count of 2.",
            ocl="new_answer^set_numberValue(answer.count)",
            guard="the field is a number field and answer.kind is value",
        ),
        Clause.postcondition(
            "Q8",
            "The answer keeps her comment.",
            ocl="new_answer^set_comment(answer.comment)",
            guard="answer.comment is given",
        ),
        Clause.postcondition(
            "Q9",
            "A new box exists for each box she fixed or drew.",
            ocl="new_box.new_instance_of(BoundingBox)",
            guard="for each box of answer.tracks (UC-16 V1.1)",
        ),
        Clause.postcondition(
            "Q10",
            "The box belongs to her answer; the annotators' boxes stay as they were (D-241).",
            ocl="new_box^add_observation(new_answer)",
            guard="for each such box",
        ),
        Clause.postcondition(
            "Q11",
            "The box lies on one medium, kept as an identifier of the Media module.",
            ocl="new_box^add_medium(b.medium)",
            guard="for each such box",
        ),
        Clause.postcondition(
            "Q12",
            "The box keeps its rectangle.",
            ocl="new_box^set_box(b.box)",
            guard="for each such box",
        ),
        Clause.postcondition(
            "Q13",
            "The box says whether she placed it or filled it.",
            ocl="new_box^set_kind(b.kind)",
            guard="for each such box",
        ),
        Clause.postcondition(
            "Q14",
            "A new not-public mark exists for each medium that holds a person or a vehicle.",
            ocl="new_mark.new_instance_of(NotPublicMark)",
            guard="the answer names a person or a vehicle track (UC-16 V8.2, UC-18 V7)",
        ),
        Clause.postcondition(
            "Q15",
            "The mark is on that medium.",
            ocl="new_mark^add_medium(a_medium)",
            guard="for each such medium",
        ),
        Clause.postcondition(
            "Q16",
            "Her answer set the mark, and it overrides a coordinator's earlier lift (D-966).",
            ocl="new_mark^add_setBy(new_answer)",
            guard="for each such medium",
        ),
        Clause.postcondition(
            "Q17",
            (
                "The answer names the assignment it came through; only a correction of a Final "
                "field comes through none (I-19)."
            ),
            ocl="new_answer^add_assignment(her_open)",
            guard="she holds the field through an open assignment",
        ),
        Clause.postcondition(
            "Q18",
            "The assignment records when she first worked it.",
            ocl="her_open^set_openedAt(TrustedClock.now())",
            guard="her_open.openedAt is empty",
        ),
    ),
)

TestContract = CONTRACT.tests()
