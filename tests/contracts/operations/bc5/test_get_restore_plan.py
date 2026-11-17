"""The contract tests of get_restore_plan, an operation of MediaService.

The operation returns the files that the restore would copy back. The generator tools/contract_tests
wrote this file from the operation's design contract, so a change of the contract reaches the file
only through the generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_restore_plan",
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
        Definition(
            "wanted",
            ocl=(
                "if request.deployment->isEmpty() then DeploymentView.all() else "
                "Set{DeploymentView[request.deployment]} endif"
            ),
            reads="BC4 view",
        ),
        Definition(
            "restorableOf(d)",
            ocl=(
                "allMedia->select(m | m.deployment = d.id and m.fileState <> #erased and "
                "m.verifiedCopy->exists(c | c.countsAsVerified))"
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
            "The backup place, when named, and the deployment, when named, exist (UC-15 V5.1).",
            ocl=(
                "(request.backup->isEmpty() or backupPlaces[request.backup]->notEmpty()) and "
                "(request.deployment->isEmpty() or DeploymentView[request.deployment]->notEmpty())"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: deployments, record_files, "
                "free_space, password_given_on."
            ),
            ocl=(
                "Tuple{deployments = wanted->collect(d | Tuple{deployment = d.id, code = d.code, "
                "file_count = restorableOf(d)->size(), total_size = restorableOf(d)->collect(m | "
                "m.sizeBytes)->sum()}), record_files = recordFilesNoComputerHolds(a_place), "
                "free_space = CloudStore.freeSpace(), password_given_on = an_organisation.givenOn}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
