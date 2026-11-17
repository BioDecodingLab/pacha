"""The contract tests of list_person_answers, an operation of Annotation.

The operation lists a person's answers beside the answers of the others on the same fields, those
that differ first. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_person_answers",
    query=True,
    definitions=(
        Definition(
            "hers",
            ocl=(
                "answers[person]->select(a | assignment->isEmpty() or a.assignment.id = "
                "assignment)->select(a | a.fieldOfASequence.readableBy(coordinator))"
            ),
            reads="own store, Person.observations, Assignment.answers",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-52 V8.1, UC-07 V1.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A person with this identifier exists in the organisation (UC-52 V8.1, UC-07 V1.1, "
                "UC-07 V2.1, UC-07 V5.1)."
            ),
            ocl="PeopleView[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P3",
            (
                "When an assignment is given, it exists in Annotation's store and the person holds "
                "it (UC-52 V8.1, UC-07 V1.1)."
            ),
            ocl=(
                "assignment->isEmpty() or (assignments[assignment]->notEmpty() and "
                "assignments[assignment].holder.id = person)"
            ),
            param="assignment",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: answer, sequence_field, "
                "answer_value, leading_answer, final_value, differs."
            ),
            ocl=(
                "hers->sortedBy(a | if a.differsFromLeading() then 0 else 1 endif)->collect(a | "
                "Tuple{answer = a.id, sequence_field = a.fieldOfASequence.id, answer_value = "
                "a.valueName(), leading_answer = a.fieldOfASequence.leadingValueName(), "
                "final_value = a.fieldOfASequence.finalValueName(), differs = "
                "a.differsFromLeading()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
