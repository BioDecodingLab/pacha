"""The contract tests of get_computer_key_state, an operation of Synchronisation.

The operation returns the state of this computer's key: waiting, countersigned or rejected. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_computer_key_state",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A key with this identifier is registered on this computer (UC-44 E15.3).",
            ocl="ComputerKey.allInstances()->exists(k | k.computer_key = this_computer)",
            param="this_computer",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: state.",
            ocl=(
                "let k = ComputerKey.allInstances()->any(k | k.computer_key = this_computer) in if "
                "k.isRejected() then #rejected else if k.isCountersigned() then #countersigned "
                "else #waiting endif endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
