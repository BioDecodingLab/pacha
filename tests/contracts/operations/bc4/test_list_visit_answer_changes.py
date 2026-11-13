"""The contract tests of list_visit_answer_changes, an operation of FieldRegister.

The operation lists the visits whose Epicollect answers changed since the last import, answer by
answer. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_visit_answer_changes",
    query=True,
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
            "Every survey of the request exists, and a time zone is given (UC-13 V14.1).",
            ocl=(
                "request.surveys->forAll(s | surveys[s]->notEmpty()) and "
                "request.utc_offset->notEmpty()"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: visit, question, "
                "held_answer, epicollect_answer, coordinator_answer."
            ),
            ocl=(
                "changedAnswers(readEntries(request))->collect(a | Tuple{visit = a.visit.id, "
                "question = a.question, held_answer = a.held_answer, epicollect_answer = "
                "a.epicollect_answer, coordinator_answer = a.coordinator_answer})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
