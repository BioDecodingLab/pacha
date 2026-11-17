"""The contract tests of get_animal_preview, an operation of Annotation.

The operation returns the frames where the detector found the animal, with their boxes, for her to
check before she answers. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_animal_preview",
    query=True,
    definitions=(
        Definition(
            "a_sequence",
            ocl="sequences[sequence]",
            reads=(
                "own store; tracks and fields of the sequence belong to Annotation "
                "(Sequence.tracks, Sequence.fields)"
            ),
        ),
        Definition(
            "a_track",
            ocl="a_sequence.tracks->select(t | t.id = track)->any(true)",
            reads="own store, Sequence.tracks",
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
            "A sequence with this identifier exists (UC-02 V5.1).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            "The track is a track of the sequence (UC-02 V5.1).",
            ocl="a_sequence.tracks->exists(t | t.id = track)",
            param="track",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: track, frames.",
            ocl=(
                "Tuple{track = a_track.id, frames = a_track.boundingBoxes->select(b | b.kind = "
                "#detected)->collect(b | Tuple{medium = b.media.id, instant = b.instant, box = "
                "b.box, origin = b.kind, suggestion = false})}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
