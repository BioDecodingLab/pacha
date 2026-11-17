"""The contract tests of get_answer_holding_person_or_vehicle, an operation of Annotation.

The operation returns the current answer for the medium's sequence that holds a person or a vehicle
and so stops the lift, if any. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_answer_holding_person_or_vehicle",
    query=True,
    definitions=(
        Definition(
            "seq",
            ocl="MediaView.sequenceOf(medium)",
            reads="Media view, Sequence.media",
        ),
        Definition(
            "holding",
            ocl=(
                "answers->select(a | a.state = #Current and a.fieldOfASequence.sequence.id = seq "
                "and a.namesPersonOrVehicle())"
            ),
            reads="own store, FieldOfASequence.observations, Sequence.fields",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-11 V5.2).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            (
                "A medium with this identifier exists, read through the Media view (UC-11 V5.1, "
                "UC-11 V5.2)."
            ),
            ocl="MediaView[medium]->notEmpty()",
            param="medium",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: author, sequence, value, "
                "given_at."
            ),
            ocl=(
                "if holding->isEmpty() then None else holding->any(true)->collect(a | Tuple{author "
                "= a.classifiedBy.id, sequence = seq, value = a.valueName(), given_at = "
                "a.classificationTimestamp}) endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
