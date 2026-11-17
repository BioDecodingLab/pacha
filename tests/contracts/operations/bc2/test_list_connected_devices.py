"""The contract tests of list_connected_devices, an operation of Synchronisation.

The operation lists the computers connected to the person. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_connected_devices",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P2",
            "A computer key with this identifier is registered on this computer (UC-36 V6.1).",
            ocl="ComputerKey.allInstances()->exists(k | k.computer_key = this_computer)",
            param="this_computer",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: computer, name, in_use, "
                "last_synchronised, revoked, revoked_by, revoked_at."
            ),
            ocl=(
                "ComputerKey.allInstances()->select(k | k.person = person)->collect(k | "
                "Tuple{computer = k.computer, name = k.name, in_use = k.computer_key = "
                "this_computer, last_synchronised = k.lastSynchronised, revoked = k.revoked, "
                "revoked_by = k.revokedBy, revoked_at = k.revokedAt})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
