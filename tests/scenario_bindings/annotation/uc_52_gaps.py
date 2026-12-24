"""The steps of UC-52 V9, E1, E2 and E3: what the list and the view say when something is missing.

A sequence may carry no proposal, a filter may leave nothing, a photo may fail its check and the
photos may be on another computer. Annotation reads Media's rows as its consult reads them from
Media's view, and flow E2 joins Media's world, which fetches the photo again. Every When step
calls the operation that its row names through the service layer. A Then step asks the same query
again, and in E2 a Then step also asks Media for the photo (D-1047).
"""

import dataclasses
import re
import uuid
from collections.abc import Callable
from typing import Final

from pacha.media.tables import MediaRow
from pacha.shared_kernel.dtos import PartitionFilters, SequenceFilters, SequenceList, SequenceView
from pacha.shared_kernel.enumerations import (
    DayOrNight,
    FieldReaders,
    FileState,
    HistoryEvent,
    NoProposalsReason,
    Role,
    SequenceOrder,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    MediaId,
    ObservationFieldId,
    PersonId,
    SequenceId,
)
from pacha.shared_kernel.records import new_record_id
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.annotation.uc_52_imports import describe_what_media_holds
from tests.support.annotation_founding import founding_record
from tests.support.consult_scene import NO_FILTERS, STATION, consult_scope, describe
from tests.support.fake_people import FakePeople
from tests.support.media_world import MediaWorld, burst, local
from tests.support.scenario_worlds import run_bound_step
from tests.support.take import Scene

_NIGHT_SEQUENCES: Final = 23
# Fewer easy sequences than night ones, so dropping the difficulty finds the most.
_EASY_DAY_SEQUENCES: Final = 5
_EASY: Final = 1 / 6
"""The share that the window sends for an easy sequence, the middle of the lowest third."""
_DAMAGED: Final = b"a damaged file"
_CARD_FOLDER: Final = "/cards/EST09_R1"
_PHOTOS: Final = 3


@dataclasses.dataclass
class GapFlows:  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # One method per step.
    """One scenario of flow V9, E1, E2 or E3, over the wired Annotation and, for E2, Media.

    Attributes:
        scene: Annotation's wired module with the people it made.
        open_media: Opens Media's world in a folder of the scenario's own, once.
        coordinator: Valeria Montes, who asks.
        sequence: The sequence that she opens.
        view: What the last When step that opened the sequence showed.
        asked: The filters that she asked for last.
        listing: The list that the last When step that asked for it returned.
        media: Media's world, once flow E2 imported its card.
        photo: The second photo of the sequence, which fails its check.
        fetches: How many fetches the cloud store had made before the second case.
    """

    scene: Scene
    open_media: Callable[[], MediaWorld]
    coordinator: PersonId | None = None
    sequence: SequenceId | None = None
    view: SequenceView | None = None
    asked: SequenceFilters = NO_FILTERS
    listing: SequenceList | None = None
    media: MediaWorld | None = None
    photo: MediaId | None = None
    fetches: int = 0

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Perform a step of these flows.

        Returns:
            False when the step is not one of this module's.
        """
        return run_bound_step(_STEPS, self, keyword, step)

    def snapshot(self) -> bytes:
        """Digest Media's file and the records it made, which a Then step leaves as they were."""
        return b"" if self.media is None else self.media.snapshot()

    def _asking(self) -> PersonId:
        if self.coordinator is None:
            self.coordinator = self.scene.person("Valeria Montes", Role.COORDINATOR)
            self.scene.world.arrive(founding_record(self.scene.world.clock))
        return self.coordinator

    def _media(self) -> MediaWorld:
        assert self.media is not None, "the first Given imported the card"
        return self.media

    def _add_sequence(self, place: int, *, is_night: bool = False) -> SequenceId:
        """Give Media's fake view one sequence of the station, taken by day or by night."""
        sequence = SequenceId(uuid.uuid4())
        description = describe(sequence, place)
        photos = tuple(dataclasses.replace(each, is_night=is_night) for each in description.media)
        self.scene.world.consult.descriptions[sequence] = dataclasses.replace(
            description, media=photos
        )
        return sequence

    def _open(self) -> SequenceView:
        assert self.sequence is not None
        self.view = self.scene.world.service.get_sequence_view(self._asking(), self.sequence)
        return self.view

    def _list(self, filters: SequenceFilters) -> SequenceList:
        self.asked = filters
        self.listing = self.scene.world.service.get_sequence_listing(
            self._asking(), consult_scope(STATION), filters, SequenceOrder.CAMERA_ORDER
        )
        return self.listing

    def _add_field(self) -> ObservationFieldId:
        """Give the sequence one field, so the view has one to show."""
        assert self.sequence is not None
        field = ObservationFieldId(uuid.uuid4())
        self.scene.world.give_field(field, FieldReaders.EVERY_MEMBER)
        self.scene.world.give_field_of_a_sequence(self.sequence, field)
        return field

    # --- Flow V9, a sequence with no proposal

    def give_an_old_card(self, found: re.Match[str]) -> None:
        """Describe one sequence of a card that PACHA imported before it ran the model."""
        del found
        self.sequence = self._add_sequence(1)
        self._add_field()

    def nobody_ran_the_model(self, found: re.Match[str]) -> None:
        """Accept the Given that the fake reads already hold: no run covered the sequence."""
        del found
        assert self.sequence is not None
        assert not self.scene.world.consult.runs.get(self.sequence)

    def open_the_sequence(self, found: re.Match[str]) -> None:
        """Open the sequence through the view."""
        del found
        self._open()

    def shows_photos_and_fields(self, found: re.Match[str]) -> None:
        """The view holds the photo and the field."""
        del found
        view = self._open()
        assert len(view.media) == 1
        assert len(view.fields) == 1

    def says_who_runs_the_model(self, found: re.Match[str]) -> None:
        """The view says that the import came before automatic runs, which a person starts."""
        del found
        view = self._open()
        assert view.proposals == ()
        assert view.no_proposals_reason is NoProposalsReason.IMPORTED_BEFORE_AUTOMATIC_RUN

    def says_that_annotation_prepares(self, found: re.Match[str]) -> None:
        """The same reason tells the window that a batch prepares its own proposals."""
        self.says_who_runs_the_model(found)

    # --- Flow E1, nothing matches

    def give_day_sequences(self, found: re.Match[str]) -> None:
        """Seed the easy day sequences; no night sequence of the scene is easy by the rule."""
        del found
        for place in range(1, _EASY_DAY_SEQUENCES + 1):
            self._add_sequence(place)

    def give_night_sequences(self, found: re.Match[str]) -> None:
        """Seed the night sequences and let the scope cover every seeded sequence."""
        assert int(found["sequences"]) == _NIGHT_SEQUENCES
        for place in range(_NIGHT_SEQUENCES):
            self._add_sequence(_EASY_DAY_SEQUENCES + place + 1, is_night=True)
        self.scene.world.consult.covered[consult_scope(STATION)] = frozenset(
            self.scene.world.consult.descriptions
        )

    def ask_for_easy_nights(self, found: re.Match[str]) -> None:
        """Ask for the night sequences that are easy."""
        del found
        filters = _filters(day_or_night=DayOrNight.NIGHT, difficulty=_EASY)
        self._list(filters)

    def says_nothing_matches(self, found: re.Match[str]) -> None:
        """The list is empty and says so."""
        del found
        listing = self._list(self.asked)
        assert (listing.match_count, listing.lines) == (0, ())
        assert listing.nothing_matches is not None

    def names_the_filter(self, found: re.Match[str]) -> None:
        """The list names the difficulty and what it leaves out."""
        listing = self._list(self.asked)
        assert listing.nothing_matches is not None
        assert listing.nothing_matches.filter_leaving_out_most == "difficulty"
        assert listing.nothing_matches.matches_without_it == int(found["sequences"])

    def keeps_the_choices(self, found: re.Match[str]) -> None:
        """Asking again with the same choices returns the same answer."""
        del found
        before = self.listing
        assert self._list(self.asked) == before

    def remove_the_difficulty(self, found: re.Match[str]) -> None:
        """Ask again for the night sequences of any difficulty."""
        del found
        self._list(_filters(day_or_night=DayOrNight.NIGHT, difficulty=None))

    def lists_the_nights(self, found: re.Match[str]) -> None:
        """Every night sequence is listed, and no day sequence."""
        listing = self._list(self.asked)
        assert listing.match_count == int(found["sequences"])
        assert len(listing.lines) == int(found["sequences"])

    # --- Flow E2, a photo that fails its check

    def import_a_damaged_photo(self, found: re.Match[str]) -> None:
        """Import a card of three photos and damage the second one on this computer."""
        del found
        media = self.open_media()
        self.media = media
        people = media.ports.people
        assert isinstance(people, FakePeople)
        people.give(media.coordinator, Role.COORDINATOR)
        media.source.add_card(_CARD_FOLDER, burst(local(2025, 10, 5, 10, 0), [2, 3]))
        media.import_card(_CARD_FOLDER)
        [_, second, _] = sorted(media.card_media(), key=lambda row: row.timestamp)
        self.photo = MediaId(uuid.UUID(second.id))
        media.store.receive_file(self.photo, _DAMAGED)
        self._mark(FileState.UNVERIFIED)

    def damage_the_cloud_copy(self, found: re.Match[str]) -> None:
        """Put another file in the cloud store in the photo's place."""
        del found
        assert self.photo is not None
        self._media().cloud.files[self.photo] = _DAMAGED

    def open_the_imported_sequence(self, found: re.Match[str]) -> None:
        """Open the sequence of the card from what Media describes."""
        del found
        self._open_what_media_holds()

    def fails_again(self, found: re.Match[str]) -> None:
        """Media fetches the photo from the cloud store, and the copy fails its check too."""
        del found
        assert self.photo is not None
        media = self._media()
        fetched = media.service.get_medium(media.coordinator, self.photo)
        assert fetched.opens is False
        assert self.photo in media.cloud.fetched

    def shows_the_rest(self, found: re.Match[str]) -> None:
        """The view shows the three photos and marks the second as unverified."""
        del found
        view = self._open()
        assert len(view.media) == _PHOTOS
        assert [each.media for each in view.media if each.file_state is FileState.UNVERIFIED] == [
            self.photo
        ]

    def says_it_enters_no_batch(self, found: re.Match[str]) -> None:
        """The view marks the photo unverified, the state that keeps a sequence out of batches."""
        del found
        view = self._open()
        assert FileState.UNVERIFIED in {each.file_state for each in view.media}
        assert view.batches == ()

    def put_it_in_the_recycle_bin(self, found: re.Match[str]) -> None:
        """Move the photo to «Papelera», with the damaged copy still on this computer."""
        del found
        assert self.photo is not None
        self._mark(FileState.IN_THE_RECYCLE_BIN)
        self.fetches = len(self._media().cloud.fetched)

    def open_the_binned_sequence(self, found: re.Match[str]) -> None:
        """Open the sequence again, with the photo in «Papelera»."""
        del found
        self._open_what_media_holds()

    def shows_it_as_waiting(self, found: re.Match[str]) -> None:
        """The view holds the photo and marks it as waiting in «Papelera»."""
        del found
        [shown] = [each for each in self._open().media if each.media == self.photo]
        assert shown.file_state is FileState.IN_THE_RECYCLE_BIN

    def fetches_nothing(self, found: re.Match[str]) -> None:
        """The coordinator gets the copy of this computer, and the cloud store is not asked."""
        del found
        assert self.photo is not None
        media = self._media()
        assert media.service.get_medium(media.coordinator, self.photo).content == _DAMAGED
        assert len(media.cloud.fetched) == self.fetches

    def _mark(self, state: FileState) -> None:
        media = self._media()
        with media.own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
            MediaRow.update(file_state=state.value).where(MediaRow.id == str(self.photo)).execute()

    def _open_what_media_holds(self) -> None:
        described = describe_what_media_holds(self._media())
        self.scene.world.consult.descriptions.update(described)
        assert len(described) == 1
        self.sequence = next(iter(described))
        self._open()

    # --- Flow E3, an unreachable cloud store

    def give_a_card_of_another_computer(self, found: re.Match[str]) -> None:
        """Describe one sequence with a field and an annotator's answer."""
        del found
        self.sequence = self._add_sequence(1)
        field = self._add_field()
        self.scene.seed_answer(
            self.scene.person("Nuria Salas", Role.ANNOTATOR),
            self.sequence,
            field,
            assignment=AssignmentId(uuid.uuid4()),
            identifier=new_record_id(self.scene.world.clock.now()),
        )

    def holds_no_photo(self, found: re.Match[str]) -> None:
        """Accept the Given that the fake media view holds: none of the files is here."""
        del found
        assert self.sequence not in self.scene.world.media.here

    def has_no_internet(self, found: re.Match[str]) -> None:
        """Accept the Given: no read of the view asks the cloud store."""
        del found

    def shows_fields_answers_and_history(self, found: re.Match[str]) -> None:
        """The view shows the field with its one answer, and the answer in the history."""
        del found
        view = self._open()
        [shown] = view.fields
        assert shown.answer_count == 1
        assert HistoryEvent.ANSWER_ARRIVED in {entry.event for entry in view.history}

    def says_the_photos_wait(self, found: re.Match[str]) -> None:
        """The view says that the photos cannot be fetched."""
        del found
        assert self._open().media_unavailable is True


def _filters(*, day_or_night: DayOrNight, difficulty: float | None) -> SequenceFilters:
    partition: PartitionFilters = NO_FILTERS.partition_filters.model_copy(
        update={"day_or_night": day_or_night, "difficulty": difficulty}
    )
    return NO_FILTERS.model_copy(update={"partition_filters": partition})


def _row(
    keyword: Keyword, pattern: str, handler: Callable[[GapFlows, re.Match[str]], None]
) -> tuple[Keyword, re.Pattern[str], Callable[[GapFlows, re.Match[str]], None]]:
    return (keyword, re.compile(pattern), handler)


_STEPS: Final = [
    _row(
        Keyword.GIVEN, r"card EST11_R1 was imported before PACHA ran .+", GapFlows.give_an_old_card
    ),
    _row(
        Keyword.GIVEN,
        r"nobody has run the model on its sequences since",
        GapFlows.nobody_ran_the_model,
    ),
    _row(
        Keyword.WHEN,
        r".+, a coordinator, opens a sequence of card EST11_R1",
        GapFlows.open_the_sequence,
    ),
    _row(Keyword.THEN, r"PACHA shows its photos and fields", GapFlows.shows_photos_and_fields),
    _row(
        Keyword.THEN,
        r".+ no proposals and that .+ runs the model \(UC-33\)",
        GapFlows.says_who_runs_the_model,
    ),
    _row(
        Keyword.THEN,
        r".+ prepares its proposals during the annotation",
        GapFlows.says_that_annotation_prepares,
    ),
    _row(
        Keyword.GIVEN,
        r"station EST13 has no night sequence that is easy",
        GapFlows.give_day_sequences,
    ),
    _row(
        Keyword.GIVEN,
        r"(?P<sequences>\d+) night sequences of EST13 would match .+",
        GapFlows.give_night_sequences,
    ),
    _row(
        Keyword.WHEN,
        r".+ asks for the night sequences of station EST13 that are easy",
        GapFlows.ask_for_easy_nights,
    ),
    _row(Keyword.THEN, r"PACHA says that nothing matches", GapFlows.says_nothing_matches),
    _row(
        Keyword.THEN,
        r".+ filter by difficulty leaves out the most .+, and that (?P<sequences>\d+) would .+",
        GapFlows.names_the_filter,
    ),
    _row(Keyword.THEN, r"PACHA keeps the choices of .+", GapFlows.keeps_the_choices),
    _row(Keyword.WHEN, r".+ removes the filter by difficulty", GapFlows.remove_the_difficulty),
    _row(Keyword.THEN, r"PACHA lists the (?P<sequences>\d+) sequences", GapFlows.lists_the_nights),
    _row(
        Keyword.GIVEN,
        r"the second photo of a sequence of card EST09_R1 failed its check on import",
        GapFlows.import_a_damaged_photo,
    ),
    _row(
        Keyword.GIVEN,
        r"the cloud store's copy of the photo fails the check too",
        GapFlows.damage_the_cloud_copy,
    ),
    _row(
        Keyword.WHEN, r".+, a coordinator, opens the sequence", GapFlows.open_the_imported_sequence
    ),
    _row(
        Keyword.THEN,
        r"PACHA fetches the photo again from the cloud store, .+",
        GapFlows.fails_again,
    ),
    _row(
        Keyword.THEN,
        r"PACHA shows the rest of the sequence and names the photo that fails",
        GapFlows.shows_the_rest,
    ),
    _row(
        Keyword.THEN,
        r"PACHA says that the sequence enters no batch until .+",
        GapFlows.says_it_enters_no_batch,
    ),
    _row(
        Keyword.GIVEN,
        r"in a second case the second photo of the sequence is in «Papelera»",
        GapFlows.put_it_in_the_recycle_bin,
    ),
    _row(Keyword.WHEN, r"Valeria Montes opens the sequence", GapFlows.open_the_binned_sequence),
    _row(
        Keyword.THEN,
        r"PACHA shows the photo to .+, marked as waiting in «Papelera»",
        GapFlows.shows_it_as_waiting,
    ),
    _row(Keyword.THEN, r"PACHA fetches nothing again", GapFlows.fetches_nothing),
    _row(
        Keyword.GIVEN,
        r"a card of station EST13 was imported on another computer",
        GapFlows.give_a_card_of_another_computer,
    ),
    _row(
        Keyword.GIVEN,
        r"the computer of .+ holds none of the photos of its sequences",
        GapFlows.holds_no_photo,
    ),
    _row(Keyword.GIVEN, r"the field station has no internet", GapFlows.has_no_internet),
    _row(Keyword.WHEN, r".+ opens a sequence of that card", GapFlows.open_the_sequence),
    _row(
        Keyword.THEN,
        r"PACHA shows the sequence's fields, answers and history .+",
        GapFlows.shows_fields_answers_and_history,
    ),
    _row(
        Keyword.THEN,
        r"PACHA says that the photos cannot be fetched until the cloud store answers",
        GapFlows.says_the_photos_wait,
    ),
]

__all__ = ["GapFlows"]
