"""The contract tests of get_last_message, an operation of Annotation.

The operation returns the message that the author wrote last on the sequence. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_last_message",
    query=True,
    definitions=(
        Definition(
            "seq_fields",
            ocl="fields->select(f | f.sequence.id = sequence)",
            reads="own store, Sequence.fields",
        ),
        Definition(
            "mine",
            ocl="seq_fields->collect(f | f.messages)->select(m | m.author.id = author)",
            reads="own store, FieldOfASequence.messages, Person.messagesWritten",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-45 main.4, UC-45 E2.1).",
            ocl="PeopleView[author]->notEmpty()",
            param="author",
        ),
        Clause.precondition(
            "P2",
            (
                "A sequence with this identifier exists, read through the Media view (UC-45 "
                "main.4, UC-45 E2.1)."
            ),
            ocl="MediaView[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            "She wrote at least one message on the sequence (UC-45 main.4).",
            ocl="mine->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: message, author, "
                "author_role, written_at, field, text, text_erased, reference, addressed_to_me, "
                "waiting_to_be_sent."
            ),
            ocl="mine->sortedBy(m | m.writtenAt)->last().view(author)",
        ),
    ),
)

TestContract = CONTRACT.tests()
