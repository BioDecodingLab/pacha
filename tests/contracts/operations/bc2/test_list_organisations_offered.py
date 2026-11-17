"""The contract tests of list_organisations_offered, an operation of Synchronisation.

The operation lists the organisations that the person may still join. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="list_organisations_offered",
    query=True,
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-44 pre).",
            ocl="people[person]->notEmpty()",
            param="person",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: organisation, name, shared_by.",
            ocl=(
                "StorageProviderPort.foldersSharedWith(storage_account_of(person))->select(f | "
                "f.hasValidFounderSignature() and not people->exists(p | p.organisation.id = "
                "f.organisation and p.id = person))->collect(f | Tuple{organisation = "
                "f.organisation, name = f.name, shared_by = f.sharedBy})"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
