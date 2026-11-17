"""The contract tests of get_last_synchronisation_time, an operation of Synchronisation.

The operation returns when this computer last synchronised, if it ever did. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_last_synchronisation_time",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A key with this identifier is registered on this computer (UC-42 E2.1).",
            ocl="ComputerKey.allInstances()->exists(k | k.computer_key = this_computer)",
            param="this_computer",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: time.",
            ocl=(
                "let s = ExchangeLog.lastSuccess() in if s->isEmpty() then None else "
                "s.synchronisedAt endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
