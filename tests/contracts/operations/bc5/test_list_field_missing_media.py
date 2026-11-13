"""The contract tests of list_field_missing_media, an operation of MediaService.

The operation lists the media of the field's sequence that this computer does not hold. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="list_field_missing_media",
    query=True,
    definitions=(
        Definition(
            "a_sequence",
            ocl="sequences[FieldOfASequenceView[field_of_a_sequence].sequence]",
            reads="BC1 view and own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-18 pre).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "A field of a sequence with this identifier exists (UC-18 E4.1).",
            ocl="FieldOfASequenceView[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: medium, kind, taken_at, "
                "status, duration."
            ),
            ocl=(
                "a_sequence.media->reject(m | MediaStore.holds(m))->collect(m | Tuple{medium = "
                "m.id, kind = m.kind, taken_at = m.timestamp, status = if m.fileState = #erased "
                "then #Erased else if m.fileState = #inTheRecycleBin then #InRecycleBin else if "
                "m.fileState = #unreadable then #Damaged else if not MediaStore.holds(m) then "
                "#NotOnThisComputer else None endif endif endif endif, duration = m.duration})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
