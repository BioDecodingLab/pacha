"""The contract tests of delete_boxes, an operation of Annotation.

The annotator deletes the boxes of one frame, from one frame on, of a stretch, or of the whole
animal with its label. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="delete_boxes",
    query=False,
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
            "a_assignment",
            ocl=(
                "assignments[annotator]->select(a | a.batch.memberships->exists(m | m.sequence = "
                "a_sequence))->any(true)"
            ),
            reads="own store, Batch.assignments, AnnotationBatch.memberships",
        ),
        Definition(
            "a_track",
            ocl="a_sequence.tracks->select(t | t.id = deletion.track)->any(true)",
            reads="own store, Sequence.tracks",
        ),
        Definition(
            "her_answers",
            ocl=(
                "a_track.fields->collect(observations)->flatten()->select(o | o.classifiedBy.id = "
                "annotator and o.state = #Current)"
            ),
            reads="own store, Track.fields, FieldOfASequence.observations, Person.observations",
        ),
        Definition(
            "her_boxes",
            ocl="her_answers->collect(boundingBoxes)->flatten()",
            reads="own store, BoundingBox.observation",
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
            "A sequence with this identifier exists (UC-02 V14.3).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            "She holds an assignment on a batch that holds the sequence (UC-02 pre).",
            ocl="a_assignment->notEmpty()",
            param=None,
        ),
        Clause.precondition(
            "P4",
            "The track it names is a track of the sequence (UC-02 V14.3, UC-02 V5.3).",
            ocl="a_track->notEmpty()",
            param="deletion",
        ),
        Clause.precondition(
            "P5",
            (
                "The reach brings what it needs: a frame for one frame or from a frame on, a "
                "stretch for a stretch (UC-02 V14.3)."
            ),
            ocl=(
                "((deletion.reach = #OneFrame or deletion.reach = #FromFrameOn) implies "
                "deletion.from_frame->notEmpty()) and (deletion.reach = #Stretch implies "
                "deletion.stretch->notEmpty())"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.AssignmentNoLongerOpen,
            (
                "Her assignment was replaced, cancelled or handed back from another computer, or "
                "its batch was cancelled, while she worked (UC-02 E4, UC-02 E9, UC-02 E13)."
            ),
            ocl=(
                "(a_assignment.state <> #Issued and a_assignment.state <> #BeingWorked) or "
                "a_assignment.batch.state = #Cancelled IMPLIES raise AssignmentNoLongerOpen"
            ),
        ),
        Clause.exception(
            "X2",
            errors.SequenceNoLongerInBatch,
            (
                "A coordinator freed the sequence from the batch while she worked (UC-02 E10, "
                "UC-06 V8)."
            ),
            ocl=(
                "a_assignment.batch.memberships->exists(m | m.sequence = a_sequence and "
                "m.freedBecause = #moved out by a coordinator) IMPLIES raise "
                "SequenceNoLongerInBatch"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "Her box on that frame ends.",
            ocl=(
                "her_boxes->select(b | b.media.id = deletion.from_frame.medium and b.instant = "
                "deletion.from_frame.instant)->forAll(a_box | a_box^destroy())"
            ),
            guard="the reach is OneFrame",
        ),
        Clause.postcondition(
            "Q2",
            "Her boxes from that frame to the next gap or the end of the track end.",
            ocl=(
                "her_boxes->select(b | b.isFromFrameOn(deletion.from_frame))->forAll(a_box | "
                "a_box^destroy())"
            ),
            guard=(
                "the reach is FromFrameOn: from that frame to the next gap or the end of the track"
            ),
        ),
        Clause.postcondition(
            "Q3",
            "Her boxes of the stretch end.",
            ocl=(
                "her_boxes->select(b | b.isInStretch(deletion.stretch))->forAll(a_box | "
                "a_box^destroy())"
            ),
            guard="the reach is Stretch",
        ),
        Clause.postcondition(
            "Q4",
            "All her boxes of the animal end.",
            ocl="her_boxes->forAll(a_box | a_box^destroy())",
            guard="the reach is WholeAnimal",
        ),
        Clause.postcondition(
            "Q5",
            "Her answers on the animal end with its boxes, which removes its label (UC-02 V14.3).",
            ocl="her_answers->forAll(an_answer | an_answer^destroy())",
            guard="the reach is WholeAnimal",
        ),
        Clause.postcondition(
            "Q6",
            (
                "Her behaviour spans on the animal end with her answers, since a span cannot "
                "outlive the answer it belongs to (Observation.spans; Object-Oriented Analysis and "
                "Design for Information Systems, §12.6.3, pp. 232-233)."
            ),
            ocl="her_answers.spans->forAll(a_span | a_span^destroy())",
            guard="the reach is WholeAnimal",
        ),
    ),
)

TestContract = CONTRACT.tests()
