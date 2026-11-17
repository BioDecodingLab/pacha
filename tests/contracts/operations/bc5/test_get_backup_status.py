"""The contract tests of get_backup_status, an operation of MediaService.

The operation returns the verified copies of the deployment's media, each with its backup place and
the date it was verified. The generator tools/contract_tests wrote this file from the operation's
design contract, so a change of the contract reaches the file only through the generator; a coder's
pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_backup_status",
    query=True,
    definitions=(
        Definition(
            "a_places",
            ocl=(
                "backupPlaces->select(p | allMedia->exists(m | m.deployment = deployment and "
                "m.verifiedCopy->exists(c | c.backupPlaces = p)))"
            ),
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
        Clause.precondition(
            "P2",
            "A deployment with this identifier exists (UC-15 V1.1).",
            ocl="DeploymentView[deployment]->notEmpty()",
            param="deployment",
        ),
        Clause.result(
            "The result holds the fields that its definition gives: deployment, copies.",
            ocl=(
                "Tuple{deployment = deployment, copies = a_places->collect(p | Tuple{place = p.id, "
                "place_name = p.name, verified_on = verifiedOn(deployment, p)->collect(c | "
                "c.verifiedAt)->max(), files_verified = verifiedOn(deployment, p)->size()})}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
