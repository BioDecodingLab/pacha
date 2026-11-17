"""The contract tests of list_calibrations, an operation of Annotation.

The operation lists the calibrations of the organisation, with who saved each and whether it counts.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Annotation,
    operation="list_calibrations",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (UC-47 pre).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->exists(r | r = #Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: calibration, saved_by, "
                "saved_at, counted."
            ),
            ocl=(
                "calibrations->collect(c | Tuple{calibration = c.id, saved_by = "
                "c.acceptedBy.displayName, saved_at = c.arrivedAt, counted = c.isCounted()})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
