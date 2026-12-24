"""The steps of UC-52 V1, what each import created: Media's list beside Annotation's.

The list of imports belongs to Media, and the list of a card's sequences to Annotation, which
never share a file (D-1057). The world joins both: Media imports eleven invented cards, and
Annotation reads the sequences that Media's rows describe, as its consult reads them from Media's
view. Every When step calls the operation that its row names through the service layer, and every
Then step reads what the call returned (D-1047).
"""

import dataclasses
import datetime as dt
import re
import uuid
from collections import defaultdict
from collections.abc import Callable
from typing import Final

from pacha.annotation.consulting import MediumDescription, SequenceDescription
from pacha.media.tables import CardMediumRow, MediaRow
from pacha.shared_kernel.dtos import ConsultScope, ImportedCard, SequenceList
from pacha.shared_kernel.enumerations import FileState, InferenceRunState, Role, SequenceOrder
from pacha.shared_kernel.identifiers import (
    CardId,
    MediaId,
    PersonId,
    SequenceId,
    SurveyId,
)
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.annotation_founding import founding_record
from tests.support.consult_scene import NO_FILTERS
from tests.support.media_world import CAMERA, STATION, MediaWorld, burst, local
from tests.support.scenario_worlds import run_bound_step
from tests.support.take import Scene

_SURVEY: Final = SurveyId(uuid.UUID(int=60))
_CARDS: Final = 11
_THE_CARD: Final = "EST09_R1"
_ITS_SEQUENCES: Final = 212
"""The sequences that the second Given gives the card, which the first Given imports with it."""
_OTHER_SEQUENCES: Final = 3
_SCOPE: Final = ConsultScope(
    surveys=frozenset({_SURVEY}),
    stations=frozenset(),
    deployments=frozenset(),
    prioritised_set=None,
    period_start=None,
    period_end=None,
)
_MINUTE: Final = 60


def describe_what_media_holds(media: MediaWorld) -> dict[SequenceId, SequenceDescription]:
    """Describe each sequence of Media's file as Media's view does for Annotation's consult."""
    described: dict[SequenceId, list[tuple[CardMediumRow, MediaRow]]] = defaultdict(list)
    by_id = {row.id: row for row in media.media()}
    for row in media.card_media():
        described[SequenceId(uuid.UUID(row.sequence))].append((row, by_id[row.id]))
    descriptions = {}
    for sequence, rows in described.items():
        first, first_media = min(rows, key=lambda pair: pair[0].timestamp)
        descriptions[sequence] = SequenceDescription(
            sequence=sequence,
            code=f"{first.file_name}",
            station=STATION,
            camera=CAMERA,
            deployment=media.reads.visit.deployment,
            card=CardId(uuid.UUID(first.card)),
            captured_at=dt.datetime.fromisoformat(first.timestamp),
            media=tuple(
                MediumDescription(
                    MediaId(uuid.UUID(row.id)), FileState(medium.file_state), is_night=False
                )
                for row, medium in sorted(rows, key=lambda pair: pair[0].timestamp)
            ),
            confidence=None,
            imported_at=dt.datetime.fromisoformat(first_media.imported_at),
            imported_by=PersonId(uuid.UUID(first_media.imported_by)),
        )
    return descriptions


@dataclasses.dataclass
class ImportsFlow:  # pylint: disable=too-many-instance-attributes  # One scene of flow V1.
    """One scenario of flow V1, over the Media that imported the cards and the wired Annotation.

    Attributes:
        scene: Annotation's wired module with the people it made.
        open_media: Opens Media's world in a folder of the scenario's own, once.
        media: Media's world, once the first Given imported the cards.
        coordinator: Valeria Montes, who asks.
        imports: What the last When step read of the survey's imports.
        listing: The list of sequences that the last When step asked for.
        cards: The identifier of each imported card, by its label.
    """

    scene: Scene
    open_media: Callable[[], MediaWorld]
    media: MediaWorld | None = None
    coordinator: PersonId | None = None
    imports: list[ImportedCard] = dataclasses.field(default_factory=list)
    listing: SequenceList | None = None
    cards: dict[str, CardId] = dataclasses.field(default_factory=dict)

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Perform a step of flow V1 that this module binds.

        Returns:
            False when the step is not one of this module's.
        """
        return run_bound_step(_STEPS, self, keyword, step)

    def snapshot(self) -> bytes:
        """Digest Media's file and the records it made, which a Then step leaves as they were."""
        return b"" if self.media is None else self.media.snapshot()

    def _media(self) -> MediaWorld:
        assert self.media is not None, "the first Given imported the cards"
        return self.media

    def _asking(self) -> PersonId:
        assert self.coordinator is not None, "the first Given made the coordinator"
        return self.coordinator

    # --- Given

    def import_the_cards(self, found: re.Match[str]) -> None:
        """Import eleven cards of one deployment, the card of the second Given among them."""
        assert int(found["cards"]) == _CARDS
        self.coordinator = self.scene.person("Valeria Montes", Role.COORDINATOR)
        self.scene.world.arrive(founding_record(self.scene.world.clock))
        media = self.open_media()
        self.media = media
        media.queries.surveys[_SURVEY] = {media.reads.visit.deployment}
        # Ten cards of three photos each, and the card of the second Given with its 212 sequences.
        labels = [f"EST{number:02d}_R1" for number in (1, 2, 3, 4, 5, 6, 7, 8, 10, 11)]
        for day, label in enumerate([*labels, _THE_CARD], start=2):
            sequences = _ITS_SEQUENCES if label == _THE_CARD else _OTHER_SEQUENCES
            first = local(2025, 10, day, 8, 0)
            media.source.add_card(f"/cards/{label}", burst(first, [_MINUTE] * (sequences - 1)))
            media.import_card(f"/cards/{label}")
        self.cards = {row.label: CardId(uuid.UUID(row.id)) for row in media.cards()}
        # The models ran on the ten first cards, and not yet on the last one.
        for label, card in self.cards.items():
            if label != _THE_CARD:
                media.queries.run_states[card] = InferenceRunState.FINISHED

    def mark_unverified(self, found: re.Match[str]) -> None:
        """Mark the media of some sequences of the card unverified, as the cloud check does."""
        assert found["label"] == _THE_CARD
        assert int(found["sequences"]) == _ITS_SEQUENCES
        media = self._media()
        with media.own.transaction():
            rows = CardMediumRow.select().where(CardMediumRow.card == str(self.cards[_THE_CARD]))
            # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
            chosen = sorted(row.id for row in rows)[: int(found["unverified"])]
            # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
            MediaRow.update(file_state=FileState.UNVERIFIED.value).where(
                MediaRow.id.in_(chosen)
            ).execute()

    # --- When

    def ask_for_the_imports(self, found: re.Match[str]) -> None:
        """Ask for the imports of the survey."""
        del found
        self.imports = self._read_imports()

    def _read_imports(self) -> list[ImportedCard]:
        return self._media().service.list_imports(self._asking(), _SURVEY)

    def open_the_cards_sequences(self, found: re.Match[str]) -> None:
        """Open the sequences of the card, which Annotation lists from what Media describes."""
        assert found["label"] == _THE_CARD
        self.scene.world.consult.descriptions.update(describe_what_media_holds(self._media()))
        self.scene.world.consult.covered[_SCOPE] = frozenset(self.scene.world.consult.descriptions)
        self.listing = self._read_sequences()

    def _read_sequences(self) -> SequenceList:
        filters = NO_FILTERS.model_copy(update={"card": self.cards[_THE_CARD]})
        return self.scene.world.service.get_sequence_listing(
            self._asking(), _SCOPE, filters, SequenceOrder.CAMERA_ORDER
        )

    # --- Then

    def lists_every_card(self, found: re.Match[str]) -> None:
        """The list holds the eleven cards, each with the facts that the step names."""
        assert int(found["cards"]) == _CARDS
        imports = self._read_imports()
        assert len(imports) == _CARDS
        for card in imports:
            assert card.period_start <= card.period_end
            assert card.imported_by == self._media().coordinator
            assert card.computer == str(self._media().ports.key)
            assert card.sequences > 0
        ran = {card.card for card in imports if card.model_run is not None}
        assert ran == {card for label, card in self.cards.items() if label != _THE_CARD}

    def shows_the_card(self, found: re.Match[str]) -> None:
        """The card shows its sequences and its unverified media."""
        [shown] = [card for card in self._read_imports() if card.card == self.cards[found["label"]]]
        assert (shown.sequences, shown.media_unverified) == (
            int(found["sequences"]),
            int(found["unverified"]),
        )

    def lists_the_sequences(self, found: re.Match[str]) -> None:
        """The list holds the card's sequences and none of the other cards'."""
        assert self.listing is not None, "she opened the card's sequences"
        listing = self._read_sequences()
        assert listing.match_count == int(found["sequences"])
        assert len(listing.lines) == int(found["sequences"])


_STEPS: Final[
    list[tuple[Keyword, re.Pattern[str], Callable[[ImportsFlow, re.Match[str]], None]]]
] = [
    (
        Keyword.GIVEN,
        re.compile(r"«[^»]+» has (?P<cards>\d+) cards imported"),
        ImportsFlow.import_the_cards,
    ),
    (
        Keyword.GIVEN,
        re.compile(
            r"card (?P<label>\w+) gave (?P<sequences>\d+) sequences, (?P<unverified>\d+) of them "
            r"with a medium unverified"
        ),
        ImportsFlow.mark_unverified,
    ),
    (
        Keyword.WHEN,
        re.compile(r"Valeria Montes, a coordinator, asks for the imports of «[^»]+»"),
        ImportsFlow.ask_for_the_imports,
    ),
    (
        Keyword.THEN,
        re.compile(
            r"PACHA lists the (?P<cards>\d+) cards, each with its period, who imported it, "
            r"when and on which computer, the sequences it gave, how many have a medium "
            r"unverified, and whether the model has run on it"
        ),
        ImportsFlow.lists_every_card,
    ),
    (
        Keyword.THEN,
        re.compile(
            r"card (?P<label>\w+) shows (?P<sequences>\d+) sequences, (?P<unverified>\d+) of them "
            r"with a medium unverified"
        ),
        ImportsFlow.shows_the_card,
    ),
    (
        Keyword.WHEN,
        re.compile(r"Valeria Montes opens the sequences of card (?P<label>\w+)"),
        ImportsFlow.open_the_cards_sequences,
    ),
    (
        Keyword.THEN,
        re.compile(r"the list shows the (?P<sequences>\d+) sequences"),
        ImportsFlow.lists_the_sequences,
    ),
]

__all__ = ["ImportsFlow", "describe_what_media_holds"]
