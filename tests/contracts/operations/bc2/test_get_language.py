"""The contract tests of get_language, an operation of Synchronisation.

The operation returns the interface language of the person. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_language",
    query=True,
    definitions=(
        Definition(
            "a_person",
            ocl="people[person]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[person]->notEmpty()",
            param="person",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: language.",
            ocl="people[person].language",
        ),
    ),
)

TestContract = CONTRACT.tests()
