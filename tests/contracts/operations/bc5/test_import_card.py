"""The contract tests of import_card, an operation of MediaService.

The coordinator imports a card: PACHA records each of its files as a medium of the deployment of the
visit that took the card out, groups the media into sequences and records the card. The generator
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
    operation="import_card",
    query=False,
    definitions=(
        Definition(
            "a_visit",
            ocl="VisitView[confirmation.visit]",
            reads="BC4 view",
        ),
        Definition(
            "a_deployment",
            ocl="DeploymentView[a_visit.deployment]",
            reads="BC4 view",
        ),
        Definition(
            "card_label",
            ocl="confirmation.card_folder",
            reads="the folder name",
        ),
        Definition(
            "a_card",
            ocl="cards->select(c | c.label = card_label)->any(true)",
            reads="own store",
        ),
        Definition(
            "the_card",
            ocl="if a_card->isEmpty() then new_card else a_card endif",
            reads="own store",
        ),
        Definition(
            "new_files",
            ocl=(
                "SourceFolder.files(confirmation.card_folder)->reject(f | "
                "confirmation.excluded_files->includes(f.fingerprint) or allMedia->exists(m | "
                "m.fingerprint = f.fingerprint) or (f.problem = #NoReadableTime and "
                "confirmation.files_without_time = #LeaveOut))"
            ),
            reads="the card folder and own store",
        ),
        Definition(
            "a_sequence",
            ocl=(
                "a_card.sequences->select(s | withinInterval(s, f, "
                "confirmation.grouping_interval))->any(true)"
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
            "The visit named exists in the field register (UC-14 main.2, UC-14 main.3).",
            ocl="a_visit->notEmpty()",
            param="confirmation",
        ),
        Clause.precondition(
            "P3",
            (
                "Every deployment that confirmation.file_placements names exists, every visit of "
                "an arrival photo answer exists, and every control photo given by identifier is a "
                "medium PACHA holds (UC-14 E2.2, UC-14 E7.2, UC-14 E11.2, UC-14 E19.2, UC-14 "
                "E4.2)."
            ),
            ocl=(
                "confirmation.file_placements->forAll(p | "
                "DeploymentView[p.deployment]->notEmpty()) and "
                "confirmation.arrival_photo_answers->forAll(a | VisitView[a.visit]->notEmpty()) "
                "and confirmation.control_photo_times->forAll(c | not "
                "c.control_photo.oclIsKindOf(MediaId) or allMedia[c.control_photo]->notEmpty())"
            ),
            param="confirmation",
        ),
        Clause.precondition(
            "P4",
            (
                "A card not imported as time-lapse photos has a grouping interval, and the "
                "interval is more than 0 seconds; it has no upper bound (UC-14 E9, UC-14 E9.1, "
                "UC-14 main.1, UC-14 V4.1)."
            ),
            ocl=(
                "(confirmation.time_lapse or confirmation.grouping_interval->notEmpty()) and "
                "(confirmation.grouping_interval->isEmpty() or confirmation.grouping_interval > 0)"
            ),
            param=None,
        ),
        Clause.precondition(
            "P5",
            (
                "Each file that falls outside the deployment's period, comes from another camera "
                "or is recorded under another deployment is placed in a deployment or left out "
                "(UC-14 E2, UC-14 E7, UC-14 E11)."
            ),
            ocl=(
                "new_files->select(f | f.problem->notEmpty())->forAll(f | "
                "confirmation.excluded_files->includes(f.fingerprint) or "
                "confirmation.file_placements->exists(p | p.file = f.file))"
            ),
            param=None,
        ),
        Clause.precondition(
            "P6",
            (
                "When files carry no readable time, she chose to import them with the date of the "
                "file system or to leave them out (UC-14 E5, UC-14 E5.1)."
            ),
            ocl=(
                "new_files->exists(f | f.problem = #NoReadableTime) implies "
                "confirmation.files_without_time->notEmpty()"
            ),
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.NoRoomForCard,
            (
                "The card's files would leave less than 2 GB free on this computer (UC-14 E8, "
                "UC-14 E8.1)."
            ),
            ocl=(
                "FreeSpaceCheck.card_size > FreeSpaceCheck.free_space - "
                "FreeSpaceCheck.minimum_free IMPLIES raise NoRoomForCard"
            ),
        ),
        Clause.exception(
            "X2",
            errors.DeploymentChangedMeanwhile,
            (
                "The deployment was deleted, or its dates changed so that it no longer holds the "
                "card, from another computer (UC-14 E17)."
            ),
            ocl=(
                "(a_deployment.deletedAt->notEmpty() or not "
                "a_deployment.period.overlaps(new_files->collect(f | f.cameraTimestamp)->span())) "
                "IMPLIES raise DeploymentChangedMeanwhile"
            ),
        ),
        Clause.postcondition(
            "Q1",
            "A new card exists, named by its folder.",
            ocl="new_card.new_instance_of(Card)",
            guard="a_card->isEmpty()",
        ),
        Clause.postcondition(
            "Q2",
            "The card keeps the name of its folder, such as ST03_R1.",
            ocl="new_card^set_label(card_label)",
            guard="a_card->isEmpty()",
        ),
        Clause.postcondition(
            "Q3",
            "The card belongs to the deployment of the visit that took it out.",
            ocl="new_card^add_deployment(a_visit.deployment)",
            guard="a_card->isEmpty()",
        ),
        Clause.postcondition(
            "Q4",
            (
                "The card records the grouping interval it used (D-260). A time-lapse card makes "
                "no groups and records none."
            ),
            ocl="new_card^set_groupingInterval(confirmation.grouping_interval)",
            guard="a_card->isEmpty() and not confirmation.time_lapse",
        ),
        Clause.postcondition(
            "Q5",
            (
                "The card is recorded at the visit that took it out, one card to one visit (UC-14 "
                "post; D-647, D-651, D-683)."
            ),
            ocl="new_card^add_takenOutAt(a_visit)",
            guard="a_card->isEmpty()",
        ),
        Clause.postcondition(
            "Q6",
            "A new medium of the card exists for the file.",
            ocl="new_medium.new_instance_of(CardMedium)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q7",
            "The medium is a still or a clip.",
            ocl="new_medium^set_kind(f.kind)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q8",
            "The medium keeps the fingerprint computed at import (SHA-256, D-584).",
            ocl="new_medium^set_fingerprint(f.fingerprint)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q9",
            "The medium keeps its size in bytes.",
            ocl="new_medium^set_sizeBytes(f.sizeBytes)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q10",
            "The medium records when it was imported.",
            ocl="new_medium^set_importedAt(TrustedClock.now())",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q11",
            "The medium keeps the name the camera gave it.",
            ocl="new_medium^set_fileName(f.fileName)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q12",
            "A time-lapse card gives time-lapse media (UC-14 V4.1).",
            ocl=(
                "new_medium^set_captureMethod(if confirmation.time_lapse then #timeLapse else "
                "#activityDetection endif)"
            ),
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q13",
            (
                "The medium keeps the time the camera wrote, beside the corrected time (UC-14 "
                "E4.3). A file without a readable time takes the date of the file system instead "
                "(UC-14 E5.2)."
            ),
            ocl=(
                "new_medium^set_cameraTimestamp(if f.problem = #NoReadableTime then "
                "fileSystemDate(f) else f.cameraTimestamp endif)"
            ),
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q14",
            (
                "The medium gets the camera time corrected by the clock error between its two "
                "readings (UC-14 E4.3, E19.3; D-1036)."
            ),
            ocl="new_medium^set_timestamp(new_medium.cameraTimestamp + clockError(f))",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q15",
            "The medium records whether the file carries GPS coordinates (UC-14 main.2; QA-0).",
            ocl="new_medium^set_carriesGps(f.carriesGps)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q16",
            "The medium names the coordinator who imported it (UC-14 post; D-197).",
            ocl="new_medium^add_importedBy(coordinator)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q17",
            (
                "The medium belongs to the deployment of its visit, or to the one she chose for "
                "the file (UC-14 E2.2, E7.2, E11.2)."
            ),
            ocl="new_medium^add_deployment(placement(f))",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q18",
            "The medium belongs to its card.",
            ocl="new_medium^add_card(the_card)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q19",
            (
                "A new sequence exists when the file falls within no existing sequence of the "
                "card, and for every time-lapse photo (UC-14 V1.3, V4.1)."
            ),
            ocl="new_sequence.new_instance_of(Sequence)",
            guard="a_sequence->isEmpty()",
        ),
        Clause.postcondition(
            "Q20",
            "The new sequence holds the medium.",
            ocl="new_sequence^add_media(new_medium)",
            guard="a_sequence->isEmpty()",
        ),
        Clause.postcondition(
            "Q21",
            "The file joins the sequence it falls within by the grouping interval (UC-14 V1.3).",
            ocl="a_sequence^add_media(new_medium)",
            guard="a_sequence->notEmpty()",
        ),
        Clause.postcondition(
            "Q22",
            (
                "A file whose copy matches its fingerprint is available; any other stays "
                "unverified, its initial state (UC-14 main.4, E3.1; D-584)."
            ),
            ocl="new_medium^set_fileState(#available)",
            guard="for each f of new_files and the copy of f matches its fingerprint",
        ),
        Clause.postcondition(
            "Q23",
            "A video that no reader decodes is recorded unreadable, with its reason (UC-14 E6.1).",
            ocl="new_medium^set_fileState(#unreadable)",
            guard="for each f of new_files and f is a video that no reader decodes",
        ),
        Clause.postcondition(
            "Q24",
            (
                "The time of a file is confirmed when it belongs to the first photos of the card, "
                "or when no control photo, visit answer or arrival photo disagrees, or once E4 "
                "corrected it (UC-14 E2.1; D-664, D-685)."
            ),
            ocl="new_medium^set_timeConfirmed(true)",
            guard="for each f of new_files and the time of f is confirmed",
        ),
        Clause.postcondition(
            "Q25",
            (
                "A file in a span whose clock failure cannot be rebuilt keeps the camera time and "
                "is marked unrecoverable (UC-14 E4.3; D-981). A file imported with the date of the "
                "file system gets the same mark, which gives its deployment timestamp issues "
                "(UC-14 E5.2; Deployment.timestampIssues)."
            ),
            ocl="new_medium^set_timeUnrecoverable(true)",
            guard=(
                "for each f of new_files and f lies in a span that E4.3 cannot rebuild, or f has "
                "no readable time"
            ),
        ),
        Clause.postcondition(
            "Q26",
            (
                "The arrival photo that she says shows the team arriving becomes a camera setup "
                "file (UC-14 E19.3)."
            ),
            ocl="new_medium^set_markedCameraSetup(true)",
            guard="for each f of new_files and f is an arrival photo that she answered yes to",
        ),
        Clause.postcondition(
            "Q27",
            (
                "A file that carries GPS keeps the fingerprint of its shared copy, written without "
                "the tags (UC-14 main.4; D-881)."
            ),
            ocl="new_medium^set_sharedCopyFingerprint(f.sharedCopyFingerprint)",
            guard="for each f of new_files and f carries GPS",
        ),
        Clause.postcondition(
            "Q28",
            "The medium keeps the camera serial that the photo carries.",
            ocl="new_medium^set_cameraSerialNumber(f.cameraSerialNumber)",
            guard="for each f of new_files and the camera wrote a serial in f",
        ),
        Clause.postcondition(
            "Q29",
            "A clip keeps its length.",
            ocl="new_medium^set_duration(f.duration)",
            guard="for each f of new_files and f is a clip",
        ),
    ),
)

TestContract = CONTRACT.tests()
