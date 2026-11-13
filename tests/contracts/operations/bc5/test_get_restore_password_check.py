"""The contract tests of get_restore_password_check, an operation of MediaService.

The operation returns whether the password opens the coordinators' part of the backup that the
restore reads. The generator tools/contract_tests wrote this file from the operation's design
contract, so a change of the contract reaches the file only through the generator; a coder's pull
request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_restore_password_check",
    query=True,
    definitions=(
        Definition(
            "a_place",
            ocl="backupPlaces[request.backup]",
            reads="own store",
        ),
        Definition(
            "an_organisation",
            ocl="OrganisationView.current()",
            reads="BC2 view",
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
        Clause.precondition(
            "P2",
            "The backup place, when named, and the deployment, when named, exist (UC-15 E6.1).",
            ocl=(
                "(request.backup->isEmpty() or backupPlaces[request.backup]->notEmpty()) and "
                "(request.deployment->isEmpty() or DeploymentView[request.deployment]->notEmpty())"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: opens_coordinators_part, "
                "password_given_on."
            ),
            ocl=(
                "Tuple{opens_coordinators_part = BackupDestination.opensCoordinatorsPart(a_place, "
                "backup_password), password_given_on = an_organisation.givenOn}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
