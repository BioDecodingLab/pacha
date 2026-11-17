"""The contract tests of countersign_key_registration, an operation of Synchronisation.

The first coordinator's computer that receives a new key registration countersigns it, so every
computer trusts the key. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Synchronisation,
    operation="countersign_key_registration",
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
            (
                "The registration was written by the storage account that is the contact in the "
                "person file in the coordinators' folder, or, on a network drive, proves that its "
                "author knows her PACHA password (UC-44 E15, UC-10 E15, D-954)."
            ),
            ocl="RegistrationProof.holds(a_new_key)",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "The key registration carries the countersignature of the coordinator's key; every "
                "computer trusts the key from it, never from the storage account that wrote it "
                "(D-954)."
            ),
            ocl=(
                "new_countersignature.new_instance_of(Countersignature) and "
                "new_countersignature^add_key(a_new_key) and "
                "new_countersignature^add_signedBy(a_signer)"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
