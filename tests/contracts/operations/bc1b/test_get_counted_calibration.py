"""The contract tests of get_counted_calibration, an operation of Annotation.

The operation returns the calibration that the consensus rule counts now, with who saved it and
when. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_counted_calibration",
    query=True,
    definitions=(
        Definition(
            "counted",
            ocl="calibrations->any(c | c.replacement->isEmpty())",
            reads="own store",
        ),
    ),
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
        Clause.precondition(
            "P2",
            "A calibration is counted (UC-47 E2, UC-47 E6).",
            ocl="calibrations->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: calibration, saved_by, "
                "saved_at, counted."
            ),
            ocl=(
                "Tuple{calibration = counted.id, saved_by = counted.acceptedBy.displayName, "
                "saved_at = counted.arrivedAt, counted = true}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
