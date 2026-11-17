"""The contract tests of exclude_person_answers, an operation of Annotation.

The operation excludes from the consensus rule the answers that the person gave in the role she
loses; they stay in the history. The generator tools/contract_tests wrote this file from the
operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="exclude_person_answers",
    query=False,
    definitions=(
        Definition(
            "hers",
            ocl="answers[person]->select(a | a.authorRole = role and a.counted)",
            reads="own store, Person.observations, Answer.authorRole",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 V12.3).",
            ocl="PeopleView[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A person with this identifier exists in the organisation (UC-36 V12.3).",
            ocl="PeopleView[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P3",
            (
                "The role is expert or specialist, and the person gave at least one counted answer "
                "in it (UC-36 V12.1, UC-36 V12.2, D-914)."
            ),
            ocl="(role = #expert or role = #specialist) and hers->notEmpty()",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new discard exists over the answers she gave in that role.",
            ocl="new_discard.new_instance_of(Discard)",
            guard=None,
        ),
        Clause.postcondition(
            "Q2",
            "The discard names each answer that the person gave in the role.",
            ocl="new_discard^add_discardedAnswers(a)",
            guard="for each answer a of hers",
        ),
        Clause.postcondition(
            "Q3",
            "The discard records when the coordinator made it.",
            ocl="new_discard^set_discardedAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q4",
            "The discard keeps its reason: the person lost the role (UC-36 V12).",
            ocl="new_discard^set_reason('role removed')",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
