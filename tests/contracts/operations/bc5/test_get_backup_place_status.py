"""The contract tests of get_backup_place_status, an operation of MediaService.

The operation returns the backup places that hold the deployment's media, and whether each can be
reached. The generator tools/contract_tests wrote this file from the operation's design contract, so
a change of the contract reaches the file only through the generator; a coder's pull request never
changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_backup_place_status",
    query=True,
    definitions=(
        Definition(
            "a_place",
            ocl=(
                "backupPlaces->select(p | not p.lost and allMedia->exists(m | m.deployment = "
                "deployment and m.verifiedCopy->exists(c | c.backupPlaces = p and "
                "c.countsAsVerified)))->any(true)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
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
            "A deployment with this identifier exists (UC-14 E15.1).",
            ocl="DeploymentView[deployment]->notEmpty()",
            param="deployment",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: place, reachable.",
            ocl="Tuple{place = a_place.name, reachable = BackupDestination.connected(a_place)}",
        ),
    ),
)

TestContract = CONTRACT.tests()
