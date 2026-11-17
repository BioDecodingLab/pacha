"""The contract tests of get_individual_use, an operation of Annotation.

The operation counts the sightings and the answers that still count and name an individual. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="get_individual_use",
    query=True,
    definitions=(
        Definition(
            "an_individual",
            ocl="individuals[individual]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists and holds the expert role (UC-49 pre).",
            ocl=(
                "PeopleView[expert]->notEmpty() and PeopleView[expert].rolesInForce->exists(r | r "
                "= #Expert)"
            ),
            param="expert",
        ),
        Clause.precondition(
            "P2",
            "An individual with this identifier exists in the catalogue (UC-49 main-delete.1).",
            ocl="individuals[individual]->notEmpty()",
            param="individual",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: sightings, answers_that_count.",
            ocl=(
                "Tuple{sightings = an_individual.sightingCount, answers_that_count = "
                "an_individual.observations->select(o | o.oclIsKindOf(Answer) and "
                "o.counted)->size()}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
