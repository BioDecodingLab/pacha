"""The contract tests of send_track_to_repair, an operation of MediaService.

A member sets the animal aside in repair because one of its views does not open or sits in the
recycle bin, keeps the choice made so far and tells the coordinator. The generator
tools/contract_tests wrote this file from the operation's design contract, so a change of the
contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="send_track_to_repair",
    query=False,
    definitions=(
        Definition(
            "a_medium",
            ocl="allMedia[medium]",
            reads="own store",
        ),
        Definition(
            "a_track",
            ocl="TrackView[track]",
            reads="BC1 view",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-48 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A track with this identifier exists (UC-48 E7.2, UC-48 E8.3).",
            ocl="a_track->notEmpty()",
            param="track",
        ),
        Clause.precondition(
            "P3",
            (
                "A medium with this identifier exists and is a view of the track's sequence (UC-48 "
                "E7.1, UC-48 E8.1)."
            ),
            ocl="a_medium->notEmpty() and a_medium.sequence = a_track.sequence",
            param="medium",
        ),
        Clause.precondition(
            "P4",
            (
                "Every medium that the unsaved choice names belongs to the track's sequence, and "
                "so does the individual's answer (UC-48 E7.2, UC-48 E8.3)."
            ),
            ocl=(
                "unsaved_choice->isEmpty() or unsaved_choice.views->forAll(v | "
                "allMedia[v].sequence = a_track.sequence)"
            ),
            param="unsaved_choice",
        ),
        Clause.precondition(
            "P5",
            (
                "The view fails to open even after PACHA fetched it again from the cloud store, or "
                "sits in the recycle bin or erased (UC-48 E7.1, UC-48 E7.2, UC-48 E8.1, UC-48 "
                "E8.3)."
            ),
            ocl=(
                "(a_medium.fileState = #available and not a_medium.opens) or a_medium.fileState = "
                "#inTheRecycleBin or a_medium.fileState = #erased"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "A view that still fails to open is unreadable, so the animal waits in repair "
                "(UC-48 E7.2; D-301)."
            ),
            ocl="a_medium^set_fileState(#unreadable)",
            guard="a_medium.fileState = #available and not a_medium.opens",
        ),
        Clause.postcondition(
            "Q2",
            "The medium records when it became unreadable (D-371).",
            ocl="a_medium^set_fileStateSince(TrustedClock.now())",
            guard="a_medium.fileState = #available and not a_medium.opens",
        ),
        Clause.postcondition(
            "Q3",
            (
                "The act writes the record of the medium with the file state unchanged and the "
                "keys act, media and since, so that PACHA sets the animal aside and tells the "
                "coordinator (UC-48 E8.3; D-1114)."
            ),
            ocl="a_medium^set_fileState(a_medium.fileState@pre)",
            guard="the view is in the recycle bin or erased",
        ),
    ),
)

TestContract = CONTRACT.tests()
