"""The contract tests of revoke_computer_key, an operation of Synchronisation.

The coordinator revokes the key of one of the person's computers, lost, stolen or no longer hers.
The generator tools/contract_tests wrote this file from the operation's design contract, so a change
of the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="revoke_computer_key",
    query=False,
    definitions=(
        Definition(
            "a_key",
            ocl="ComputerKey.allInstances()->any(k | k.person = person and k.computer = computer)",
            reads="own store",
        ),
        Definition(
            "a_coordinator",
            ocl="people[coordinator]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[coordinator]->notEmpty()",
            param="coordinator",
        ),
        Clause.precondition(
            "P2",
            "A person with this identifier exists in the organisation (UC-36 pre).",
            ocl="people[person]->notEmpty()",
            param="person",
        ),
        Clause.precondition(
            "P3",
            "A computer with this identifier is connected to the person (UC-36 V4.1).",
            ocl="a_key->notEmpty()",
            param="computer",
        ),
        Clause.precondition(
            "P4",
            "The actor holds the coordinator role in force (UC-36 V4.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The key of the computer is revoked; the envelope of the record names the "
                "coordinator and the time (D-580). Answers signed before stay valid and later ones "
                "are rejected (D-361, D-600)."
            ),
            ocl="a_key^set_revoked(true)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
