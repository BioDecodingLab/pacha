"""The contract tests of set_detection_threshold, an operation of Models.

The expert sets the detection threshold of a detector, after the preview of how many sequences would
move. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="set_detection_threshold",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-26 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A detector with this identifier exists (UC-26 V3.3).",
            ocl="models[detector]->notEmpty() and models[detector].oclIsKindOf(Detector)",
            param="detector",
        ),
        Clause.precondition(
            "P3",
            (
                "The threshold lies between the lowest score the stored results keep and 1 (UC-26 "
                "E7, UC-26 V3.1)."
            ),
            ocl="detection_threshold >= lowestStoredScore(detector) and detection_threshold <= 1",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.DetectionThresholdChanged,
            "Another expert set the detector's threshold meanwhile (UC-26 E6, CE-5, D-832, D-841).",
            ocl=(
                "models[detector].detectionThreshold <> thresholdWhenShown(detector) IMPLIES raise "
                "DetectionThresholdChanged"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "The detector's threshold is the one she confirmed.",
            ocl="models[detector]^set_detectionThreshold(detection_threshold)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
