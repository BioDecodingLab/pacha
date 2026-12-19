"""The steps of UC-18 E4: the photos of a Final field are missing while the computer is offline.

The expert's screen asks Media which photos of the field's sequence this computer lacks, and Media
fetches each one again from the cloud store when the connection is back (UC-02 E1.1). Annotation
and Media never share a file (D-1057), so the world holds Media beside the expert's review scene:
the field's sequence comes from the fake of Annotation's view, which the media world serves.
"""

import dataclasses
import re
import uuid
from collections.abc import Callable
from typing import Final

from pacha.shared_kernel.dtos import MediaFile, MediaSummary
from pacha.shared_kernel.enumerations import MediaFileStatus, Role
from pacha.shared_kernel.identifiers import FieldOfASequenceId, MediaId, PersonId, SequenceId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.media_world import MediaWorld, burst, local
from tests.support.scenario_worlds import run_bound_step

_CARD: Final = "/cards/ST07_R1"
_PHOTOS: Final = 3


@dataclasses.dataclass
class MissingMediaFlow:  # pylint: disable=too-many-instance-attributes  # One scene of flow E4.
    """One scenario of flow E4, over Media with the photos of a sequence that the computer lacks.

    Attributes:
        expert: Greta, the expert who asks to correct the species.
        field: The field of the sequence whose species is Final.
        open_media: Opens Media's world in a folder of the scenario's own, once.
        media: Media's world, once a Given step imported the card.
        photos: The photos of the sequence, which the computer lacks.
        sequence: The sequence.
        named: The photos that the last read of the missing media named.
        fetched: What Media gave for each photo once the connection was back.
    """

    expert: PersonId
    field: FieldOfASequenceId
    open_media: Callable[[], MediaWorld]
    media: MediaWorld | None = None
    photos: list[MediaId] = dataclasses.field(default_factory=list)
    sequence: SequenceId = dataclasses.field(default_factory=lambda: SequenceId(uuid.uuid4()))
    named: list[MediaSummary] = dataclasses.field(default_factory=list)
    fetched: list[MediaFile] = dataclasses.field(default_factory=list)

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Perform a step of flow E4 that this module binds.

        Returns:
            False when the step is not one of this module's.
        """
        return run_bound_step(_STEPS, self, keyword, step)

    def snapshot(self) -> bytes:
        """Digest Media's file and what its fakes kept, which a Then step leaves as they were."""
        return b"" if self.media is None else self.media.snapshot()

    def _media(self) -> MediaWorld:
        assert self.media is not None, "a Given step imported the card"
        return self.media

    def _missing(self) -> list[MediaSummary]:
        return self._media().service.list_field_missing_media(self.expert, self.field)

    # --- Given

    def go_offline(self, found: re.Match[str]) -> None:
        """Import the card whose photos the sequence holds, and cut the cloud store's answers."""
        del found
        media = self.open_media()
        media.people.give(self.expert, Role.EXPERT)
        media.source.add_card(_CARD, burst(local(2025, 11, 2, 9, 0), [2, 3]))
        media.import_card(_CARD)
        rows = media.card_media()
        self.sequence = SequenceId(uuid.UUID(rows[0].sequence))
        self.photos = [MediaId(uuid.UUID(row.id)) for row in rows]
        assert len(self.photos) == _PHOTOS
        self.media = media
        media.queries.field_sequences[self.field] = self.sequence
        media.cloud.answers = False

    def lose_the_photos(self, found: re.Match[str]) -> None:
        """The computer holds none of the photos, which the cloud store keeps."""
        del found
        media = self._media()
        for medium in self.photos:
            media.cloud.files[medium] = media.store.read(medium)
            media.store.remove_file(medium)

    # --- When

    def ask_to_correct(self, found: re.Match[str]) -> None:
        """Ask to correct the species: the screen reads the media that the computer lacks."""
        del found
        self.named = self._missing()

    def open_the_field_again(self, found: re.Match[str]) -> None:
        """The connection is back, and the screen reads the missing media again."""
        del found
        self._media().cloud.answers = True
        self.named = self._missing()

    # --- Then

    def names_the_missing_photos(self, found: re.Match[str]) -> None:
        """The list names each photo of the sequence as not on this computer."""
        del found
        named = self._missing()
        assert {item.medium for item in named} == set(self.photos)
        assert {item.status for item in named} == {MediaFileStatus.NOT_ON_THIS_COMPUTER}

    def fetches_the_photos(self, found: re.Match[str]) -> None:
        """Each photo that the list names comes again from the cloud store, and it opens."""
        del found
        media = self._media()
        self.fetched = [media.service.get_medium(self.expert, item.medium) for item in self.named]
        assert {item.medium for item in self.fetched} == set(self.photos)
        assert all(item.opens and item.content for item in self.fetched)

    def can_correct(self, found: re.Match[str]) -> None:
        """Every photo that the list names came back, so the expert has what she needs."""
        del found
        named = {item.medium for item in self._missing()}
        assert named <= {item.medium for item in self.fetched}


_STEPS: Final[
    list[tuple[Keyword, re.Pattern[str], Callable[[MissingMediaFlow, re.Match[str]], None]]]
] = [
    (
        Keyword.GIVEN,
        re.compile(r'the computer of the expert "Greta" is offline'),
        MissingMediaFlow.go_offline,
    ),
    (
        Keyword.GIVEN,
        re.compile(
            r"the photos of a sequence whose species is Final are not on that computer, since the "
            r'sequence is in none of the batches of "Greta"'
        ),
        MissingMediaFlow.lose_the_photos,
    ),
    (
        Keyword.WHEN,
        re.compile(r'"Greta" asks to correct the species'),
        MissingMediaFlow.ask_to_correct,
    ),
    (
        Keyword.THEN,
        re.compile(r"PACHA names the missing photos and changes nothing"),
        MissingMediaFlow.names_the_missing_photos,
    ),
    (
        Keyword.WHEN,
        re.compile(r'the computer is back online and "Greta" opens the field again'),
        MissingMediaFlow.open_the_field_again,
    ),
    (
        Keyword.THEN,
        re.compile(r"PACHA fetches the photos"),
        MissingMediaFlow.fetches_the_photos,
    ),
    (
        Keyword.THEN,
        re.compile(r'"Greta" can correct the species'),
        MissingMediaFlow.can_correct,
    ),
]

__all__ = ["MissingMediaFlow"]
