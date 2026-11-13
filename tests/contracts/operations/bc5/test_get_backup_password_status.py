"""The contract tests of get_backup_password_status, an operation of MediaService.

The operation returns whether a backup password is set. The generator tools/contract_tests wrote
this file from the operation's design contract, so a change of the contract reaches the file only
through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_backup_password_status",
    query=True,
    definitions=(
        Definition(
            "a_password",
            ocl="MediaService.find_backup_password()",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-15 pre, "
                "QA-5, D-392)."
            ),
            ocl=(
                "PeopleView[coordinator]->notEmpty() and "
                "PeopleView[coordinator].rolesInForce->includes(#Coordinator)"
            ),
            param="coordinator",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: accepted, given_on.",
            ocl="Tuple{accepted = a_password->notEmpty(), given_on = a_password.givenOn}",
        ),
    ),
)

TestContract = CONTRACT.tests()
