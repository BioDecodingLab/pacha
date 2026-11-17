"""The contract tests of get_calibration_schedule, an operation of Annotation.

The operation returns the schedule on which the Clock calibrates. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_calibration_schedule",
    query=True,
    definitions=(
        Definition(
            "the_organisation",
            ocl="PeopleView[coordinator].organisation",
            reads="BC2 view",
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
        Clause.result(
            "The result holds the fields that its definition gives: frequency, day, hour.",
            ocl=(
                "Tuple{frequency = if the_organisation.calibrationSchedule->isEmpty() then #Never "
                "else the_organisation.calibrationSchedule.frequency endif, day = "
                "the_organisation.calibrationSchedule.day, hour = "
                "the_organisation.calibrationSchedule.hour}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
