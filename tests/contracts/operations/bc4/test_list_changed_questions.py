"""The contract tests of list_changed_questions, an operation of FieldRegister.

The operation lists the form questions that differ from the saved mapping: new, renamed or missing.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_changed_questions",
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
        Clause.result(
            "The result holds the fields that its definition gives: question, change.",
            ocl=(
                "questionsOf(formOrFile(register_file))->select(q | mappingFor(q) <> "
                "q.title)->collect(q | Tuple{question = q.title, change = changeOf(q)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
