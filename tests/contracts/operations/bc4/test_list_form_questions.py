"""The contract tests of list_form_questions, an operation of FieldRegister.

The operation lists the questions of the connected Epicollect form. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_form_questions",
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
            "The organisation has an Epicollect connection (UC-13 V8.2).",
            ocl="connectionExists(OrganisationView.current)",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: position, title.",
            ocl="formQuestions()->collect(q | Tuple{position = q.position, title = q.title})",
        ),
    ),
)

TestContract = CONTRACT.tests()
