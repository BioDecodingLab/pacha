"""The contract tests of list_deployment_rebuilds, an operation of FieldRegister.

The operation lists the deployments that the visit changes would rebuild, each before and after. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.field_register.service import FieldRegister
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=FieldRegister,
    operation="list_deployment_rebuilds",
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
            (
                "Every visit that a choice, a deletion or a card move names exists (UC-13 V14.2, "
                "UC-13 V16.2)."
            ),
            ocl=(
                "visit_changes.answer_choices->forAll(c | visits[c.visit]->notEmpty()) and "
                "visit_changes.visit_deletions->forAll(x | visits[x.visit]->notEmpty() and "
                "(x.move_card_to->notEmpty() implies visits[x.move_card_to]->notEmpty()))"
            ),
            param="visit_changes",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployment, before, after, "
                "doubts."
            ),
            ocl=(
                "affectedDeployments(visit_changes)->collect(x | Tuple{deployment = x.id, before = "
                "snapshotOf(x), after = snapshotAfter(x, visit_changes), doubts = doubtsAfter(x, "
                "visit_changes)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
