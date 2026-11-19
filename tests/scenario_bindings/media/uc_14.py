"""The scenario binding of UC-14, Import media, for the flows that cancel an import (V6, V15).

Each scenario runs in a world of its own, with a card of invented photos behind the fake card
folder. A flow that another task builds adds its steps here, one pattern for each step text; a
step without a pattern fails loudly, so no scenario passes by skipping its steps.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import datetime as dt
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from pacha.shared_kernel.dtos import CardImportPreview, CardImportRequest
from tests.acceptance.steps.scenario import Step
from tests.support.media_world import FIRST_PHOTO, MediaWorld, burst


def _count(text: str) -> int:
    """Read a number that a step writes with commas, such as 2,050."""
    return int(text.replace(",", ""))


def _card_name(step: Step) -> str:
    """Read the card's name from the first word of the step that looks like CAM04_R5."""
    found = re.search(r"\b[A-Z]{3}\d{2}_R\d\b", step.text)
    assert found is not None, f"«{step.text}» names no card"
    return found[0]


class ImportScenarioWorld:
    """The world of one scenario of UC-14, which its steps arrange, act on and read."""

    def __init__(self, world: MediaWorld) -> None:
        """Keep the world and the deployment that no import may change."""
        self.world = world
        self.deployment = world.reads.deployment
        self.visit = world.reads.visit
        self.preview: CardImportPreview | None = None
        self.card: str | None = None

    def given(self, step: Step) -> None:
        """Arrange the card that the step describes: half a card, or the card being copied."""
        files = re.search(r"([\d,]+) files", step.text)
        if files is not None:
            count = _count(files[1])
        elif "still copying card" in step.text:
            count = (
                10  # Half a card, which the invented card does not need more than ten files for.
            )
        else:
            message = f"the binding of UC-14 has no Given for «{step.text}»"
            raise AssertionError(message)
        self.card = _card_name(step)
        self.world.source.add_card(f"/cards/{self.card}", burst(FIRST_PHOTO, [10] * (count - 1)))

    def when(self, step: Step) -> None:
        """Act as the step says: start an import, or cancel it at a file, or give a card again."""
        cancel = re.fullmatch(
            r"at file (\d+) Greta cancels the import in Follow background work", step.text
        )
        if cancel is not None:
            self.world.cancel_import_at(int(cancel[1]))
            self.world.import_card(f"/cards/{self._only_card()}")
        elif step.text.endswith("gives the card again") or " starts the import of " in step.text:
            name = self._only_card()
            request = CardImportRequest(
                card_folder=f"/cards/{name}",
                grouping_interval=dt.timedelta(seconds=30),
                time_lapse=False,
                folder_station=None,
                deployment=None,
                excluded_files=frozenset(),
                file_placements=(),
                control_photo_times=(),
                arrival_photo_answers=(),
            )
            self.preview = self.world.service.get_card_import_preview(
                self.world.coordinator, request
            )
        elif "sees that the folder holds only half the card and cancels" in step.text:
            pass  # She cancels before she confirms, so no operation runs (UC-14 V6.1).
        else:
            message = f"the binding of UC-14 has no When for «{step.text}»"
            raise AssertionError(message)

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading the rows, the store and the outbox."""
        world = self.world
        claims = {
            "PACHA copies nothing": lambda: not world.store.copies and not world.card_media(),
            "nothing of the card reaches the cloud store": lambda: not world.outbox.waiting.made,
            "CAM08's deployment and visits stay as they were": lambda: (
                world.reads.deployment == self.deployment and world.reads.visit == self.visit
            ),
        }
        if step.text in claims:
            return claims[step.text]()
        discards = re.fullmatch(
            r"PACHA discards the card whole: it removes the (\d+) files copied and their records",
            step.text,
        )
        if discards is not None:
            return (
                world.store.copied == int(discards[1])
                and not world.store.copies
                and not world.card_media()
                and not world.cards()
            )
        if step.text == "PACHA copies the card from the start":
            return (
                self.preview is not None
                and self.preview.files_already_imported == 0
                and self.preview.file_count == len(world.source.files("/cards/CAM08_R2"))
            )
        message = f"the binding of UC-14 has no Then for «{step.text}»"
        raise AssertionError(message)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the copies, leaving the list apart.

        An import lists its own task even when it changes nothing else, and a refused one lists
        the task as failed, so the list is no data that a refusal must leave as it was.
        """
        return self.world.snapshot(with_list=False)

    def _only_card(self) -> str:
        """Name the one card that the scenario's Given arranged."""
        assert self.card is not None, "a Given arranges the card first"
        return self.card


@contextmanager
def open_world(folder: Path) -> Iterator[ImportScenarioWorld]:
    """Open a world in the folder."""
    with MediaWorld.open(folder) as world:
        yield ImportScenarioWorld(world)
