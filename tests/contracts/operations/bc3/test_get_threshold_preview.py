"""The contract tests of get_threshold_preview, an operation of Models.

The operation returns how many sequences nobody has answered would move between nothing found and a
detection at the new threshold, on the detector's stored results. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models import errors
from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_threshold_preview",
    query=True,
    definitions=(
        Definition(
            "d",
            ocl="models[detector]",
            reads="own store",
        ),
        Definition(
            "unanswered",
            ocl="SequenceView.unanswered()",
            reads="views of BC1 and BC5",
        ),
    ),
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
            "A detector with this identifier exists (UC-26 V3.1, UC-26 E7).",
            ocl="models[detector]->notEmpty() and models[detector].oclIsKindOf(Detector)",
            param="detector",
        ),
        Clause.exception(
            "X1",
            errors.ThresholdOutOfRange,
            (
                "The threshold lies below the lowest score the stored results keep, or above 1 "
                "(UC-26 E7)."
            ),
            ocl=(
                "detection_threshold < lowestStoredScore(detector) or detection_threshold > 1 "
                "IMPLIES raise ThresholdOutOfRange"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: detector, "
                "detection_threshold, moving_to_detection, moving_to_nothing_found, "
                "sequences_with_stored_result."
            ),
            ocl=(
                "Tuple{detector = detector, detection_threshold = detection_threshold, "
                "moving_to_detection = unanswered->select(s | s.boxesAt(detector, "
                "detection_threshold)->notEmpty() and s.boxesAt(detector, "
                "d.detectionThreshold)->isEmpty())->size(), moving_to_nothing_found = "
                "unanswered->select(s | s.boxesAt(detector, detection_threshold)->isEmpty() and "
                "s.boxesAt(detector, d.detectionThreshold)->notEmpty())->size(), "
                "sequences_with_stored_result = storedResults(detector)->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
