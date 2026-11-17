"""The contract tests of get_reopened_fields_reminder, an operation of Annotation.

The operation returns the reminder that fields reopened and need a batch. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_reopened_fields_reminder",
    query=True,
    definitions=(
        Definition(
            "waiting",
            ocl=(
                "fieldsOfSequences->select(g | g.hasReopened() and not "
                "g.sequence.heldByOpenBatch())"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-06 V11.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: fields_waiting, surveys, "
                "cards, cause."
            ),
            ocl=(
                "if waiting->isEmpty() then None else Tuple{fields_waiting = waiting->size(), "
                "surveys = waiting.sequence.surveys, cards = waiting.sequence.cards, cause = "
                "reopenCause(waiting)} endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
