"""The contract tests of prepare_calibration, an operation of Annotation.

The Clock reaches the scheduled time and PACHA prepares a calibration for the coordinators; it saves
no values. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="prepare_calibration",
    query=False,
    definitions=(
        Definition(
            "coordinators",
            ocl="PeopleView.withRole(#Coordinator)",
            reads="BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "An organisation with this identifier exists (UC-47 V1.1).",
            ocl="OrganisationView[organisation]->notEmpty()",
            param="organisation",
        ),
        Clause.precondition(
            "P2",
            "The organisation has a calibration schedule, so its Clock is on (UC-47 V1.1, D-712).",
            ocl="OrganisationView[organisation].calibrationClockOn",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "Every coordinator is told that a calibration awaits, with no values. The Desktop "
                "shell keeps the notice, which the conceptual model leaves out (Object-Oriented "
                "Analysis and Design for Information Systems, §12.6.11, p. 240)."
            ),
            ocl="coordinators->forAll(c | c^notified(#CalibrationAwaits))",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
