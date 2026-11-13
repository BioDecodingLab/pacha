"""The contract tests of get_card_import_result, an operation of MediaService.

The operation returns what the card import created: the card, its media and its sequences. The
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
    operation="get_card_import_result",
    query=True,
    definitions=(
        Definition(
            "a_card",
            ocl="cards->select(c | c.label = card_label)->any(true)",
            reads="own store",
        ),
        Definition(
            "a_deployment",
            ocl="DeploymentView[a_card.deployment]",
            reads="BC4 view",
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
            "A visit with this identifier exists (UC-14 main.4, UC-14 V1.3).",
            ocl="VisitView[visit]->notEmpty()",
            param="visit",
        ),
        Clause.precondition(
            "P3",
            (
                "A card with this label is recorded at this visit, by this computer or, while it "
                "still copies, by another computer that recorded the card's first file (UC-14 "
                "main.4, UC-14 E16, UC-14 E16.1)."
            ),
            ocl="cards->exists(c | c.label = card_label and c.takenOutAt = visit)",
            param=None,
        ),
        Clause.exception(
            "X1",
            errors.DeploymentChangedMeanwhile,
            (
                "The deployment was deleted, or its dates changed so that it no longer holds the "
                "card (UC-14 E17, UC-14 E17.1)."
            ),
            ocl=(
                "(a_deployment.deletedAt->notEmpty() or not "
                "a_deployment.period.overlaps(a_card.period)) IMPLIES raise "
                "DeploymentChangedMeanwhile"
            ),
        ),
        Clause.result(
            (
                "The result holds the fields that its definition gives: card, visit, "
                "media_recorded, media_copied, sequence_count, deployment_state, night_share, "
                "unverified_files, missing_files, unreadable_videos, files_left_out, "
                "timestamp_issues, replaced_files, added_files, classification, import_task."
            ),
            ocl=(
                "Tuple{card = a_card.id, visit = cardVisit(a_card.takenOutAt), media_recorded = "
                "a_card.media->size(), media_copied = a_card.media->select(m | m.fileState = "
                "#available)->size(), sequence_count = a_card.sequences->size(), deployment_state "
                "= a_deployment.state, night_share = a_card.media->select(m | m.isNight)->size() / "
                "a_card.media->size(), unverified_files = a_card.media->select(m | m.fileState = "
                "#unverified)->collect(m | fileView(m)), missing_files = missingFiles(a_card), "
                "unreadable_videos = a_card.media->select(m | m.fileState = "
                "#unreadable)->collect(m | Tuple{file_name = m.fileName, reason = "
                "unreadableReason(m)}), files_left_out = leftOut(a_card), timestamp_issues = "
                "a_card.media->select(m | m.timeUnrecoverable)->collect(m | Tuple{file_name = "
                "m.fileName, issue = #TimeUnrecoverable}), replaced_files = replacedBy(a_card), "
                "added_files = addedBy(a_card), classification = "
                "InferenceRunView.classificationOf(a_card), import_task = "
                "TaskView.importTaskOf(a_card)}"
            ),
        ),
    ),
)

TestContract = CONTRACT.tests()
