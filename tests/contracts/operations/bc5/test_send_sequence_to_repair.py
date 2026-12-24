"""The contract tests of send_sequence_to_repair, an operation of MediaService.

A member sends the sequence to repair because a medium does not open, and keeps the work done so
far, so that the coordinator restores the file or decides what happens to the sequence. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="send_sequence_to_repair",
    query=False,
    definitions=(
        Definition(
            "a_sequence",
            ocl="sequences[sequence]",
            reads="own store",
        ),
        Definition(
            "failing",
            ocl="a_sequence.media->select(m | m.fileState = #available and not m.opens)",
            reads="own store",
        ),
        Definition(
            "gone",
            ocl=(
                "a_sequence.media->select(m | m.fileState = #inTheRecycleBin or m.fileState = "
                "#erased)"
            ),
            reads="own store",
        ),
    ),
    clauses=(
        Clause.precondition(
            "P1",
            "A person with this identifier exists in the organisation (UC-02 pre).",
            ocl="PeopleView[member]->notEmpty()",
            param="member",
        ),
        Clause.precondition(
            "P2",
            "A sequence with this identifier exists (UC-02 E1.2, UC-16 E1.2, UC-16 E10.2).",
            ocl="sequences[sequence]->notEmpty()",
            param="sequence",
        ),
        Clause.precondition(
            "P3",
            (
                "Every track and medium of the unsaved work belongs to the sequence (UC-02 E1.2, "
                "UC-16 E1.2)."
            ),
            ocl=(
                "unsaved_work->isEmpty() or (unsaved_work.tracks->forAll(t | t.track->isEmpty() or "
                "TrackView[t.track].sequence = a_sequence) and unsaved_work.tracks->forAll(t | "
                "t.boxes->forAll(b | a_sequence.media->exists(m | m.id = b.media))) and "
                "unsaved_work.track_answers->forAll(a | TrackView[a.track].sequence = a_sequence))"
            ),
            param="unsaved_work",
        ),
        Clause.precondition(
            "P4",
            (
                "A medium of the sequence fails to open even after PACHA fetched it again from the "
                "cloud store, or sits in the recycle bin or erased (UC-02 E1.1, UC-02 E1.2, UC-16 "
                "E1.1, UC-16 E10.1, UC-16 E10.2)."
            ),
            ocl=(
                "failing->notEmpty() or a_sequence.media->exists(m | m.fileState = "
                "#inTheRecycleBin or m.fileState = #erased)"
            ),
            param=None,
        ),
        Clause.postcondition(
            "Q1",
            (
                "Each medium that still fails to open is unreadable, so the sequence is in repair "
                "and nobody answers from it (UC-02 E1.2; D-301)."
            ),
            ocl="m^set_fileState(#unreadable)",
            guard="for each m of failing",
        ),
        Clause.postcondition(
            "Q2",
            "The medium records when it became unreadable (D-371).",
            ocl="m^set_fileStateSince(TrustedClock.now())",
            guard="for each m of failing",
        ),
        Clause.postcondition(
            "Q3",
            (
                "The act writes the record of the medium with the file state unchanged and the "
                "keys act, media and since, so that PACHA sets the sequence aside and tells the "
                "coordinator (UC-16 E10.2; D-1114)."
            ),
            ocl="g^set_fileState(g.fileState@pre)",
            guard="for each medium of the sequence in the recycle bin or erased",
        ),
    ),
)

TestContract = CONTRACT.tests()
