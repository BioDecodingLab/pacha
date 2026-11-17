"""The contract tests of reject_key_registration, an operation of Synchronisation.

The first coordinator's computer that receives a key registration refuses to countersign it and says
why. The generator tools/contract_tests wrote this file from the operation's design contract, so a
change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="reject_key_registration",
    query=False,
    definitions=(
        Definition(
            "a_new_key",
            ocl="ComputerKey.allInstances()->any(k | k.computer_key = computer_key)",
            reads="own store",
        ),
        Definition(
            "a_signer",
            ocl="ComputerKey.allInstances()->any(k | k.computer_key = coordinator_computer)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A trusted key of an active coordinator has this identifier on this computer "
                "(UC-10 V6.1, UC-10 E30, UC-44 main.4)."
            ),
            ocl="a_signer->notEmpty() and a_signer.trusted()",
            param="coordinator_computer",
        ),
        Clause.precondition(
            "P2",
            (
                "A key registration with this identifier waits on this computer (UC-10 V6.1, UC-44 "
                "main.4)."
            ),
            ocl="a_new_key->notEmpty()",
            param="computer_key",
        ),
        Clause.precondition(
            "P3",
            "The reason is not empty (UC-10 V6.1, UC-44 E15.1).",
            ocl="reason <> ''",
            param="reason",
        ),
        Clause.postcondition(
            "Q1",
            (
                "The key registration is marked rejected with its reason; every computer applies "
                "nothing from the files the key signs (UC-10 E15)."
            ),
            ocl=(
                "new_rejection.new_instance_of(RegistrationRejection) and "
                "new_rejection^add_key(a_new_key) and new_rejection^add_signedBy(a_signer) and "
                "new_rejection^set_reason(reason)"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
