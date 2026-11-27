"""Integration test of a card whose camera counter wraps after 9999 in one folder (MI16).

The card's names repeat a counter, so the folder goes by the camera's times. The import screen's
queries then propose no arrival photo of their own and show no false step back in time, over the
module's real SQLite file (D-1050, D-1057).
"""

import datetime as dt
import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.dtos import ControlPhotoOffer
from pacha.shared_kernel.enumerations import ArrivalClockSource, ControlPhotoSource, VisitAction
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import CardId, MediaId, VisitId
from tests.support.card_queries import CARD, arrange_card, import_arranged, plain_request
from tests.support.media_world import (
    RETRIEVAL,
    RETRIEVED_AT,
    UTC_MINUS_5,
    MediaWorld,
    jpeg,
    local,
)

FOLDER: Final = "DCIM/100MEDIA"
WRAPPED_TEAM: Final = f"{FOLDER}/11030001.JPG"
"""The team's photo at the retrieval, whose counter 0001 repeats the card's first counter."""
NUMBERED_TEAM: Final = f"{FOLDER}/11030004.JPG"
"""The same photo when the counter runs on from the card's three animals."""
REVISION: Final = VisitId(uuid.UUID(int=52))
"""The revision that took the previous card out and left this one in the camera."""


def _phone_card(world: MediaWorld, team: str) -> None:
    """Arrange a card whose control photos came from a phone at the retrieval.

    The camera dated three animals at 8:00 on 1, 2 and 3 October, and the team at 15:50, which
    lies 50 minutes after the retrieval's time and beyond the tolerance of 30 minutes.

    Args:
        world: The world to arrange.
        team: The path of the team's photo.
    """
    arrange_card(world)
    files = {
        f"{FOLDER}/100{day}000{day}.JPG": jpeg(local(2025, 10, day, 8, 0)) for day in (1, 2, 3)
    }
    files[team] = jpeg(local(2025, 11, 3, 15, 50))
    world.source.add_card(CARD, files)
    world.reads.entry_photos.append(
        ControlPhotoOffer(
            control_photo=MediaId(uuid.UUID(int=61)),
            source=ControlPhotoSource.VISIT_ENTRY,
            visit=RETRIEVAL,
            time_shown=RETRIEVED_AT,
        )
    )


def test_a_wrapped_counter_leaves_the_arrival_photo_to_the_coordinator(tmp_path: Path) -> None:
    # Arrange: the camera's numbering alone would take the animal of 3 October as the card's
    # last file and ask her about it.
    with MediaWorld.open(tmp_path) as world:
        _phone_card(world, WRAPPED_TEAM)

        # Act
        preview = world.service.get_card_import_preview(world.coordinator, plain_request())

        # Assert: no evidence on the clock, so she picks the photo on the card (UC-14 E4).
        errors = [(e.visit, e.source, e.error) for e in preview.clock_errors_on_arrival]
        assert errors == [(RETRIEVAL, ArrivalClockSource.NO_EVIDENCE, None)]
        with pytest.raises(InvalidInputError, match="beyond the tolerance"):
            world.service.get_arrival_photo_question(world.coordinator, plain_request())


def test_a_counter_that_runs_on_asks_about_the_cards_last_file(tmp_path: Path) -> None:
    # Arrange
    with MediaWorld.open(tmp_path) as world:
        _phone_card(world, NUMBERED_TEAM)

        # Act
        question = world.service.get_arrival_photo_question(world.coordinator, plain_request())

        # Assert: the last file lies beyond the tolerance and waits for her (UC-14 E19.1).
        assert question.visit == RETRIEVAL
        assert question.arrival_photo == NUMBERED_TEAM
        assert question.camera_time - question.visit_time == dt.timedelta(minutes=50)


def test_the_clock_check_shows_no_step_back_inside_a_wrapped_folder(tmp_path: Path) -> None:
    # Arrange: counter 0001 of 3 November at 10:00 follows 0002 of 2 November at 9:00. The
    # camera's numbering alone would read 10:00 before 9:00, a step back of the clock.
    with MediaWorld.open(tmp_path) as world:
        arrange_card(world)
        files = {
            f"{FOLDER}/11020001.JPG": jpeg(local(2025, 11, 2, 8, 0)),
            f"{FOLDER}/11020002.JPG": jpeg(local(2025, 11, 2, 9, 0)),
            f"{FOLDER}/11030001.JPG": jpeg(local(2025, 11, 3, 10, 0)),
        }
        world.source.add_card(CARD, files)
        import_arranged(world)
        card = CardId(uuid.UUID(str(world.cards()[0].id)))

        # Act
        by_folder = world.service.get_clock_check(world.coordinator, CARD)
        by_card = world.service.get_clock_check(world.coordinator, card)

        # Assert
        assert not by_folder.jumps
        assert not by_card.jumps


def test_a_stopped_clock_in_a_wrapped_folder_keeps_the_visit_after_the_first_photo(
    tmp_path: Path,
) -> None:
    # Arrange: a revision at 10:00 on 20 October left the card, whose first photo came at
    # 10:05. The counter wrapped, and the stopped clock dated one later photo 1 January 2019,
    # so the camera's times alone would place the card before the revision.
    with MediaWorld.open(tmp_path) as world:
        arrange_card(world)
        files = {
            f"{FOLDER}/10200001.JPG": jpeg(local(2025, 10, 20, 10, 5)),
            f"{FOLDER}/10210002.JPG": jpeg(local(2025, 10, 21, 8, 0)),
            f"{FOLDER}/10220001.JPG": jpeg(local(2025, 10, 22, 8, 0)),
            f"{FOLDER}/01010002.JPG": jpeg(local(2019, 1, 1, 0, 0)),
            f"{FOLDER}/11030003.JPG": jpeg(local(2025, 11, 3, 15, 5)),
        }
        world.source.add_card(CARD, files)
        revised = local(2025, 10, 20, 10, 0).replace(tzinfo=dt.timezone(UTC_MINUS_5))
        revision = world.reads.visit.model_copy(
            update={"visit": REVISION, "action": VisitAction.REVISION, "moment": revised}
        )
        world.reads.moments[REVISION] = revision

        # Act
        preview = world.service.get_card_import_preview(world.coordinator, plain_request())

        # Assert: the revision came before the card's first photo, so it took another card out
        # and the retrieval took this one (UC-14 main.2).
        assert preview.visit.visit == RETRIEVAL
        assert not preview.other_visit_candidates
