"""The import of a clock card on a second computer, for the Then steps of UC-14 E4 and E19.

Only import_card records the marks and the corrected time of each file, and no query reads them
before (MQ7 in docs/design/media.md). A Then step changes nothing, so a second computer with the
same card folder and register imports the card with the coordinator's answers, and the step reads
what that import recorded.
"""

import dataclasses
import datetime as dt
from typing import Final

from pacha.media.service import MediaService
from pacha.media.tables import CardMediumRow
from pacha.shared_kernel.dtos import ArrivalPhotoAnswer, CardImportRequest
from tests.support.clock_cards import OFFSET, ClockCard
from tests.support.media_world import MediaWorld

_FOLDER: Final = "second-computer"


def imported_on_a_second_computer(
    world: MediaWorld, folder: str, card: ClockCard, request: CardImportRequest
) -> list[CardMediumRow]:
    """Import the card with her answers on a second computer, and give its media.

    A photo that asks whether it shows the team arriving gets the answer yes.

    Args:
        world: The coordinator's Media world, whose fake register the second computer reads.
        folder: The card folder.
        card: The card's photos.
        request: What she answered until now.

    Returns:
        The media rows of the import.
    """
    # Each set of answers imports into a folder of its own.
    computer = f"{_FOLDER}-{len(list(world.folder.glob(_FOLDER + '-*')))}"
    with MediaWorld.open(world.folder / computer) as second:
        second.source.add_card(folder, card.files)
        second.ports = dataclasses.replace(second.ports, visits=world.reads)
        second.service = MediaService(second.own, second.ports)
        answers = request.arrival_photo_answers
        if not answers:
            question = second.service.get_arrival_photo_question(second.coordinator, request)
            answers = (
                ArrivalPhotoAnswer(
                    visit=question.visit,
                    arrival_photo=question.arrival_photo,
                    shows_team_arriving=True,
                ),
            )
        second.import_card(
            folder,
            visit=world.reads.visit.visit,
            control_photo_times=request.control_photo_times,
            arrival_photo_answers=answers,
        )
        return second.card_media()


def camera_time(row: CardMediumRow) -> dt.datetime:
    """Give the time that the camera wrote on a file, as a local time without a zone."""
    written = dt.datetime.fromisoformat(str(row.camera_timestamp))
    return written.astimezone(OFFSET).replace(tzinfo=None)


def moved_by(row: CardMediumRow) -> dt.timedelta:
    """Give how far PACHA moved the time of a file from the camera's own."""
    corrected = dt.datetime.fromisoformat(str(row.timestamp))
    return corrected - dt.datetime.fromisoformat(str(row.camera_timestamp))
