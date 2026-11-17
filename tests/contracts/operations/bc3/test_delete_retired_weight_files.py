"""The contract tests of delete_retired_weight_files, an operation of Models.

A PACHA whose account may delete the file removes for good, from the cloud store, the file of every
retired weights, and shows the space freed. The generator tools/contract_tests wrote this file from
the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.models.service import Models
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=Models,
    operation="delete_retired_weight_files",
    query=False,
    definitions=(
        Definition(
            "retiredWeights",
            ocl="models->select(m | m.weightsRetired and cloudFileExists(m))",
            reads="own store and BC2 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists (UC-27 V2).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "The person's storage account may delete files in the cloud store (UC-27 V2.1).",
            ocl="StorageAccountView[member].mayDelete",
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A record exists for each retired weights file that the cloud store no longer holds.",
            ocl=(
                "retiredWeights->forAll(m | new_gone.new_instance_of(FileDeletedForGood) and "
                "new_gone^set_model(m) and new_gone^set_deleted_by(member) and "
                "new_gone^set_deleted_at(TrustedClock.now()))"
            ),
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
