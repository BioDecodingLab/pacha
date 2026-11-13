"""The contract tests of import_archive, an operation of MediaService.

The coordinator imports an archive of many cards at once, under the deployments that
get_archive_proposal showed and she confirmed. The generator tools/contract_tests wrote this file
from the operation's design contract, so a change of the contract reaches the file only through the
generator; a coder's pull request never changes it (D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="import_archive",
    query=False,
    definitions=(
        Definition(
            "an_organisation",
            ocl="OrganisationView.current()",
            reads="BC2 view",
        ),
        Definition(
            "proposal",
            ocl="archiveProposal(confirmation.source)",
            reads="the archive folder and own store",
        ),
        Definition(
            "chosen",
            ocl=(
                "proposal.deployments->select(d | "
                "confirmation.confirmed_deployments->includes(d.key))"
            ),
            reads="the proposal",
        ),
        Definition(
            "cards_to_import",
            ocl=(
                "chosen->collect(d | d.cards)->flatten()->reject(c | "
                "confirmation.skipped_folders->includes(c.folder) or cards->exists(x | x.label = "
                "c.card_label))"
            ),
            reads="the proposal and own store",
        ),
        Definition(
            "new_files",
            ocl=(
                "cards_to_import->collect(c | SourceFolder.files(c.folder))->flatten()->reject(f | "
                "allMedia->exists(m | m.fingerprint = f.fingerprint))"
            ),
            reads="the archive folder and own store",
        ),
        Definition(
            "a_sequence",
            ocl=(
                "new_card.sequences->select(s | withinInterval(s, f, "
                "an_organisation.defaultGroupingInterval))->any(true)"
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
            (
                "Every survey named in survey_choices exists, and every station named in "
                "folder_mappings exists (UC-14 V9.3, UC-14 V9.2)."
            ),
            ocl=(
                "confirmation.survey_choices->forAll(c | c.survey->isEmpty() or "
                "SurveyView[c.survey]->notEmpty()) and confirmation.folder_mappings->forAll(m | "
                "StationView[m.station]->notEmpty())"
            ),
            param="confirmation",
        ),
        Clause.precondition(
            "P3",
            (
                "Every deployment she confirmed is one of the proposal's deployments, registered "
                "or built from the Epicollect entries (UC-14 V9.3)."
            ),
            ocl=(
                "confirmation.confirmed_deployments->forAll(k | proposal.deployments->exists(d | "
                "d.key = k))"
            ),
            param=None,
        ),
        Clause.precondition(
            "P4",
            (
                "Every card of a confirmed deployment has its visit, and the field register "
                "already holds each deployment that was new to PACHA (UC-14 V9.3, UC-14 V11.3)."
            ),
            ocl=(
                "chosen->forAll(d | d.cards->forAll(c | c.visit->notEmpty()) and "
                "DeploymentView[d.deployment]->notEmpty())"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            "A new card exists for each card of a confirmed deployment.",
            ocl="new_card.new_instance_of(Card)",
            guard="for each c of cards_to_import",
        ),
        Clause.postcondition(
            "Q2",
            "The card keeps the name of its folder.",
            ocl="new_card^set_label(c.card_label)",
            guard="for each c of cards_to_import",
        ),
        Clause.postcondition(
            "Q3",
            "The card belongs to the deployment of its own visit (UC-14 V9.4; D-683).",
            ocl="new_card^add_deployment(c.deployment)",
            guard="for each c of cards_to_import",
        ),
        Clause.postcondition(
            "Q4",
            (
                "The card records the interval used: the organisation's default grouping interval, "
                "30 seconds unless a coordinator changed it (Organisation.defaultGroupingInterval; "
                "D-260)."
            ),
            ocl="new_card^set_groupingInterval(an_organisation.defaultGroupingInterval)",
            guard="for each c of cards_to_import",
        ),
        Clause.postcondition(
            "Q5",
            "The card is recorded at the visit that took it out (UC-14 V9.4; D-683).",
            ocl="new_card^add_takenOutAt(c.visit)",
            guard="for each c of cards_to_import",
        ),
        Clause.postcondition(
            "Q6",
            "The mapping keeps the folder name.",
            ocl="new_mapping^set_folderName(m.folder_name)",
            guard="for each m of confirmation.folder_mappings",
        ),
        Clause.postcondition(
            "Q7",
            (
                "The mapping names the station of folders with this name, so PACHA matches them "
                "later (UC-14 V9.2)."
            ),
            ocl="new_mapping^add_station(m.station)",
            guard="for each m of confirmation.folder_mappings",
        ),
        Clause.postcondition(
            "Q8",
            "A new medium of the card exists for the file.",
            ocl="new_medium.new_instance_of(CardMedium)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q9",
            "The medium is a still or a clip.",
            ocl="new_medium^set_kind(f.kind)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q10",
            "The medium keeps the fingerprint computed at import (SHA-256, D-584).",
            ocl="new_medium^set_fingerprint(f.fingerprint)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q11",
            "The medium keeps its size in bytes.",
            ocl="new_medium^set_sizeBytes(f.sizeBytes)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q12",
            "The medium records when it was imported.",
            ocl="new_medium^set_importedAt(TrustedClock.now())",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q13",
            "The medium keeps the name the camera gave it.",
            ocl="new_medium^set_fileName(f.fileName)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q14",
            (
                "The archive confirmation carries no time-lapse choice (UC-14 V9.3), so each "
                "medium records activity detection."
            ),
            ocl="new_medium^set_captureMethod(#activityDetection)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q15",
            "The medium keeps the time the camera wrote, beside the corrected time (UC-14 E4.3).",
            ocl="new_medium^set_cameraTimestamp(f.cameraTimestamp)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q16",
            (
                "The medium gets the camera time corrected by the clock error between its two "
                "readings (UC-14 E4.3, E19.3; D-1036)."
            ),
            ocl="new_medium^set_timestamp(f.cameraTimestamp + clockError(f))",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q17",
            "The medium records whether the file carries GPS coordinates (UC-14 main.2; QA-0).",
            ocl="new_medium^set_carriesGps(f.carriesGps)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q18",
            "The medium names the coordinator who imported it (UC-14 post; D-197).",
            ocl="new_medium^add_importedBy(coordinator)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q19",
            "The medium belongs to the deployment of its card's visit (UC-14 V9.4; D-683).",
            ocl="new_medium^add_deployment(c.deployment)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q20",
            "The medium belongs to its card.",
            ocl="new_medium^add_card(new_card)",
            guard="for each f of new_files",
        ),
        Clause.postcondition(
            "Q21",
            (
                "A new sequence exists when the file falls within no existing sequence of the "
                "card, and for every time-lapse photo (UC-14 V1.3, V4.1)."
            ),
            ocl="new_sequence.new_instance_of(Sequence)",
            guard="a_sequence->isEmpty()",
        ),
        Clause.postcondition(
            "Q22",
            "The new sequence holds the medium.",
            ocl="new_sequence^add_media(new_medium)",
            guard="a_sequence->isEmpty()",
        ),
        Clause.postcondition(
            "Q23",
            "The file joins the sequence it falls within by the grouping interval (UC-14 V1.3).",
            ocl="a_sequence^add_media(new_medium)",
            guard="a_sequence->notEmpty()",
        ),
        Clause.postcondition(
            "Q24",
            (
                "A file whose copy matches its fingerprint is available; any other stays "
                "unverified, its initial state (UC-14 main.4, E3.1; D-584)."
            ),
            ocl="new_medium^set_fileState(#available)",
            guard="for each f of new_files and the copy of f matches its fingerprint",
        ),
        Clause.postcondition(
            "Q25",
            "A video that no reader decodes is recorded unreadable, with its reason (UC-14 E6.1).",
            ocl="new_medium^set_fileState(#unreadable)",
            guard="for each f of new_files and f is a video that no reader decodes",
        ),
        Clause.postcondition(
            "Q26",
            (
                "The time of a file is confirmed when it belongs to the first photos of the card, "
                "or when no control photo, visit answer or arrival photo disagrees, or once E4 "
                "corrected it (UC-14 E2.1; D-664, D-685)."
            ),
            ocl="new_medium^set_timeConfirmed(true)",
            guard="for each f of new_files and the time of f is confirmed",
        ),
        Clause.postcondition(
            "Q27",
            (
                "A file in a span whose clock failure cannot be rebuilt keeps the camera time and "
                "is marked unrecoverable (UC-14 E4.3; D-981)."
            ),
            ocl="new_medium^set_timeUnrecoverable(true)",
            guard="for each f of new_files and f lies in a span that E4.3 cannot rebuild",
        ),
        Clause.postcondition(
            "Q29",
            (
                "A file that carries GPS keeps the fingerprint of its shared copy, written without "
                "the tags (UC-14 main.4; D-881)."
            ),
            ocl="new_medium^set_sharedCopyFingerprint(f.sharedCopyFingerprint)",
            guard="for each f of new_files and f carries GPS",
        ),
        Clause.postcondition(
            "Q30",
            "The medium keeps the camera serial that the photo carries.",
            ocl="new_medium^set_cameraSerialNumber(f.cameraSerialNumber)",
            guard="for each f of new_files and the camera wrote a serial in f",
        ),
        Clause.postcondition(
            "Q31",
            "A clip keeps its length.",
            ocl="new_medium^set_duration(f.duration)",
            guard="for each f of new_files and f is a clip",
        ),
    ),
)

TestContract = CONTRACT.tests()
