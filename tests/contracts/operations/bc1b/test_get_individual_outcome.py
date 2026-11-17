"""The contract tests of get_individual_outcome, an operation of Annotation.

The operation shows her saved answer, the earlier answers with their comments, and the state of the
individual field under the consensus rule. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_individual_outcome",
    query=True,
    definitions=(
        Definition(
            "a_track",
            ocl="tracks[track]",
            reads="own store",
        ),
        Definition(
            "individual_field",
            ocl="a_track.fields->any(f | f.field.kind = #Individual)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the expert or specialist role "
                "(UC-48 pre)."
            ),
            ocl=(
                "PeopleView[member]->notEmpty() and PeopleView[member].rolesInForce->exists(r | r "
                "= #Expert or r = #Specialist)"
            ),
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A track with this identifier exists (UC-48 main.4).",
            ocl="tracks[track]->notEmpty()",
            param="track",
        ),
        Clause.precondition(
            "P3",
            "She saved an answer on the individual field of the animal (UC-48 main.4).",
            ocl="individual_field.observations->exists(o | o.classifiedBy = member)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: answer, earlier_answers, "
                "standing."
            ),
            ocl=(
                "Tuple{answer = answerView(individual_field.currentAnswerOf(member)), "
                "earlier_answers = individual_field.earlierAnswers(member), standing = "
                "individual_field.standing()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
