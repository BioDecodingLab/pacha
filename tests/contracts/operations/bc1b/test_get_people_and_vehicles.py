"""The contract tests of get_people_and_vehicles, an operation of Annotation.

The operation returns how many people and vehicles the tracks of the field's sequence show, and its
media that stay not public. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_people_and_vehicles",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fieldsOfSequences[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "the_media",
            ocl="MediaView.mediaOf(a_field.sequence)",
            reads="BC5 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or the specialist role "
                "(UC-16 pre, UC-16 V8.2)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Specialist)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A field of a sequence with this identifier exists (UC-16 pre, UC-16 V8.2).",
            ocl="fieldsOfSequences[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: people, vehicles, "
                "media_not_public."
            ),
            ocl=(
                "Tuple{people = a_field.sequence.tracks->select(t | t.kind = #person)->size(), "
                "vehicles = a_field.sequence.tracks->select(t | t.kind = #vehicle)->size(), "
                "media_not_public = notPublicMarks->select(k | the_media->includes(k.medium) and "
                "not k.lifted)->collect(k | k.medium.id)->asSet()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
