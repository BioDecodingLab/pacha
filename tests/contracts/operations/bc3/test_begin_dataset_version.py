"""The contract tests of begin_dataset_version, an operation of Models.

The person begins a version that extends an older one, for a retraining request when one is given;
PACHA writes a record of the begun version, so another computer can warn. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="begin_dataset_version",
    query=False,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-08 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A dataset version with this identifier exists (UC-08 V4.1).",
            ocl="datasetVersions[parent]->notEmpty()",
            param="parent",
        ),
        Clause.precondition(
            "P3",
            "A retraining request with this identifier exists, when one is given (UC-08 V4.1).",
            ocl=(
                "retraining_request->notEmpty() implies "
                "retrainingRequests[retraining_request]->notEmpty()"
            ),
            param="retraining_request",
        ),
        Clause.postcondition(
            "Q1",
            "A record of the begun version exists, with its author, time, parent and request.",
            ocl=(
                "new_begun.new_instance_of(BegunVersion) and new_begun^set_author(member) and "
                "new_begun^set_began_at(TrustedClock.now()) and "
                "new_begun^set_parent_version(parent) and "
                "new_begun^set_retraining_request(retraining_request)"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
