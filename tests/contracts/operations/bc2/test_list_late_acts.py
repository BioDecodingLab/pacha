"""The contract tests of list_late_acts, an operation of Synchronisation.

The operation gives a coordinator what arrived too late, and what a coordinator discarded, by
author, batch and reason, so that she decides each group in one act. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_late_acts",
    query=True,
    definitions=(
        Definition(
            "refused_too_late",
            ocl="RefusedAct.allInstances()->select(r | r.coordinatorMayCount)",
            reads="own store",
        ),
        Definition(
            "answers_not_counted",
            ocl=(
                "AnswerView.allInstances()->select(a | not a.counted and not "
                "a.arrivedAfterAuthorWasReplaced and a.notCountedReason <> "
                "#namedAnIndividualOfACorrectedSpecies)"
            ),
            reads="BC1 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the coordinator role (CE-7, D-190).",
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: author, author_name, "
                "batch, reason, left, acts."
            ),
            ocl=(
                "refused_too_late->union(answers_not_counted)->select(a | not "
                "a.countedByADecision)->groupBy(a | Tuple{author = a.author, batch = a.batch, "
                "reason = a.reason, left = a.left})->collect(g | Tuple{author = g.author, "
                "author_name = g.author.fullName, batch = g.batch, reason = g.reason, left = "
                "g.left, acts = g.acts->sortedBy(a | a.arrivedAt)})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
