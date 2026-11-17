"""The contract tests of abandon_dataset_version, an operation of Models.

The person abandons the generation, and PACHA removes the record of the begun version that V4 wrote,
so the abandoned preview keeps nothing. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="abandon_dataset_version",
    query=False,
    definitions=(
        Definition(
            "a_begun",
            ocl=(
                "begunVersions->any(b | b.author = member and b.parent = parent and "
                "b.retraining_request = retraining_request)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-08 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A dataset version with this identifier exists, when one is given (UC-08 V3.1, "
                "UC-08 V4.1)."
            ),
            ocl="parent->notEmpty() implies datasetVersions[parent]->notEmpty()",
            param="parent",
        ),
        Clause.precondition(
            "P3",
            (
                "A retraining request with this identifier exists, when one is given (UC-08 V3.1, "
                "UC-08 V4.1)."
            ),
            ocl=(
                "retraining_request->notEmpty() implies "
                "retrainingRequests[retraining_request]->notEmpty()"
            ),
            param="retraining_request",
        ),
        Clause.postcondition(
            "Q1",
            "The record of the begun version is removed.",
            ocl="a_begun^destroy()",
            guard="a begun version of this person, parent and request exists",
        ),
    ),
)

TestContract = CONTRACT.tests()
