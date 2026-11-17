"""The contract tests of restore_from_backup, an operation of MediaService.

The coordinator restores the media and the record files of a backup into their folders of the cloud
store, one deployment or everything, and PACHA checks each file as it comes back. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media import errors
from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="restore_from_backup",
    query=False,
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
            "restorable",
            ocl=(
                "wanted->select(m | m.verifiedCopy->exists(c | c.countsAsVerified and m.fileState "
                "<> #erased) and restoredCheck(m) = m.fingerprint)"
            ),
            reads="the place and the cloud store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-14 pre, "
                "QA-5, D-392, UC-15 V5.3)."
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
                "The backup place, when named, and the deployment, when named, exist (UC-15 V5.1, "
                "UC-14 V5.1)."
            ),
            ocl=(
                "(request.backup->isEmpty() or a_place->notEmpty()) and "
                "(request.deployment->isEmpty() or DeploymentView[request.deployment]->notEmpty())"
            ),
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "The password, when given, opens the coordinators' part of the backup. She may "
                "give none, because it is lost, and then the restore leaves that part out (UC-15 "
                "E6, UC-15 E6.1, UC-15 E6.3)."
            ),
            ocl=(
                "backup_password->isEmpty() or BackupDestination.opensCoordinatorsPart(a_place, "
                "backup_password)"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.NoRoomOnDestination,
            "The cloud store lacks the room for what the restore needs (UC-15 E1, UC-15 V5.2).",
            ocl=(
                "RestorePlan.free_space < RestorePlan.record_files.total_size + "
                "RestorePlan.deployments->collect(d | d.total_size)->sum() IMPLIES raise "
                "NoRoomOnDestination"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "A medium that was unverified or unreadable is available again once its restored "
                "file matches its fingerprint (UC-14 V5.2; D-584)."
            ),
            ocl="m^set_fileState(#available)",
            guard="for each m of restorable with fileState unverified or unreadable",
        ),
        Clause.postcondition(
            "Q2",
            "The medium records when it became available again.",
            ocl="m^set_fileStateSince(TrustedClock.now())",
            guard="for each m of restorable with fileState unverified or unreadable",
        ),
    ),
)

TestContract = CONTRACT.tests()
