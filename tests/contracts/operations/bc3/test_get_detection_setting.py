"""The contract tests of get_detection_setting, an operation of Models.

The operation returns the detection threshold of a detector, who set it and when. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="get_detection_setting",
    query=True,
    definitions=(
        Definition(
            "d",
            ocl="models[detector]",
            reads="own store",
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
            "A detector with this identifier exists (UC-26 E6.1).",
            ocl="models[detector]->notEmpty() and models[detector].oclIsKindOf(Detector)",
            param="detector",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: detector, "
                "detection_threshold, set_by, set_at."
            ),
            ocl=(
                "Tuple{detector = detector, detection_threshold = d.detectionThreshold, set_by = "
                "d.thresholdRecord().signedBy, set_at = d.thresholdRecord().madeAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
