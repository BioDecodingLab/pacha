"""The contract tests of get_answered_field, an operation of Annotation.

The operation returns a field after the person answered it: outcome, proposals, earlier answers and
conversation. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_answered_field",
    query=True,
    definitions=(
        Definition(
            "a_field",
            ocl="fields[field_of_a_sequence]",
            reads="own store",
        ),
        Definition(
            "her_answer",
            ocl=(
                "a_field.observations->select(o | o.oclIsKindOf(Answer) and o.classifiedBy.id = "
                "member)->any(true)"
            ),
            reads="own store, FieldOfASequence.observations, Person.observations",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-16 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "A field of a sequence with this identifier exists in Annotation's store (UC-16 "
                "main.3, UC-16 main.4)."
            ),
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "She has saved her own answer on the field, because the earlier answers, the "
                "proposals and the conversation stay hidden until she answers (UC-16 main.2, UC-16 "
                "main.4)."
            ),
            ocl="her_answer->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: outcome, proposals, "
                "earlier_answers, conversation, sequences_left."
            ),
            ocl=(
                "Tuple{outcome = a_field.outcomeFor(member), proposals = "
                "a_field.observations->select(o | o.oclIsKindOf(Proposal))->collect(p | p.view()), "
                "earlier_answers = a_field.observations->select(o | o.oclIsKindOf(Answer) and "
                "o.classifiedBy.id <> member)->collect(a | a.view()), conversation = "
                "a_field.messages->select(m | m.readableBy(member))->collect(m | m.view()), "
                "sequences_left = a_field.sequence.sequencesLeftFor(member)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
