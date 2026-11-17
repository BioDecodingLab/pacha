"""The contract tests of delete_individual, an operation of Annotation.

An expert deletes an individual that no sighting and no counting answer names; its record, versions
and code stay. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.annotation import errors
from pacha.annotation.service import Annotation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Annotation,
    operation="delete_individual",
    query=False,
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
        Clause.exception(
            "X1",
            errors.IndividualStillCounted,
            "A sighting, or an answer that still counts, names the individual (UC-49 E2, D-286).",
            ocl=(
                "an_individual.sightingCount > 0 or an_individual.observations->exists(o | "
                "o.oclIsKindOf(Answer) and o.counted) IMPLIES raise IndividualStillCounted"
            ),
        ),
        Clause.exception(
            "X2",
            errors.IndividualMergedOrDeleted,
            (
                "Another expert merged the individual into another, or deleted it, after she chose "
                "it (UC-48 E5, UC-49 E3)."
            ),
            ocl=(
                "an_individual.state = #Merged or an_individual.state = #Deleted IMPLIES raise "
                "IndividualMergedOrDeleted"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "The individual is marked deleted; its record, versions and code stay and its code "
                "is never given again (Object-Oriented Analysis and Design for Information "
                "Systems, §12.6.3, p. 232)."
            ),
            ocl="an_individual^set_deletedAt(TrustedClock.now())",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
