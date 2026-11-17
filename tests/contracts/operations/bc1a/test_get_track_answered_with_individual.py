"""The contract tests of get_track_answered_with_individual, an operation of Annotation.

The operation returns the other track of the same sequence on which the person's own answers name
the individual. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_track_answered_with_individual",
    query=True,
    definitions=(
        Definition(
            "a_track",
            ocl="tracks[track]",
            reads="own store",
        ),
        Definition(
            "others",
            ocl=(
                "answers[member]->select(a | a.fieldOfASequence.track.sequence = a_track.sequence "
                "and a.fieldOfASequence.track <> a_track and a.namedIndividual.id = individual)"
            ),
            reads="own store, Person.observations, Track.fields, Individual.observations",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-48 E4.1).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A track with this identifier exists in Annotation's store (UC-48 E4.1).",
            ocl="a_track->notEmpty()",
            param="track",
        ),
        Clause.precondition(
            "P3",
            "An individual with this identifier exists in Annotation's store (UC-48 E4.1).",
            ocl="individuals[individual]->notEmpty()",
            param="individual",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: result.",
            ocl=(
                "if others->isEmpty() then None else others->any(true).fieldOfASequence.track.id "
                "endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
