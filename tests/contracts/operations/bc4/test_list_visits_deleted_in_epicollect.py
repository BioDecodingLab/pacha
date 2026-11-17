"""The contract tests of list_visits_deleted_in_epicollect, an operation of FieldRegister.

The operation lists the visits whose Epicollect entries no longer exist, each with a suggestion to
delete or keep it. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_visits_deleted_in_epicollect",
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
            (
                "The result holds the fields that its definition gives: visit, suggestion, reason, "
                "repeating_visit, card_to_move."
            ),
            ocl=(
                "Visit.allInstances()->select(v | v.entry->notEmpty() and not "
                "v.entry.noLongerInEpicollect and not "
                "epicollectHas(v.entry.identifier))->collect(v | suggestionFor(v))"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
