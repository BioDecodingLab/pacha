"""The contract tests of correct_clock, an operation of MediaService.

The coordinator corrects the media times of an imported card between each pair of clock readings,
from the real times of its control photos and the clock's error on arrival at each visit. The
generator tools/contract_tests wrote this file from the operation's design contract, so a change of
the contract reaches the file only through the generator; a coder's pull request never changes it
(D-1047, D-1119).
"""

# pylint: disable=duplicate-code  # Contracts of related operations share clause texts.

from pacha.media.service import MediaService
from tests.contracts.operations.contract import Clause, Contract, Definition

CONTRACT = Contract(
    service=MediaService,
    operation="correct_clock",
    query=False,
    definitions=(
        Definition(
            "a_card",
            ocl="cards[card]",
            reads="own store",
        ),
        Definition(
            "clock_error",
            ocl="clockError(f)",
            reads="own store and BC4 views",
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
            "A card with this identifier exists and holds media (UC-14 V14.1).",
            ocl="a_card->notEmpty() and a_card.media->notEmpty()",
            param="card",
        ),
        Clause.precondition(
            "P3",
            (
                "Every control photo named is a file of the card that get_clock_check offered, or "
                "a photo of the card that she picked as one (UC-14 E4.1, UC-14 E4.2)."
            ),
            ocl=(
                "control_photo_times->forAll(c | a_card.media->exists(m | m.id = c.control_photo "
                "or m.fileName = c.control_photo))"
            ),
            param="control_photo_times",
        ),
        Clause.postcondition(
            "Q1",
            (
                "Each file between two readings gets the camera time corrected by their errors; "
                "the camera time stays beside it (UC-14 E4.3)."
            ),
            ocl="m^set_timestamp(m.cameraTimestamp + clock_error)",
            guard="for each m of a_card.media in a span with a known error",
        ),
        Clause.postcondition(
            "Q2",
            "A corrected time counts as confirmed (UC-14 E2.1, E4.3).",
            ocl="m^set_timeConfirmed(true)",
            guard="for each m that Q1 corrected",
        ),
        Clause.postcondition(
            "Q3",
            (
                "A file in a span whose clock failure cannot be rebuilt keeps the camera time and "
                "is marked unrecoverable (UC-14 E4.3; D-981)."
            ),
            ocl="m^set_timeUnrecoverable(true)",
            guard="for each m in a span whose moment of failure is unknown",
        ),
        Clause.postcondition(
            "Q4",
            (
                "A photo of the card that she picked as a control photo becomes a camera setup "
                "file (UC-14 E4.1)."
            ),
            ocl="m^set_markedCameraSetup(true)",
            guard="for each control photo picked from the card",
        ),
        Clause.postcondition(
            "Q5",
            (
                "Each file of an unrecoverable span is a sequence of its own, as time-lapse photos "
                "are, unless its sequence already carries answers (UC-14 E4.3, V14.3, V4.2)."
            ),
            ocl="new_sequence.new_instance_of(Sequence)",
            guard="for each m of Q3 whose sequence carries no answer",
        ),
        Clause.postcondition(
            "Q6",
            "The file leaves its old sequence for its own.",
            ocl="m^replace_sequence(new_sequence)",
            guard="for each m of Q3 whose sequence carries no answer",
        ),
        Clause.postcondition(
            "Q7",
            "An old sequence left without media ends as a record of removal (D-228).",
            ocl="old_sequence^destroy()",
            guard="old_sequence.media->isEmpty()",
        ),
    ),
)

TestContract = CONTRACT.tests()
