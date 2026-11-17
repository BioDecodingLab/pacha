"""The contract tests of get_field_outcome, an operation of Annotation.

The operation returns the state of a field after an answer: Open or Final, the standing under the
rule and the answers still needed. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_field_outcome",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "her_answer",
            ocl=(
                "a_field.observations->select(o | o.oclIsKindOf(Answer) and o.classifiedBy.id = "
                "member)->any(true)"
            ),
            reads="own store, FieldOfASequence.observations, Person.observations",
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
                "V1.2, UC-16 E6.1, UC-18 main.2)."
            ),
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "She has saved her own answer on the field, because the earlier answers, the "
                "proposals and the conversation stay hidden until she answers (UC-16 V1.2, UC-16 "
                "V2.2, UC-16 V10.2, UC-16 E6.1, UC-18 main.2, UC-18 V3.2, UC-18 V5.1, UC-18 V6.1, "
                "UC-18 V8.2, UC-18 E2.1)."
            ),
            ocl="her_answer->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: field, answer, state, "
                "standing, answers_needed, in_review_queue, waits_for_another_expert, "
                "was_final_when_answered."
            ),
            ocl=(
                "Tuple{field = a_field.id, answer = her_answer.view(), state = a_field.state, "
                "standing = a_field.standing(), answers_needed = a_field.answersNeeded(), "
                "in_review_queue = a_field.queueEntries->exists(e | e.waiting), "
                "waits_for_another_expert = a_field.needsAnotherExpert, was_final_when_answered = "
                "a_field.finalWithAnswersArrivedBefore(her_answer)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
