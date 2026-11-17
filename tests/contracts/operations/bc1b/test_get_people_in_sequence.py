"""The contract tests of get_people_in_sequence, an operation of Annotation.

The operation returns how many people the tracks of the sequence show, and its media that stay not
public. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_people_in_sequence",
    query=True,
    definitions=(
        Definition(
            "a_sequence",
            ocl="sequences[sequence]",
            reads="own store; tracks of the sequence belong to Annotation (Sequence.tracks)",
        ),
        Definition(
            "the_media",
            ocl="MediaView.mediaOf(sequence)",
            reads="BC5 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the annotator role (UC-02 pre).",
            ocl=(
                "PeopleView[annotator]->notEmpty() and "
                "PeopleView[annotator].rolesInForce->exists(r | r = #Annotator)"
            ),
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists (UC-02 V8.3).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: people_count, "
                "media_not_public."
            ),
            ocl=(
                "Tuple{people_count = a_sequence.tracks->select(t | t.kind = #person)->size(), "
                "media_not_public = notPublicMarks->select(k | the_media->includes(k.medium) and "
                "not k.lifted)->collect(k | k.medium.id)->asSet()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
