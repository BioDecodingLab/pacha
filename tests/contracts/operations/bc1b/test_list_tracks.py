"""The contract tests of list_tracks, an operation of Annotation.

The operation returns the tracks of the sequence with their boxes and the annotator's own answers.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_tracks",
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
            "A sequence with this identifier exists (UC-02 V1.3).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: track, observation_type, "
                "best_view, boxes, field_answers, behaviour_spans, individual, following_progress."
            ),
            ocl=(
                "a_sequence.tracks->collect(t | Tuple{track = t.id, observation_type = t.kind, "
                "best_view = t.bestView(), boxes = t.boxesSeenBy(annotator), field_answers = "
                "t.fields->collect(g | g.answersOf(annotator))->flatten(), behaviour_spans = "
                "t.spansOf(annotator), individual = t.individualNamedBy(annotator), "
                "following_progress = followingProgress(t)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
