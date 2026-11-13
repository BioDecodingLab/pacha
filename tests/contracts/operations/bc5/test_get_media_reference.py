"""The contract tests of get_media_reference, an operation of MediaService.

The operation returns the pointer to a medium, and to an instant of a clip, that a message may
carry. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_media_reference",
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
            "A person with this identifier exists in the organisation (UC-45 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists (UC-45 V5.1).",
            ocl="sequences[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "A medium with this identifier exists and belongs to the sequence (UC-45 V5.1, "
                "UC-45 E4)."
            ),
            ocl="a_medium->notEmpty() and a_medium.sequence = sequences[sequence]",
            param="medium",
        ),
        Clause.precondition(
            "P4",
            (
                "The instant, when given, lies within the clip's length, and only a clip takes an "
                "instant (UC-45 E4, UC-45 E4.1)."
            ),
            ocl=(
                "instant->isEmpty() or (a_medium.kind = #clip and instant >= 0 and instant <= "
                "a_medium.duration)"
            ),
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: medium, instant.",
            ocl="Tuple{medium = a_medium.id, instant = instant}",
        ),
    ),
)

TestContract = CONTRACT.tests()
