"""The contract tests of list_registration_outcomes, an operation of FieldRegister.

The operation lists what happened to each identifier of a table registration: created, refused,
proposed for restore or left out. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_registration_outcomes",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-12 pre, "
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
            "Each identifier is one of the rows she gave to create_cameras (UC-12 V3.2).",
            ocl="identifiers->forAll(i | i->notEmpty())",
            param="identifiers",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: identifier, outcome, holder.",
            ocl=(
                "identifiers->collect(i | Tuple{identifier = i, outcome = outcomeOf(i), holder = "
                "holderSummary(i)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
