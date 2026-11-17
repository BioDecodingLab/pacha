"""The contract tests of disconnect_computer, an operation of Synchronisation.

The person disconnects one of her own computers, lost, stolen or no longer hers. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="disconnect_computer",
    query=False,
    definitions=(
        Definition(
            "a_key",
            ocl="ComputerKey.allInstances()->any(k | k.person = person and k.computer = computer)",
            reads="own store",
        ),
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
        Clause.precondition(
            "P2",
            "A computer with this identifier is connected to the person (UC-36 V6.3).",
            ocl="a_key->notEmpty()",
            param="computer",
        ),
        Clause.precondition(
            "P3",
            (
                "A computer key with this identifier is registered for the person on this computer "
                "(UC-36 V6.3)."
            ),
            ocl=(
                "ComputerKey.allInstances()->exists(k | k.person = person and k.computer_key = "
                "this_computer)"
            ),
            param="this_computer",
        ),
        Clause.precondition(
            "P4",
            "The computer to disconnect is not the computer she is using (UC-36 E11).",
            ocl="a_key.computer_key <> this_computer",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The computer's key in this organisation is revoked, signed by her (UC-36 V6.4; "
                "D-600, D-885)."
            ),
            ocl="a_key^set_revoked(true)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
