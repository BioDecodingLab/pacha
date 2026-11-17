"""The contract tests of get_reading_barrier, an operation of Annotation.

The operation returns why the addressed person cannot read the message. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_reading_barrier",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields->select(g | g.sequence.id = sequence and g.field.id = field)->any(true)",
            reads="own store, Sequence.fields, ObservationField.fieldsOfSequences",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 E3.1).",
            ocl="PeopleView[author]->notEmpty()",
            param="author",
        ),
        Clause.precondition(
            "P2",
            "A person with this identifier exists in the organisation (UC-45 E3.1).",
            ocl="PeopleView[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P3",
            "A sequence with this identifier exists, read through the Media view (UC-45 E3.1).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P4",
            "The observation field exists and the sequence has a field of it (UC-45 E3.1).",
            ocl="a_field->notEmpty()",
            param="field",
        ),
        Clause.precondition(
            "P5",
            "The person named cannot read the messages about the field (UC-45 E3.1).",
            ocl="a_field.readingBarrierFor(person)->notEmpty()",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: person, reason.",
            ocl=(
                "Tuple{person = PeopleView[person].displayName, reason = "
                "a_field.readingBarrierFor(person)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
