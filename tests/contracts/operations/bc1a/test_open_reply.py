"""The contract tests of open_reply, an operation of Annotation.

The operation records when the annotator opened the reply to her doubt, which closes her answers on
that sequence. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="open_reply",
    query=False,
    definitions=(
        Definition(
            "flagged",
            ocl=(
                "answers[annotator]->select(a | a.flagged and a.fieldOfASequence.sequence.id = "
                "sequence and a.fieldOfASequence.state = #Final and a.replyOpenedAt->isEmpty())"
            ),
            reads="own store, Person.observations, FieldOfASequence.observations, Answer.doubt",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 V3.2).",
            ocl="PeopleView[annotator]->notEmpty()",
            param="annotator",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists, read through the Media view (UC-45 V3.2).",
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "She has a flagged answer on the sequence whose field is Final and carries a reply "
                "(UC-45 V3.1, UC-45 V3.2)."
            ),
            ocl="flagged->notEmpty()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "The answer records when she opened the reply, so her answers on the sequence close.",
            ocl="a^set_replyOpenedAt(TrustedClock.now())",
            guard="for each answer a in flagged",
        ),
    ),
)

TestContract = CONTRACT.tests()
