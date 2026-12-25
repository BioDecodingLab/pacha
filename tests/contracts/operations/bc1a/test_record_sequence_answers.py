"""The contract tests of record_sequence_answers, an operation of Annotation.

The operation records the annotator's answers to the fields of one sequence, track by track, under
her assignment. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="record_sequence_answers",
    query=False,
    definitions=(
        Definition(
            "a_assignment",
            ocl="assignments[assignment]",
            reads="own store",
        ),
        Definition(
            "a_batch",
            ocl="a_assignment.batch",
            reads="own store, Batch.assignments",
        ),
        Definition(
            "a_sequence",
            ocl="sequences[sequence]",
            reads=(
                "own store; tracks and fields of the sequence belong to Annotation "
                "(Sequence.tracks, Sequence.fields)"
            ),
        ),
        Definition(
            "a_field",
            ocl=(
                "a_sequence.fields->select(g | g.field.id = f.field and g.track.id = "
                "t.track)->any(true)"
            ),
            reads="own store, Sequence.fields",
        ),
        Definition(
            "individual_field",
            ocl="a_sequence.fields->any(g | g.track.id = t.track and g.field.kind = #Individual)",
            reads="own store, Sequence.fields",
        ),
        Definition(
            "answered_species",
            ocl=(
                "t.field_answers->select(f | fields[f.field].kind = #Species)->collect(f | "
                "f.values)->flatten()->any(true)"
            ),
            reads="the answer",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "An assignment with this identifier exists in Annotation's store (UC-02 pre).",
            ocl="assignments[assignment]->notEmpty()",
            param="assignment",
        ),
        Clause.precondition(
            "P3",
            "A sequence with this identifier exists, read through the Media view (UC-02 main.1).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P4",
            (
                "Every track, field, value, model and individual that the answer names exists, and "
                "every track and every view that she picks or marks belong to the sequence (UC-02 "
                "main.3, UC-02 V1.6, UC-02 V15.2, I-66)."
            ),
            ocl=(
                "answer.sequence = sequence and answer.track_answers->forAll(t | "
                "a_sequence.tracks->exists(k | k.id = t.track) and t.field_answers->forAll(f | "
                "fields[f.field]->notEmpty())) and answer.track_answers->select(t | "
                "t.individual->notEmpty())->forAll(t | (t.individual.individual->notEmpty() "
                "implies individuals[t.individual.individual]->notEmpty()) and "
                "t.individual.views->union(t.individual.flanks->collect(v | v.medium))->forAll(m | "
                "MediaView.mediaOf(sequence)->exists(x | x.id = m)))"
            ),
            param="answer",
        ),
        Clause.precondition(
            "P5",
            "She holds the assignment (UC-02 pre).",
            ocl="a_assignment.holder.id = annotator",
            param=None,
        ),
        Clause.precondition(
            "P6",
            (
                "The answer breaks no consistency rule at error level, and she confirmed each rule "
                "at warning level after a second look (UC-02 E5, D-305)."
            ),
            ocl=(
                "ruleViolations(annotator, sequence, answer)->forAll(v | v.severity <> #Error and "
                "(v.severity = #Warning implies answer.second_look_confirmed))"
            ),
            param=None,
        ),
        Clause.precondition(
            "P7",
            (
                "The kind of each answer on an individual fits its parts: a catalogue individual "
                "names one, a new individual picks views, and not identifiable names none. Each "
                "view that she picks has its flank, and no view has two (UC-02 V15.2, D-1114)."
            ),
            ocl=(
                "answer.track_answers->select(t | t.individual->notEmpty())->forAll(t | "
                "(t.individual.kind = #CatalogueIndividual) = t.individual.individual->notEmpty() "
                "and (t.individual.kind = #NewIndividual implies t.individual.views->notEmpty()) "
                "and (t.individual.kind = #NotIdentifiable implies "
                "t.individual.individual->isEmpty()) and t.individual.views->forAll(m | "
                "t.individual.flanks->exists(v | v.medium = m)) and "
                "t.individual.flanks->isUnique(v | v.medium))"
            ),
            param=None,
        ),
        Clause.precondition(
            "P8",
            (
                "Each track whose individual she answers carries her answer on its species, and "
                "the individual belongs to that species (UC-02 E5.1, UC-02 V15.1, D-1114)."
            ),
            ocl=(
                "answer.track_answers->select(t | t.individual->notEmpty())->forAll(t | "
                "answered_species->notEmpty() and (t.individual.individual->notEmpty() implies "
                "individuals[t.individual.individual].species = answered_species))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.AssignmentNoLongerOpen,
            (
                "Her assignment is Reassigned, Handed back or Cancelled, or its batch is Cancelled "
                "(UC-02 E4, UC-02 E9, UC-02 E13, UC-07 V1, UC-07 V2, UC-06 V6, UC-05)."
            ),
            ocl=(
                "a_assignment.state = #Reassigned or a_assignment.state = #HandedBack or "
                "a_assignment.state = #Cancelled or a_batch.state = #Cancelled IMPLIES raise "
                "AssignmentNoLongerOpen"
            ),
        ),
        Clause.exception(
            "X2",
            errors.SequenceNoLongerInBatch,
            "A coordinator freed the sequence from the batch (UC-02 E10, UC-06 V8).",
            ocl=(
                "a_batch.memberships->select(m | m.sequence.id = sequence)->forAll(m | "
                "m.freedBecause->notEmpty()) IMPLIES raise SequenceNoLongerInBatch"
            ),
        ),
        Clause.exception(
            "X3",
            errors.FieldNoLongerAsked,
            (
                "The answer names a field, or the individual of a track, that the batch no longer "
                "asks or that her roles may no longer answer (UC-02 E15, UC-02 V15.2, UC-43 V5)."
            ),
            ocl=(
                "answer.track_answers.field_answers->exists(f | not a_batch.askedFields->exists(g "
                "| g.id = f.field)) or (answer.track_answers->exists(t | t.individual->notEmpty()) "
                "and not a_batch.askedFields->exists(g | g.kind = #Individual)) IMPLIES raise "
                "FieldNoLongerAsked"
            ),
        ),
        Clause.exception(
            "X5",
            errors.FieldWithoutAnswer,
            (
                "A field that the batch asks for has neither a value, nor not visible, nor a flag, "
                "for a track she answers; her answer on the individual counts for the individual "
                "field (UC-02 E8, UC-02 V15.2)."
            ),
            ocl=(
                "answer.track_answers->exists(t | a_batch.askedFields->exists(g | "
                "t.field_answers->select(f | f.field = g.id)->isEmpty() and not (g.kind = "
                "#Individual and t.individual->notEmpty()))) IMPLIES raise FieldWithoutAnswer"
            ),
        ),
        Clause.exception(
            "X6",
            errors.IndividualOnTwoTracks,
            (
                "The answer gives the individual to two tracks of the sequence, or a current "
                "answer of hers that this save does not replace already gives it to another track "
                "(UC-02 V15.3, UC-02 V10.3, UC-48 E4, I-52)."
            ),
            ocl=(
                "answer.track_answers->select(t | t.individual->notEmpty() and "
                "t.individual.individual->notEmpty())->exists(t | answer.track_answers->exists(o | "
                "o.track <> t.track and o.individual.individual = t.individual.individual) or "
                "answers->exists(b | b.classifiedBy.id = annotator and b.state = #Current and "
                "b.namedIndividual.id = t.individual.individual and b.fieldOfASequence.track.id <> "
                "t.track and b.fieldOfASequence.sequence.id = sequence and not "
                "answer.track_answers->exists(o | o.track = b.fieldOfASequence.track.id and "
                "(o.individual->notEmpty() or o.field_answers->exists(f | f.field = "
                "b.fieldOfASequence.field.id))))) IMPLIES raise IndividualOnTwoTracks"
            ),
        ),
        Clause.exception(
            "X7",
            errors.IndividualMergedOrDeleted,
            "An individual she chose is merged into another, or deleted (UC-48 E5, D-1015).",
            ocl=(
                "answer.track_answers->select(t | t.individual->notEmpty() and "
                "t.individual.individual->notEmpty())->exists(t | "
                "individuals[t.individual.individual].state = #Merged or "
                "individuals[t.individual.individual].state = #Deleted) IMPLIES raise "
                "IndividualMergedOrDeleted"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new answer exists.",
            ocl="new_answer.new_instance_of(Answer)",
            guard="for each field she answered on each track (UC-02 main.3)",
        ),
        Clause.postcondition(
            "Q2",
            "She is the person who classified.",
            ocl="new_answer^add_classifiedBy(annotator)",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            (
                "The answer is for that field of the sequence, for that track when the field is "
                "answered per animal."
            ),
            ocl="new_answer^add_fieldOfASequence(a_field)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The answer names the assignment it came through (I-19).",
            ocl="new_answer^add_assignment(a_assignment)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The answer records when it was made.",
            ocl="new_answer^set_classificationTimestamp(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "The answer is not visible or unknown, not a value.",
            ocl="new_answer^set_answerKind(f.kind)",
            guard="the field answer is not visible or unknown",
        ),
        Clause.postcondition(
            "Q7",
            (
                "The answer names the value she chose, one value, or several where the field "
                "allows them."
            ),
            ocl="new_answer^add_values(a_value)",
            guard="the field answer names a value of a list field",
        ),
        Clause.postcondition(
            "Q8",
            "A number field answer gives its number.",
            ocl="new_answer^set_numberValue(f.value)",
            guard="the field is a number field",
        ),
        Clause.postcondition(
            "Q9",
            "The answer keeps her comment.",
            ocl="new_answer^set_comment(answer.comment)",
            guard="she wrote a comment (UC-02 V20)",
        ),
        Clause.postcondition(
            "Q10",
            "The answer records how long the sequence was on her screen.",
            ocl="new_answer^set_timeTaken(answer.time_on_screen)",
            guard=None,
        ),
        Clause.postcondition(
            "Q11",
            "A new message holds her doubt.",
            ocl="new_doubt.new_instance_of(Message)",
            guard="the field answer is flagged (UC-02 V4)",
        ),
        Clause.postcondition(
            "Q12",
            "The doubt flags the answer.",
            ocl="new_answer^add_doubt(new_doubt)",
            guard="the field answer is flagged",
        ),
        Clause.postcondition(
            "Q13",
            "The message concerns that field of the sequence.",
            ocl="new_doubt^add_fieldOfASequence(a_field)",
            guard="the field answer is flagged",
        ),
        Clause.postcondition(
            "Q14",
            "She wrote the doubt.",
            ocl="new_doubt^add_author(annotator)",
            guard="the field answer is flagged",
        ),
        Clause.postcondition(
            "Q15",
            "The message records when it was written.",
            ocl="new_doubt^set_writtenAt(TrustedClock.now())",
            guard="the field answer is flagged",
        ),
        Clause.postcondition(
            "Q16",
            "The message records the role she writes in.",
            ocl="new_doubt^set_authorRole(#annotator)",
            guard="the field answer is flagged",
        ),
        Clause.postcondition(
            "Q17",
            "The message keeps her doubt in her own words, or the ready text I don't know.",
            ocl="new_doubt^set_text(f.doubt)",
            guard="the field answer is flagged",
        ),
        Clause.postcondition(
            "Q18",
            "A new behaviour span exists.",
            ocl="new_span.new_instance_of(BehaviourSpan)",
            guard="for each stretch of a track she marked with a behaviour (UC-02 V13)",
        ),
        Clause.postcondition(
            "Q19",
            "The span belongs to the answer that names the behaviour.",
            ocl="new_span^add_observation(new_answer)",
            guard="for each stretch she marked",
        ),
        Clause.postcondition(
            "Q20",
            "The span marks that behaviour value.",
            ocl="new_span^add_value(a_behaviour)",
            guard="for each stretch she marked",
        ),
        Clause.postcondition(
            "Q21",
            "The span records its start and end along the sequence.",
            ocl="new_span^set_span(s.start, s.end)",
            guard="for each stretch she marked",
        ),
        Clause.postcondition(
            "Q22",
            "A new not-public mark exists.",
            ocl="new_mark.new_instance_of(NotPublicMark)",
            guard="the answer holds a person or a vehicle (UC-02 V8.3)",
        ),
        Clause.postcondition(
            "Q23",
            "The mark is on a medium that shows the person or vehicle.",
            ocl="new_mark^add_medium(a_medium)",
            guard="the answer holds a person or a vehicle",
        ),
        Clause.postcondition(
            "Q24",
            "The answer that holds the person or vehicle set the mark.",
            ocl="new_mark^add_setBy(new_answer)",
            guard="the answer holds a person or a vehicle",
        ),
        Clause.postcondition(
            "Q25",
            "The assignment records when she first worked it.",
            ocl="a_assignment^set_openedAt(TrustedClock.now())",
            guard="a_assignment.openedAt is empty",
        ),
        Clause.postcondition(
            "Q26",
            "Her answer on the individual belongs to the individual field of the animal.",
            ocl="new_answer^add_fieldOfASequence(individual_field)",
            guard="she answers the individual of a track (UC-02 V15.2)",
        ),
        Clause.postcondition(
            "Q27",
            "Her answer on the individual names the assignment it came through (I-19).",
            ocl="new_answer^add_assignment(a_assignment)",
            guard="she answers the individual of a track (UC-02 V15.2)",
        ),
        Clause.postcondition(
            "Q28",
            "A not identifiable answer is an unknown, and it is a vote (UC-02 V15.2).",
            ocl="new_answer^set_answerKind(#Unknown)",
            guard="she answers that the individual of a track is not identifiable",
        ),
        Clause.postcondition(
            "Q29",
            "A new individual exists, proposed and with no code yet.",
            ocl="new_individual.new_instance_of(Individual)",
            guard="she proposes a new individual for a track",
        ),
        Clause.postcondition(
            "Q30",
            "The proposed individual belongs to the species that she answers on the same track.",
            ocl="new_individual^add_species(answered_species)",
            guard="she proposes a new individual for a track",
        ),
        Clause.postcondition(
            "Q31",
            "Her answer names the individual of the catalogue, or the one it proposes.",
            ocl=(
                "if t.individual.kind = #NewIndividual then "
                "new_answer^add_namedIndividual(new_individual) else "
                "new_answer^add_namedIndividual(individuals[t.individual.individual]) endif"
            ),
            guard="she names an individual of the catalogue or a new one",
        ),
        Clause.postcondition(
            "Q32",
            (
                "Her answer picks the views that show the marks best, and keeps the flank that she "
                "marked on each view."
            ),
            ocl=(
                "t.individual.views->forAll(m | new_answer^add_pickedViews(m)) and "
                "new_answer^set_viewFlanks(t.individual.flanks)"
            ),
            guard="she picked views of the animal",
        ),
    ),
)

TestContract = CONTRACT.tests()
