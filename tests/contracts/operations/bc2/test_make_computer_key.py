"""The contract tests of make_computer_key, an operation of Synchronisation.

After a restore or a copy, the computer makes a new key, registers it under the person's record and
tells the coordinators. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="make_computer_key",
    query=False,
    definitions=(
        Definition(
            "a_member",
            ocl="people[member]",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-10 pre).",
            ocl="people[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            (
                "This computer found, before it sent, a record file of its key that it does not "
                "remember sending, and she confirmed the new key (UC-10 E12.1, UC-10 E12.2)."
            ),
            ocl="KeyFilesNotRemembered.raisedFor(thisKey) and confirmed",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "This computer has a new signing key registered under her person (D-361).",
            ocl="new_key.new_instance_of(ComputerKey) and new_key^add_person(a_member)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
