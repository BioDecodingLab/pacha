"""The contract tests of record_individual_answer, an operation of Annotation.

An expert or a specialist saves her answer on the animal's individual field: an individual of the
catalogue, a new individual, or not identifiable. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="record_individual_answer",
    query=False,
    definitions=(
        Definition(
            "a_track",
            ocl="tracks[track]",
            reads="own store",
        ),
        Definition(
            "individual_field",
            ocl="a_track.fields->any(f | f.field.kind = #Individual)",
            reads="own store",
        ),
        Definition(
            "species_of_animal",
            ocl="a_track.fields->any(f | f.field.kind = #Species)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or specialist role "
                "(UC-48 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Specialist)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A track with this identifier exists (UC-48 main.3).",
            ocl="tracks[track]->notEmpty()",
            param="track",
        ),
        Clause.precondition(
            "P3",
            (
                "The individual she names exists, and every view that she picks or marks is a "
                "medium of the animal's sequence (UC-48 main.3, UC-48 V1.1, I-66)."
            ),
            ocl=(
                "answer.individual->notEmpty() implies individuals[answer.individual]->notEmpty() "
                "and answer.views->union(answer.flanks->collect(v | v.medium))->forAll(m | "
                "MediaView.mediaOf(a_track.sequence)->exists(x | x.id = m))"
            ),
            param="answer",
        ),
        Clause.precondition(
            "P4",
            (
                "The animal's species is on the list of species identified individually and its "
                "species field is Final (UC-48 pre, D-284)."
            ),
            ocl=(
                "species_of_animal.state = #Final and "
                "species_of_animal.finalFor.identifiedIndividually"
            ),
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "She holds the animal in a review batch, or it was escalated to her by name (UC-48 "
                "pre)."
            ),
            ocl="holdsOrEscalatedTo(member, individual_field)",
            param=None,
        ),
        Clause.precondition(
            "P6",
            (
                "The kind of the answer fits its parts: a catalogue individual names one, a new "
                "individual picks views, and not identifiable names none (UC-48 main.3, UC-48 "
                "V1.1, UC-48 V2.1, UC-48 V3.1)."
            ),
            ocl=(
                "(answer.kind = #CatalogueIndividual) = answer.individual->notEmpty() and "
                "(answer.kind = #NewIndividual implies answer.views->notEmpty()) and (answer.kind "
                "= #NotIdentifiable implies answer.individual->isEmpty())"
            ),
            param=None,
        ),
        Clause.precondition(
            "P7",
            (
                "Each view that she picks has its flank, and no view has two (UC-48 main.2, UC-48 "
                "V1.2, D-1114)."
            ),
            ocl=(
                "answer.views->forAll(m | answer.flanks->exists(v | v.medium = m)) and "
                "answer.flanks->isUnique(v | v.medium)"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.IndividualOnTwoTracks,
            (
                "The individual already names another track of the sequence in her own current "
                "answers (UC-48 E4, I-52)."
            ),
            ocl=(
                "answer.individual->notEmpty() and answers->exists(a | a.classifiedBy = member and "
                "a.state = #Current and a.namedIndividual.id = answer.individual and "
                "a.fieldOfASequence.track <> a_track and a.fieldOfASequence.sequence = "
                "a_track.sequence) IMPLIES raise IndividualOnTwoTracks"
            ),
        ),
        Clause.exception(
            "X2",
            errors.IndividualMergedOrDeleted,
            "The individual she chose is merged into another, or deleted (UC-48 E5, D-1015).",
            ocl=(
                "answer.individual->notEmpty() and (individuals[answer.individual].state = #Merged "
                "or individuals[answer.individual].state = #Deleted) IMPLIES raise "
                "IndividualMergedOrDeleted"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new answer exists.",
            ocl="new_answer.new_instance_of(Answer)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The answer records when she gave it.",
            ocl="new_answer^set_classificationTimestamp(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q3",
            "The answer names her as its author.",
            ocl="new_answer^add_classifiedBy(member)",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The answer belongs to the individual field of the animal.",
            ocl="new_answer^add_fieldOfASequence(individual_field)",
            guard=None,
        ),
        Clause.postcondition(
            "Q5",
            "The answer names the assignment it came through.",
            ocl="new_answer^add_assignment(assignmentFor(member, individual_field))",
            guard=None,
        ),
        Clause.postcondition(
            "Q6",
            "A not identifiable answer is an unknown, which for an expert is a vote.",
            ocl="answer.kind = #NotIdentifiable implies new_answer^set_answerKind(#Unknown)",
            guard="the answer is not identifiable",
        ),
        Clause.postcondition(
            "Q7",
            "A new individual exists, proposed and with no code yet.",
            ocl="answer.kind = #NewIndividual implies new_individual.new_instance_of(Individual)",
            guard="the answer proposes a new individual",
        ),
        Clause.postcondition(
            "Q8",
            "The proposed individual belongs to the species of the animal.",
            ocl=(
                "answer.kind = #NewIndividual implies "
                "new_individual^add_species(species_of_animal.finalFor)"
            ),
            guard="the answer proposes a new individual",
        ),
        Clause.postcondition(
            "Q9",
            "The answer names the individual of the catalogue, or the one it proposes.",
            ocl=(
                "if answer.kind = #NewIndividual then "
                "new_answer^add_namedIndividual(new_individual) else (answer.kind = "
                "#CatalogueIndividual implies "
                "new_answer^add_namedIndividual(individuals[answer.individual])) endif"
            ),
            guard="the answer names an individual",
        ),
        Clause.postcondition(
            "Q10",
            "The answer picks the views that show the marks best.",
            ocl="answer.views->forAll(m | new_answer^add_pickedViews(m))",
            guard="she picked views",
        ),
        Clause.postcondition(
            "Q11",
            "The answer keeps the flank that she marked on each view.",
            ocl="new_answer^set_viewFlanks(answer.flanks)",
            guard="she marked the flank of a view",
        ),
    ),
)

TestContract = CONTRACT.tests()
