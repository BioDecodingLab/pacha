"""The contract tests of list_begun_versions, an operation of Models.

The operation lists the versions already begun from the parent version, so the screen can warn when
another begun version follows the same request. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Models,
    operation="list_begun_versions",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-08 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A dataset version with this identifier exists (UC-08 V4.1, UC-08 E8).",
            ocl="datasetVersions[parent]->notEmpty()",
            param="parent",
        ),
        Clause.precondition(
            "P3",
            (
                "A retraining request with this identifier exists, when one is given (UC-08 V4.1, "
                "UC-08 E8)."
            ),
            ocl=(
                "retraining_request->notEmpty() implies "
                "retrainingRequests[retraining_request]->notEmpty()"
            ),
            param="retraining_request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: author, began_at, "
                "parent_version, retraining_request, version_name."
            ),
            ocl=(
                "begunVersions->select(b | b.parent = parent and b.retraining_request = "
                "retraining_request)->collect(b | Tuple{author = b.author, began_at = b.began_at, "
                "parent_version = b.parent, retraining_request = b.retraining_request, "
                "version_name = b.version_name})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
