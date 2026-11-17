"""The contract tests of list_conversation_messages, an operation of Annotation.

The operation lists the messages on a field with their authors and times. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_conversation_messages",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-52 V7.1).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A field of a sequence with this identifier exists in Annotation's store (UC-52 V7.1).",
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "She may read the messages about the field. A coordinator who is also an expert "
                "reads a field not yet Final only after she showed it. A sequence she still has to "
                "answer in a batch she holds stays hidden until she answered it or showed it "
                "(UC-52 V7.2, UC-45 main.1, D-744, D-1018)."
            ),
            ocl="a_field.readableBy(coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: author, role, sent_at, "
                "field, instant, text, erased, escalated_from, holder."
            ),
            ocl=(
                "a_field.messages->sortedBy(m | m.writtenAt)->collect(m | Tuple{author = "
                "m.author.id, role = m.authorRole, sent_at = m.writtenAt, field = "
                "a_field.field.id, instant = m.instant, text = if m.erased then None else m.text "
                "endif, erased = m.erased, escalated_from = m.escalation.assignedBy.id, holder = "
                "m.escalation.holder.id})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
