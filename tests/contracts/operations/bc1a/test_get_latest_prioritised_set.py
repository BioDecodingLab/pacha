"""The contract tests of get_latest_prioritised_set, an operation of Annotation.

The operation returns the prioritised set that the expert released last. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_latest_prioritised_set",
    query=True,
    definitions=(
        Definition(
            "latest",
            ocl=(
                "prioritisedSets->select(p | p.releasedBy.id = expert)->sortedBy(p | "
                "p.releasedAt)->last()"
            ),
            reads="own store, Person.setsReleased",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-20 main.4).",
            ocl="PeopleView[expert]->notEmpty()",
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "She has released at least one set (UC-20 main.4).",
            ocl="latest->notEmpty()",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: set, count, model, "
                "released_by, released_on."
            ),
            ocl=(
                "Tuple{set = latest.id, count = latest.size, model = "
                "ModelsView.summary(latest.rankedBy), released_by = "
                "PeopleView[latest.releasedBy.id].displayName, released_on = "
                "latest.releasedAt.date()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
