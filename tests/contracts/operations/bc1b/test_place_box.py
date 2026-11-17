"""The contract tests of place_box, an operation of Annotation.

The annotator draws, moves or confirms a box on a frame; a box with no track starts a new animal.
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
    operation="place_box",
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
            "a_medium",
            ocl="MediaView[placement.frame.medium]",
            reads="BC5 view",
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
            ocl="a_sequence.tracks->select(t | t.id = placement.track)->any(true)",
            reads="own store, Sequence.tracks",
        ),
        Definition(
            "a_field",
            ocl=(
                "a_sequence.fields->select(g | g.field = the_type_field and g.track = "
                "a_track)->any(true)"
            ),
            reads="own store, Sequence.fields, Track.fields",
        ),
        Definition(
            "her_answer",
            ocl=(
                "a_field.observations->select(o | o.classifiedBy.id = annotator and o.state = "
                "#Current)->any(true)"
            ),
            reads="own store, FieldOfASequence.observations, Person.observations",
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
            "A sequence with this identifier exists (UC-02 V1.2).",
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
            "The track it names, if any, is a track of the sequence (UC-02 V1.2, UC-02 V14.1).",
            ocl="placement.track->notEmpty() implies a_track->notEmpty()",
            param="placement",
        ),
        Clause.precondition(
            "P5",
            "The frame lies on a medium of the sequence (UC-02 V1.2, I-12).",
            ocl="a_sequence.media->includes(a_medium)",
            param="placement",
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
                "new_answer^add_fieldOfASequence(if placement.track->isEmpty() then new_field else "
                "a_field endif)"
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
            "A new bounding box exists.",
            ocl="new_box.new_instance_of(BoundingBox)",
            guard=None,
        ),
        Clause.postcondition(
            "Q15",
            "The box belongs to her answer on the track (I-12).",
            ocl=(
                "new_box^add_observation(if her_answer->notEmpty() then her_answer else new_answer "
                "endif)"
            ),
            guard=None,
        ),
        Clause.postcondition(
            "Q16",
            "The box lies on the medium of its frame.",
            ocl="new_box^add_medium(a_medium)",
            guard=None,
        ),
        Clause.postcondition(
            "Q17",
            "The box keeps the rectangle she drew.",
            ocl="new_box^set_box(placement.box)",
            guard=None,
        ),
        Clause.postcondition(
            "Q18",
            "The box records that a person placed it (D-469).",
            ocl="new_box^set_kind(#placed)",
            guard=None,
        ),
        Clause.postcondition(
            "Q19",
            "A box on a clip keeps how far into the clip its frame lies.",
            ocl="new_box^set_instant(placement.frame.instant)",
            guard="the frame is on a clip",
        ),
    ),
)

TestContract = CONTRACT.tests()
