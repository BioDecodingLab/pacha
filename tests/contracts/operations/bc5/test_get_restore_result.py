"""The contract tests of get_restore_result, an operation of MediaService.

The operation returns the files that the restore copied back, skipped and failed. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="get_restore_result",
    query=True,
    definitions=(
        Definition(
            "a_place",
            ocl="backupPlaces[request.backup]",
            reads="own store",
        ),
        Definition(
            "wanted",
            ocl=(
                "if request.deployment->isEmpty() then allMedia else allMedia->select(m | "
                "m.deployment = request.deployment) endif"
            ),
            reads="own store",
        ),
        Definition(
            "restoredMedia",
            ocl="wanted->select(m | BackupDestination.restoredInRun(a_place, m))",
            reads="own store and the backup place",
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
            (
                "The backup place, when named, and the deployment, when named, exist (UC-14 V5.2, "
                "UC-15 V5.4)."
            ),
            ocl=(
                "(request.backup->isEmpty() or backupPlaces[request.backup]->notEmpty()) and "
                "(request.deployment->isEmpty() or DeploymentView[request.deployment]->notEmpty())"
            ),
            param="request",
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: restored, skipped_erased, "
                "failed, coordinators_part_restored, estimated_time."
            ),
            ocl=(
                "Tuple{restored = restoredMedia->collect(m | Tuple{file_name = m.fileName, folder "
                "= folderOf(m), in_recycle_bin = (m.fileState = #inTheRecycleBin)}), "
                "skipped_erased = wanted->select(m | m.fileState = #erased)->collect(m | "
                "Tuple{file_name = m.fileName, erased_mark = erasedMark(m)}), failed = "
                "wanted->select(m | m.fileState <> #available and m.fileState <> "
                "#erased)->collect(m | Tuple{file_name = m.fileName, card = m.card.label}), "
                "coordinators_part_restored = BackupDestination.coordinatorsPartRestored(a_place), "
                "estimated_time = BackupDestination.estimate(a_place)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
