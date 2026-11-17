"""The contract tests of list_answered_doubts, an operation of Annotation.

The operation lists the annotator's flagged answers that now carry a reply. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_answered_doubts",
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
            "A person with this identifier exists in the organisation (UC-45 V3.1).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            (
                "She has flagged at least one answer; a flag whose field became Final with no "
                "reply is listed by list_unreplied_final_doubts instead (UC-45 V3.1, UC-45 E5)."
            ),
            ocl="flagged->notEmpty()",
            param=None,
        ),
        Clause.result(
            "The result holds the fields that its definition gives: sequence, field, station_code.",
            ocl=(
                "flagged->select(a | a.fieldOfASequence.state = #Final and "
                "a.fieldOfASequence.messages->exists(m | m <> a.doubt))->collect(a | "
                "Tuple{sequence = a.fieldOfASequence.sequence.id, field = "
                "a.fieldOfASequence.field.name, station_code = "
                "SurveyView.stationCode(a.fieldOfASequence.sequence.id)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
