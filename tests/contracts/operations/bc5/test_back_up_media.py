"""The contract tests of back_up_media, an operation of MediaService.

The coordinator copies the media of deployments or cards to a backup place, or verifies the copies
already there, or brings the place up to date, and records a verified copy of each medium. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media import errors
from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="back_up_media",
    query=False,
    definitions=(
        Definition(
            "a_place",
            ocl="backupPlaces[request.backup_place]",
            reads="own store",
        ),
        Definition(
            "chosen_media",
            ocl=(
                "if request.every_card_not_backed_up then allMedia->select(m | not "
                "m.card.backedUp) else allMedia->select(m | request.cards->includes(m.card) or "
                "request.deployments->includes(m.deployment)) endif"
            ),
            reads="own store",
        ),
        Definition(
            "verified",
            ocl="chosen_media->select(m | checkedOn(a_place, m) = m.fingerprint)",
            reads="the place",
        ),
        Definition(
            "a_copy",
            ocl="verified->collect(m | m.verifiedCopy->select(c | c.backupPlaces = a_place))",
            reads="own store",
        ),
        Definition(
            "erased_here",
            ocl="chosen_media->select(m | m.fileState = #erased)",
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            (
                "A person with this identifier exists and holds the coordinator role (UC-15 pre, "
                "QA-5, D-392, UC-15 main.3)."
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
                "Every deployment and card of the request exists, and so does the backup place "
                "(UC-15 main.1, UC-15 main.3)."
            ),
            ocl=(
                "request.deployments->forAll(d | DeploymentView[d]->notEmpty()) and "
                "request.cards->forAll(c | cards[c]->notEmpty()) and a_place->notEmpty()"
            ),
            param="request",
        ),
        Clause.precondition(
            "P3",
            (
                "The place is a disk or an account that the organisation owns, not on the same "
                "disk as the local store nor in the cloud store or its account (UC-15 E4, UC-15 "
                "E5, UC-15 V2.1)."
            ),
            ocl="BackupDestination.problem(a_place)->isEmpty()",
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "The coordinators' backup password is set, since the coordinators' part of the "
                "backup is locked with it (UC-15 V8.1, UC-15 main.4)."
            ),
            ocl="BackupDestination.passwordStatus().accepted",
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "The place holds no verified copy of the deployments when it is a second backup "
                "elsewhere (UC-15 V2.2, UC-15 V1.3)."
            ),
            ocl=(
                "request.verify_again or not chosen_media->forAll(m | m.verifiedCopy->exists(c | "
                "c.backupPlaces = a_place and c.countsAsVerified))"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.NoRoomOnDestination,
            "The place lacks the room for what the backup copies (UC-15 E1, UC-15 E1.1).",
            ocl=(
                "BackupPlaceView.free_space < BackupPlan.total_size IMPLIES raise "
                "NoRoomOnDestination"
            ),
        ),
        Clause.postcondition(
            "Q1",
            (
                "Each medium whose copy on the place passed its check is held by that place (UC-15 "
                "main.4; D-584)."
            ),
            ocl="m^add_backupPlaces(a_place)",
            guard="for each m of verified without a copy on a_place",
        ),
        Clause.postcondition(
            "Q2",
            (
                "A verified copy exists for the medium on the place (association class of "
                "Media.backupPlaces)."
            ),
            ocl="new_copy.new_instance_of(VerifiedCopy)",
            guard="for each m of verified without a copy on a_place",
        ),
        Clause.postcondition(
            "Q3",
            "The copy records the date it was verified (UC-15 main.4; D-371).",
            ocl="new_copy^set_verifiedAt(TrustedClock.now())",
            guard="for each m of verified without a copy on a_place",
        ),
        Clause.postcondition(
            "Q4",
            (
                "A copy checked again is shown verified with the new date, and no medium is copied "
                "again (UC-15 V1.3)."
            ),
            ocl="c^set_verifiedAt(TrustedClock.now())",
            guard="request.verify_again, for each copy c of a_copy",
        ),
        Clause.postcondition(
            "Q5",
            (
                "The place drops the copy of a file erased with «Borrar el archivo», so the backup "
                "holds none (UC-15 V7.3; D-956)."
            ),
            ocl="m^remove_backupPlaces(a_place)",
            guard="for each m of erased_here that a_place still holds",
        ),
        Clause.postcondition(
            "Q6",
            (
                "The place records when a backup run last wrote to it, so PACHA stops listing it "
                "as not yet cleaned (UC-15 V7.3)."
            ),
            ocl="a_place^set_lastRunAt(TrustedClock.now())",
            guard=None,
        ),
        Clause.postcondition(
            "Q7",
            "A backup run is kept for the place (UC-15 main.4).",
            ocl="new_run^add_place(a_place)",
            guard=None,
        ),
        Clause.postcondition(
            "Q8",
            "The run records which password locks it, by the date it was given (UC-15 V8.4).",
            ocl="new_run^set_givenOn(an_organisation.givenOn)",
            guard=None,
        ),
    ),
)

TestContract = CONTRACT.tests()
