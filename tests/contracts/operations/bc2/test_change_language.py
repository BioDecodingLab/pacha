"""The contract tests of change_language, an operation of Synchronisation.

The person chooses Spanish or English from her own record. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="change_language",
    query=False,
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
        Clause.postcondition(
            "Q1",
            (
                "The person has the language she chose; PACHA shows in it from then on (UC-36 "
                "V8.2; D-775)."
            ),
            ocl="a_person^set_language(language)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
