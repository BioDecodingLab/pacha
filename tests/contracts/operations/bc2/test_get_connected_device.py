"""The contract tests of get_connected_device, an operation of Synchronisation.

The operation returns one computer connected to the person, with its last synchronisation and
revocation. The generator tools/contract_tests wrote this file from the operation's design contract,
so a change of the contract reaches the file only through the generator; a coder's pull request
never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_connected_device",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P3",
            "A computer with this identifier is connected to the person (UC-36 V4.2, UC-36 V6.4).",
            ocl=(
                "ComputerKey.allInstances()->exists(k | k.person = person and k.computer = "
                "computer)"
            ),
            param="computer",
        ),
        Clause.precondition(
            "P4",
            "A computer key with this identifier is registered on this computer (UC-36 V6.4).",
            ocl="ComputerKey.allInstances()->exists(k | k.computer_key = this_computer)",
            param="this_computer",
        ),
        Clause.precondition(
            "P5",
            "The member is a coordinator, or is the person herself (UC-36 V4.2, UC-36 V6.4).",
            ocl="member = person or people[member].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: computer, name, in_use, "
                "last_synchronised, revoked, revoked_by, revoked_at."
            ),
            ocl=(
                "let k = ComputerKey.allInstances()->any(k | k.person = person and k.computer = "
                "computer) in Tuple{computer = k.computer, name = k.name, in_use = k.computer_key "
                "= this_computer, last_synchronised = k.lastSynchronised, revoked = k.revoked, "
                "revoked_by = k.revokedBy, revoked_at = k.revokedAt}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
