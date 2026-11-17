"""The contract tests of get_medium, an operation of MediaService.

The operation returns one medium with its kind and content, and whether it opens. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_medium",
    query=True,
    definitions=(
        Definition(
            "a_medium",
            ocl="allMedia[medium]",
            reads="own store",
        ),
        Definition(
            "shown",
            ocl=(
                "a_medium.fileState <> #erased and (a_medium.fileState <> #inTheRecycleBin or "
                "PeopleView[member].rolesInForce->includes(#Coordinator))"
            ),
            reads="own store and BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A medium with this identifier exists (UC-02 E1.1, UC-16 E1.1, UC-48 E7.1, UC-52 "
                "E2.1)."
            ),
            ocl="a_medium->notEmpty()",
            param="medium",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: medium, kind, content, opens.",
            ocl=(
                "Tuple{medium = a_medium.id, kind = if shown then a_medium.kind else None endif, "
                "content = if shown then MediaStore.read(a_medium) else None endif, opens = shown "
                "and MediaStore.opens(a_medium)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
