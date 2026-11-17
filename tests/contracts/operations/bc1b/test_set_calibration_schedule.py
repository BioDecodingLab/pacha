"""The contract tests of set_calibration_schedule, an operation of Annotation.

A coordinator sets when the Clock calibrates: never, every week or every month, with the day and the
hour. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="set_calibration_schedule",
    query=False,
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
        Clause.precondition(
            "P2",
            "The schedule gives the day and the hour unless it says never (UC-47 V4.1, D-712).",
            ocl=(
                "schedule.frequency <> #Never implies (schedule.day->notEmpty() and "
                "schedule.hour->notEmpty())"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The organisation keeps the schedule; it keeps none when the Clock is off.",
            ocl=(
                "the_organisation^set_calibrationSchedule(if schedule.frequency = #Never then None "
                "else schedule endif)"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
