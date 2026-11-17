"""The contract tests of list_answers_on_field, an operation of Annotation.

The operation lists the answers given on the field, each with its author and standing. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="list_answers_on_field",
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
            "A person with this identifier exists in the organisation (UC-18 main.2).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            (
                "A field of a sequence with this identifier exists in Annotation's store (UC-18 "
                "main.2)."
            ),
            ocl="fields[field_of_a_sequence]->notEmpty()",
            param="field_of_a_sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "She has saved her own answer on the field, because the earlier answers, the "
                "proposals and the conversation stay hidden until she answers (UC-18 main.2)."
            ),
            ocl="her_answer->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: author, author_role, kind, "
                "value, rank, count, comment, tracks, flagged, doubt, counted_as_vote, points, "
                "not_blind."
            ),
            ocl=(
                "a_field.observations->select(o | o.oclIsKindOf(Answer))->collect(a | Tuple{author "
                "= PeopleView[a.classifiedBy.id].displayName, author_role = a.authorRole, kind = "
                "a.answerKind, value = a.valueName(), rank = a.rank(), count = a.numberValue, "
                "comment = a.comment, tracks = a.trackSummaries(), flagged = a.flagged, doubt = "
                "a.doubtOf(), counted_as_vote = a.counted and not a.flagged, points = a.points(), "
                "not_blind = a.notBlind})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
