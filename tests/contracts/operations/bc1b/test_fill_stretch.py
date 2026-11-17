"""The contract tests of fill_stretch, an operation of Annotation.

The annotator asks PACHA to fill a stretch: it discards her boxes inside the stretch, and the
filling model refills it between the two ends. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="fill_stretch",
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
            ocl="a_sequence.tracks->select(t | t.id = stretch.track)->any(true)",
            reads="own store, Sequence.tracks",
        ),
        Definition(
            "her_boxes",
            ocl=(
                "a_track.fields->collect(observations)->flatten()->select(o | o.classifiedBy.id = "
                "annotator and o.state = #Current)->collect(boundingBoxes)->flatten()"
            ),
            reads=(
                "own store, Track.fields, FieldOfASequence.observations, Person.observations, "
                "BoundingBox.observation"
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
            "The track it names is a track of the sequence (UC-02 V14.3).",
            ocl="a_track->notEmpty()",
            param="stretch",
        ),
        Clause.precondition(
            "P5",
            "The track holds a box on each of the two frames that end the stretch (UC-02 V14.3).",
            ocl=(
                "a_track.boundingBoxes->exists(b | b.isOnFrame(stretch.first)) and "
                "a_track.boundingBoxes->exists(b | b.isOnFrame(stretch.last))"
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
            "Her boxes strictly between the two ends of the stretch end.",
            ocl=(
                "her_boxes->select(b | b.isBetweenEndsOf(stretch))->forAll(a_box | a_box^destroy())"
            ),
            guard="for each of her boxes between the two ends",
        ),
    ),
)

TestContract = CONTRACT.tests()
