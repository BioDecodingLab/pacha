"""The contract tests of get_anonymisation_warning, an operation of Synchronisation.

The operation returns what anonymising the person would remove. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.synchronisation.service import Synchronisation
from tests.contracts.operations.contract import Clause, Contract

CONTRACT = Contract(
    service=Synchronisation,
    operation="get_anonymisation_warning",
    query=True,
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
            "The person is inactive (UC-36 E7).",
            ocl="people[person].status = #Inactive",
            param=None,
        ),
        Clause.precondition(
            "P4",
            "The actor holds the coordinator role in force (UC-36 main-update.1).",
            ocl="people[coordinator].rolesInForce()->includes(#coordinator)",
            param=None,
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: effects, "
                "backups_holding_files."
            ),
            ocl=(
                "Tuple{effects = anonymisationEffects(), backups_holding_files = "
                "BackupView.holdingPersonFiles(person)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
