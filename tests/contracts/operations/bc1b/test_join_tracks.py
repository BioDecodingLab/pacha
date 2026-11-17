"""The contract tests of join_tracks, an operation of Annotation.

The annotator joins two tracks of the sequence into one animal: the boxes of the second move to the
first. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="join_tracks",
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
            "the_type_field",
            ocl=(
                "observationFields->select(f | f.fixed and f.name = 'Tipo de "
                "observación')->any(true)"
            ),
            reads="own store; the fixed field of PACHA (ObservationField.fixed, D-802)",
        ),
        Definition(
            "a_first",
            ocl="a_sequence.tracks->select(t | t.id = first_track)->any(true)",
            reads="own store, Sequence.tracks",
        ),
        Definition(
            "a_second",
            ocl="a_sequence.tracks->select(t | t.id = second_track)->any(true)",
            reads="own store, Sequence.tracks",
        ),
        Definition(
            "a_first_field",
            ocl=(
                "a_sequence.fields->select(g | g.field = the_type_field and g.track = "
                "a_first)->any(true)"
            ),
            reads="own store, Sequence.fields, Track.fields",
        ),
        Definition(
            "her_first_answer",
            ocl=(
                "a_first_field.observations->select(o | o.classifiedBy.id = annotator and o.state "
                "= #Current)->any(true)"
            ),
            reads="own store, FieldOfASequence.observations, Person.observations",
        ),
        Definition(
            "second_boxes",
            ocl=(
                "a_second.fields->collect(observations)->flatten()->select(o | o.classifiedBy.id = "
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
            "A sequence with this identifier exists (UC-02 V7.3).",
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
            "The track is a track of the sequence (UC-02 V7.3).",
            ocl="a_first->notEmpty()",
            param="first_track",
        ),
        Clause.precondition(
            "P5",
            "The track is another track of the sequence (UC-02 V7.3).",
            ocl="a_second->notEmpty() and a_second <> a_first",
            param="second_track",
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
            "Her answer on the first track exists; she gives its value later.",
            ocl="new_answer.new_instance_of(Answer)",
            guard=(
                "she has no current answer on the «Tipo de observación» field of the first track "
                "yet"
            ),
        ),
        Clause.postcondition(
            "Q2",
            "She is its author.",
            ocl="new_answer^add_classifiedBy(annotator)",
            guard=(
                "she has no current answer on the «Tipo de observación» field of the first track "
                "yet"
            ),
        ),
        Clause.postcondition(
            "Q3",
            "The answer is on the field of the first track.",
            ocl="new_answer^add_fieldOfASequence(a_first_field)",
            guard=(
                "she has no current answer on the «Tipo de observación» field of the first track "
                "yet"
            ),
        ),
        Clause.postcondition(
            "Q4",
            "The answer came through her assignment (I-19).",
            ocl="new_answer^add_assignment(a_assignment)",
            guard=(
                "she has no current answer on the «Tipo de observación» field of the first track "
                "yet"
            ),
        ),
        Clause.postcondition(
            "Q5",
            "The answer records when it was made.",
            ocl="new_answer^set_classificationTimestamp(TrustedClock.now())",
            guard=(
                "she has no current answer on the «Tipo de observación» field of the first track "
                "yet"
            ),
        ),
        Clause.postcondition(
            "Q6",
            (
                "Her boxes of the second track move to her answer on the first track; they keep "
                "their place and their kind (UC-02 V7.4)."
            ),
            ocl=(
                "second_boxes->forAll(a_box | a_box^replace_observation(if "
                "her_first_answer->notEmpty() then her_first_answer else new_answer endif))"
            ),
            guard="for each of her boxes of the second track",
        ),
    ),
)

TestContract = CONTRACT.tests()
