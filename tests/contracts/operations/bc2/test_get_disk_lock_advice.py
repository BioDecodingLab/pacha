"""The contract tests of get_disk_lock_advice, an operation of Synchronisation.

The operation returns the advice to lock the disk of this computer, if it is not locked. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_disk_lock_advice",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A key with this identifier is registered on this computer (UC-44 V7.1, UC-50 V3.1).",
            ocl="ComputerKey.allInstances()->exists(k | k.computer_key = this_computer)",
            param="this_computer",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: advice.",
            ocl=(
                "if DiskLockPort.isLocked(this_computer) then None else "
                "DiskLockAdvice.forThisSystem() endif"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
