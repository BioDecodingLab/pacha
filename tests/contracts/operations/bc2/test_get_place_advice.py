"""The contract tests of get_place_advice, an operation of Synchronisation.

The operation returns the advice for the kind of place the founder picked. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_place_advice",
    query=True,
    clauses=(
        Clause.result(
            "The result holds the fields that its definition gives: kind, warnings.",
            ocl="PlaceAdvice.of(place_kind)",
        ),
    ),
)

TestContract = CONTRACT.tests()
