"""The contract tests of list_unreplied_final_doubts, an operation of Annotation.

The operation lists the annotator's flagged answers on fields that became Final before a reply came.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_unreplied_final_doubts",
    query=True,
    definitions=(
        Definition(
            "flagged",
            ocl="answers[annotator]->select(a | a.flagged)",
            reads="own store, Person.observations, Answer.doubt",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 E5.1).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: sequence, field, station_code.",
            ocl=(
                "flagged->select(a | a.fieldOfASequence.state = #Final and "
                "a.fieldOfASequence.messages->forAll(m | m = a.doubt))->collect(a | Tuple{sequence "
                "= a.fieldOfASequence.sequence.id, field = a.fieldOfASequence.field.name, "
                "station_code = SurveyView.stationCode(a.fieldOfASequence.sequence.id)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
