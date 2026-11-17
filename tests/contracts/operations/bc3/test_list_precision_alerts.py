"""The contract tests of list_precision_alerts, an operation of Models.

The operation lists the accepted categories whose precision range fell below the alert line after
the labels changed. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_precision_alerts",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-25 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: model, category, "
                "low_end_before, low_end_after."
            ),
            ocl=(
                "acceptances->select(a | a.decidedBy = expert or not "
                "PeopleView[a.decidedBy.id].rolesInForce->includes(#Expert))->collect(a | "
                "a.acceptedCategories->select(c | a.acceptedCategory[c].automated and "
                "a.alertLine(c))->collect(c | Tuple{model = a.model.id, category = c, "
                "low_end_before = a.acceptedCategory[c].precision.low, low_end_after = "
                "a.rescoredLowEnd(c)}))->flatten()"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
