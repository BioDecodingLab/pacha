"""The contract tests of give_stretch, an operation of Annotation.

The annotator moves a stretch of one track to another track, or to a new animal when she names none.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="give_stretch",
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
            "a_track",
            ocl="a_sequence.tracks->select(t | t.id = stretch.track)->any(true)",
            reads="own store, Sequence.tracks",
        ),
        Definition(
            "a_receiving",
            ocl="a_sequence.tracks->select(t | t.id = receiving_track)->any(true)",
            reads="own store, Sequence.tracks",
        ),
        Definition(
            "a_receiving_field",
            ocl=(
                "a_sequence.fields->select(g | g.field = the_type_field and g.track = "
                "a_receiving)->any(true)"
            ),
            reads="own store, Sequence.fields, Track.fields",
        ),
        Definition(
            "her_answer",
            ocl=(
                "a_receiving_field.observations->select(o | o.classifiedBy.id = annotator and "
                "o.state = #Current)->any(true)"
            ),
            reads="own store, FieldOfASequence.observations, Person.observations",
        ),
        Definition(
            "moved_boxes",
            ocl=(
                "a_track.fields->collect(observations)->flatten()->select(o | o.classifiedBy.id = "
                "annotator and o.state = #Current)->collect(boundingBoxes)->flatten()->select(b | "
                "b.isInStretch(stretch))"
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
            "The track it names is a track of the sequence (UC-02 V7.3).",
            ocl="a_track->notEmpty()",
            param="stretch",
        ),
        Clause.precondition(
            "P5",
            "A receiving track, if named, is another track of the sequence (UC-02 V7.3).",
            ocl=(
                "receiving_track->notEmpty() implies (a_receiving->notEmpty() and a_receiving <> "
                "a_track)"
            ),
            param="receiving_track",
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
            "A new track exists for the new animal.",
            ocl="new_track.new_instance_of(Track)",
            guard="no track is named, so the box or the stretch starts a new animal",
        ),
        Clause.postcondition(
            "Q2",
            "The track belongs to the sequence.",
            ocl="new_track^add_sequence(a_sequence)",
            guard="no track is named, so the box or the stretch starts a new animal",
        ),
        Clause.postcondition(
            "Q3",
            (
                "The track takes the next number of the sequence, counted after the link exists "
                "(Object-Oriented Analysis and Design for Information Systems, §12.6.7, p. 237)."
            ),
            ocl="new_track^set_number(a_sequence.tracks->size())",
            guard="no track is named, so the box or the stretch starts a new animal",
        ),
        Clause.postcondition(
            "Q4",
            "The annotator made the track.",
            ocl="new_track^set_origin(#drawn)",
            guard="no track is named, so the box or the stretch starts a new animal",
        ),
        Clause.postcondition(
            "Q5",
            "A field of the sequence exists for the new track.",
            ocl="new_field.new_instance_of(FieldOfASequence)",
            guard="no track is named, so the box or the stretch starts a new animal",
        ),
        Clause.postcondition(
            "Q6",
            "The field belongs to the sequence.",
            ocl="new_field^add_sequence(a_sequence)",
            guard="no track is named, so the box or the stretch starts a new animal",
        ),
        Clause.postcondition(
            "Q7",
            "The field is the «Tipo de observación» field.",
            ocl="new_field^add_field(the_type_field)",
            guard="no track is named, so the box or the stretch starts a new animal",
        ),
        Clause.postcondition(
            "Q8",
            "The field is the field of the new track.",
            ocl="new_field^add_track(new_track)",
            guard="no track is named, so the box or the stretch starts a new animal",
        ),
        Clause.postcondition(
            "Q9",
            "Her answer on the track exists; she gives its value later.",
            ocl="new_answer.new_instance_of(Answer)",
            guard="she has no current answer on the «Tipo de observación» field of the track yet",
        ),
        Clause.postcondition(
            "Q10",
            "She is its author.",
            ocl="new_answer^add_classifiedBy(annotator)",
            guard="she has no current answer on the «Tipo de observación» field of the track yet",
        ),
        Clause.postcondition(
            "Q11",
            "The answer is on the field of the track.",
            ocl=(
                "new_answer^add_fieldOfASequence(if receiving_track->isEmpty() then new_field else "
                "a_receiving_field endif)"
            ),
            guard="she has no current answer on the «Tipo de observación» field of the track yet",
        ),
        Clause.postcondition(
            "Q12",
            "The answer came through her assignment (I-19).",
            ocl="new_answer^add_assignment(a_assignment)",
            guard="she has no current answer on the «Tipo de observación» field of the track yet",
        ),
        Clause.postcondition(
            "Q13",
            "The answer records when it was made.",
            ocl="new_answer^set_classificationTimestamp(TrustedClock.now())",
            guard="she has no current answer on the «Tipo de observación» field of the track yet",
        ),
        Clause.postcondition(
            "Q14",
            (
                "Her boxes of the stretch move to her answer on the receiving track; they keep "
                "their place and their kind (UC-02 V7.4)."
            ),
            ocl=(
                "moved_boxes->forAll(a_box | a_box^replace_observation(if her_answer->notEmpty() "
                "then her_answer else new_answer endif))"
            ),
            guard="for each of her boxes of the stretch",
        ),
    ),
)

TestContract = CONTRACT.tests()
