"""The contract tests of get_verified_copy_status, an operation of MediaService.

The operation returns whether a backup place holds a verified copy of the medium. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_verified_copy_status",
    query=True,
    definitions=(
        Definition(
            "a_medium",
            ocl="allMedia[medium]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, D-392)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A medium with this identifier exists (UC-14 E13.1).",
            ocl="a_medium->notEmpty()",
            param="medium",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: medium, available.",
            ocl=(
                "Tuple{medium = a_medium.id, available = a_medium.verifiedCopy->exists(c | "
                "c.countsAsVerified)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
