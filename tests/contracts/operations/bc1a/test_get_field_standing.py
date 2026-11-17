"""The contract tests of get_field_standing, an operation of Annotation.

The operation returns the state of the track's individual field. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_field_standing",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields->select(f | f.track.id = track and f.field.isIndividualField())->any(true)",
            reads="own store, ObservationField.fieldsOfSequences, Track.fields",
        ),
        Definition(
            "her_answer",
            ocl=(
                "a_field.observations->select(o | o.oclIsKindOf(Answer) and o.classifiedBy.id = "
                "member)->any(true)"
            ),
            reads="own store, FieldOfASequence.observations, Person.observations",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-48 E3.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A track with this identifier exists in Annotation's store and has an individual "
                "field (UC-48 E3.1)."
            ),
            ocl="tracks[track]->notEmpty() and a_field->notEmpty()",
            param="track",
        ),
        Clause.precondition(
            "P3",
            "She has saved her own answer on the individual field (UC-48 E3.1).",
            ocl="her_answer->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: state, options, lead, "
                "lead_needed, still_needs."
            ),
            ocl=(
                "Tuple{state = a_field.state, options = a_field.optionPoints(), lead = "
                "a_field.lead, lead_needed = a_field.leadNeeded(), still_needs = "
                "a_field.stillNeeds()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
