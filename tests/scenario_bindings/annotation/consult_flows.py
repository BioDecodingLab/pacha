"""The steps of UC-52 Consult sequences that read the list, a sequence, the queue and a batch.

One world serves the flows main, V2, V3, V4, V5, V6 and V7. It founds an organisation, cuts an open
batch of twelve sequences, and gives each of 41 sequences a description that the fake reads of
Media and the Field register serve. Every When step calls the operation that its row names through
the service layer, and every Then step reads what the call returned (D-1047).
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.

import dataclasses
import datetime as dt
import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Final

import pytest

from pacha.annotation.consulting import (
    MediumDescription,
    SequenceDescription,
    uncarried_filters,
)
from pacha.annotation.errors import ConversationNotReadable
from pacha.shared_kernel.dtos import (
    BatchProgress,
    ConversationMessage,
    ReviewQueue,
    SequenceFilters,
    SequenceList,
    SequenceView,
)
from pacha.shared_kernel.enumerations import (
    ConfidenceBand,
    FieldState,
    FileState,
    HistoryEvent,
    PartitionKind,
    ReviewHolding,
    ReviewReason,
    Role,
    SequenceOrder,
    SequenceWhere,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    MediaId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    StationId,
)
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.annotation import PartitionWorld, station_scope
from tests.support.annotation_founding import founding_record
from tests.support.answers import insert_proposal
from tests.support.assign_queries import give_value, seed_vote
from tests.support.consult_scene import (
    CAMERA,
    CARD,
    DEPLOYMENT,
    FIRST,
    IMPORTED,
    IMPORTER,
    NO_FILTERS,
    STATION,
    consult_scope,
)
from tests.support.offer_scene import OfferScene
from tests.support.take import Offer, Scene

_REGISTRY: Final[list[tuple[Keyword, re.Pattern[str], Callable[..., None]]]] = []
_SEQUENCES: Final = 41
_IN_BATCH: Final = 12
_FIRST_CODE: Final = 400
"""The number of the first of the 41 codes, so that EST03_R1-0415 is the sixteenth."""
_THE_ONE: Final = 15
"""The place, from 0, of EST03_R1-0415 in the camera's order; the batch holds it."""
_DOUBTFUL: Final = 3
_MODEL: Final = ModelId(uuid.UUID(int=21))
_ARRIVALS: Final = dt.datetime(2030, 1, 9, 6, 0, tzinfo=dt.UTC)


def _step(keyword: Keyword, pattern: str) -> Callable[[Callable[..., None]], Callable[..., None]]:
    def register(method: Callable[..., None]) -> Callable[..., None]:
        _REGISTRY.append((keyword, re.compile(pattern), method))
        return method

    return register


@dataclass
class ConsultFlows:  # pylint: disable=too-many-instance-attributes,too-many-public-methods  # One scene and one method for each step.
    """The state of the consult flows over one wired module.

    Attributes:
        scene: The wired module with the people it made.
        founded: Whether the founding record has arrived.
        station: The station of the listing's scope.
        batch: The open batch of twelve sequences, once cut.
        sequences: The 41 sequences in the camera's order, once described.
        field: The species field that the batch asks.
        values: The two values of that field, a tapir and a deer.
        answerers: The annotators who answered the one sequence, by name.
        listing: The last list that a When step asked for.
        view: The last view that a When step asked for.
        queue: The last review queue that a When step asked for.
        uncarried: The last names of the filters that a partition cannot carry.
        shown: The names that the last Then step read, for a later step.
    """

    scene: Scene
    founded: bool = False
    station: StationId = STATION
    batch: Offer | None = None
    sequences: tuple[SequenceId, ...] = ()
    field_id: ObservationFieldId | None = None
    values: dict[str, FieldValueId] = field(default_factory=dict)
    answerers: dict[str, PersonId] = field(default_factory=dict)
    listing: SequenceList | None = None
    view: SequenceView | None = None
    queue: ReviewQueue | None = None
    uncarried: list[str] = field(default_factory=list)
    narrowed: SequenceFilters = NO_FILTERS
    progress: BatchProgress | None = None
    asked_filters: SequenceFilters = NO_FILTERS
    asked_order: SequenceOrder = SequenceOrder.CAMERA_ORDER
    asked_reason: ReviewReason | None = None
    opened: SequenceId | None = None
    asked_row: FieldOfASequenceId | None = None
    messages: list[ConversationMessage] = field(default_factory=list)

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    # --- the world

    def _found(self) -> None:
        if not self.founded:
            self.world.arrive(founding_record(self.world.clock))
            self.founded = True

    def _person(self, name: str, *roles: Role) -> PersonId:
        person = self.scene.people.get(name)
        if person is None:
            return self.scene.person(name, *roles)
        return self.world.people.give(person, *roles)

    @property
    def valeria(self) -> PersonId:
        """Valeria Montes, the coordinator, who holds the roles that the step gave her."""
        return self.scene.people["Valeria Montes"]

    def _describe(self, sequence: SequenceId, place: int, *, confidence: float | None) -> None:
        media = 3 if place == _THE_ONE else 1
        self.world.consult.descriptions[sequence] = SequenceDescription(
            sequence=sequence,
            code=f"EST03_R1-{_FIRST_CODE + place:04d}",
            station=self.station,
            camera=CAMERA,
            deployment=DEPLOYMENT,
            card=CARD,
            captured_at=FIRST + dt.timedelta(minutes=place),
            media=tuple(
                MediumDescription(MediaId(uuid.uuid4()), FileState.AVAILABLE, is_night=False)
                for _ in range(media)
            ),
            confidence=confidence,
            imported_at=IMPORTED,
            imported_by=IMPORTER,
        )

    def _forty_one(self, *, confidence: float = 0.3) -> None:
        """Cut the batch of twelve, which holds EST03_R1-0415, and describe all 41 sequences."""
        self._found()
        offers = OfferScene(self.scene)
        offer = offers.batch(sequences=_IN_BATCH)
        self.batch, self.field_id = offer, offer.fields[0]
        others = [SequenceId(uuid.uuid4()) for _ in range(_SEQUENCES - _IN_BATCH)]
        held = list(offer.sequences)
        # The batch holds the places 10 to 21 of the camera's order, which include the 16th.
        ordered = [*others[:10], *held, *others[10:]]
        self.sequences = tuple(ordered)
        for place, sequence in enumerate(ordered):
            self._describe(sequence, place, confidence=confidence)
        scope = consult_scope(self.station)
        self.world.consult.covered[scope] = frozenset(ordered)
        for sequence in others[:_DOUBTFUL]:
            offers.queue(sequence, self.field_id, ReviewReason.ANSWERS_DISAGREE, waiting=True)

    def _answered_by_two(self) -> None:
        """Let Lorena Castillo and Martín answer EST03_R1-0415 with different values."""
        assert self.batch is not None
        assert self.field_id is not None
        offers = OfferScene(self.scene)
        for place, name in enumerate(("tapir", "deer")):
            value = FieldValueId(uuid.uuid4())
            self.values[name] = value
            give_value(self.world, self.field_id, value, name, place)
        sequence = self.sequences[_THE_ONE]
        for name, species in (("Lorena Castillo", "tapir"), ("Martín", "deer")):
            person = self._person(name, Role.ANNOTATOR)
            self.answerers[name] = person
            taken = offers.take(person, self.batch)
            seed_vote(
                self.scene,
                person,
                sequence,
                self.field_id,
                self.values[species],
                assignment=AssignmentId(taken.identifier),
            )
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE field_of_a_sequence SET state = 'Open' WHERE sequence = ? AND field = ?",
                (str(sequence), str(self.field_id)),
            )
            for minute, (identifier,) in enumerate(
                connection.execute(
                    "SELECT id FROM observation WHERE sequence = ? ORDER BY id", (str(sequence),)
                ).fetchall()
            ):
                connection.execute(
                    "UPDATE observation SET arrived_at = ? WHERE id = ?",
                    ((_ARRIVALS + dt.timedelta(minutes=minute)).isoformat(), identifier),
                )
        row = self._row(sequence)
        insert_proposal(self.world, sequence, row, (self.values["tapir"], 0.3, _MODEL))

    def _row(self, sequence: SequenceId) -> str:
        assert self.field_id is not None
        found = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(sequence),
            str(self.field_id),
        )
        return str(found[0][0])

    # --- dispatch

    def given(self, step: Step) -> None:
        """Arrange the state that a Given step states."""
        self._run(Keyword.GIVEN, step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states."""
        self._run(Keyword.WHEN, step)

    def then(self, step: Step) -> bool:
        """Check what a Then step states; a failed check raises with its reason."""
        self._run(Keyword.THEN, step)
        return True

    def _run(self, keyword: Keyword, step: Step) -> None:
        for registered, pattern, method in _REGISTRY:
            found = pattern.fullmatch(step.text)
            if registered is keyword and found is not None:
                method(self, found)
                return
        message = f"UC-52 flow {step.flow} has no binding for the {keyword} step «{step.text}»"
        raise AssertionError(message)

    # --- Given

    @_step(Keyword.GIVEN, r"Valeria Montes is a coordinator who holds no expert role")
    def valeria_is_a_coordinator(self, found: re.Match[str]) -> None:
        """Make Valeria Montes a coordinator."""
        del found
        self._person("Valeria Montes", Role.COORDINATOR)

    @_step(Keyword.GIVEN, r"41 sequences of station EST03 .* 12 of them in an open batch .*")
    def forty_one_sequences(self, found: re.Match[str]) -> None:
        """Describe 41 very unsure sequences, 12 in an open batch and 3 with doubtful fields."""
        del found
        self._forty_one()

    @_step(Keyword.GIVEN, r"sequence EST03_R1-0415 has three photos, .*")
    def the_sequence_has_two_answers(self, found: re.Match[str]) -> None:
        """Let Lorena Castillo and Martín answer it differently."""
        del found
        self._answered_by_two()

    @_step(Keyword.GIVEN, r"in a second case Valeria Montes also holds the expert role")
    def valeria_is_also_an_expert(self, found: re.Match[str]) -> None:
        """Give Valeria Montes the expert role."""
        del found
        self._person("Valeria Montes", Role.COORDINATOR, Role.EXPERT)

    @_step(Keyword.GIVEN, r"in a third case Valeria Montes holds no expert role and holds batch .*")
    def valeria_holds_the_batch(self, found: re.Match[str]) -> None:
        """Let Valeria Montes hold the batch as an annotator, with the sequence still to answer."""
        del found
        assert self.batch is not None
        self._person("Valeria Montes", Role.COORDINATOR, Role.ANNOTATOR)
        OfferScene(self.scene).take(self.valeria, self.batch)
        # The third case is another case of the same sequence, so she has not shown its answers;
        # the take lands the record of her earlier showing, which the reset comes after.
        with self.world.own.transaction() as connection:
            connection.execute("UPDATE field_of_a_sequence SET shown_by = '[]'")

    @_step(Keyword.GIVEN, r"25 doubtful fields of «Muestreo 2026» .*")
    def twenty_five_doubtful_fields(self, found: re.Match[str]) -> None:
        """Queue 25 fields whose answers disagree, none held by a review batch."""
        del found
        self._forty_one()
        self._answered_by_two()
        offers = OfferScene(self.scene)
        assert self.field_id is not None
        # _forty_one queued the first three of the sequences outside the batch, so 22 more make 25.
        assert self.batch is not None
        outside = [s for s in self.sequences if s not in self.batch.sequences]
        for sequence in outside[_DOUBTFUL:25]:
            offers.queue(sequence, self.field_id, ReviewReason.ANSWERS_DISAGREE, waiting=True)

    @_step(
        Keyword.GIVEN,
        r"Valeria Montes, a coordinator, has narrowed the list to the sequences of station "
        r"EST07 .*",
    )
    def valeria_narrowed_the_list(self, found: re.Match[str]) -> None:
        """Narrow the list by the band of confidence and by who answered."""
        del found
        self._found()
        self._person("Valeria Montes", Role.COORDINATOR)
        lorena = self._person("Lorena Castillo", Role.ANNOTATOR)
        self.narrowed = NO_FILTERS.model_copy(
            update={
                "partition_filters": NO_FILTERS.partition_filters.model_copy(
                    update={"confidence_band": ConfidenceBand.VERY_UNSURE}
                ),
                "answered_by": lorena,
            }
        )

    @_step(Keyword.GIVEN, r"the list shows 41 sequences")
    def the_list_shows_forty_one(self, found: re.Match[str]) -> None:
        """Describe 41 sequences."""
        del found
        self._person("Valeria Montes", Role.COORDINATOR)
        self._forty_one(confidence=0.5)
        self._list(NO_FILTERS, SequenceOrder.CAMERA_ORDER)

    @_step(Keyword.GIVEN, r"the model is 0.18 sure of an Andean bear in a night sequence .*")
    def the_lowest_confidence(self, found: re.Match[str]) -> None:
        """Give the 31st sequence of the list the lowest confidence, 0.18, in a night medium."""
        del found
        night = self.sequences[30]
        described = self.world.consult.descriptions[night]
        self.world.consult.descriptions[night] = dataclasses.replace(
            described,
            confidence=0.18,
            media=tuple(
                MediumDescription(m.medium, m.state, is_night=True) for m in described.media
            ),
        )

    @_step(Keyword.GIVEN, r"Valeria Montes, a coordinator, reads sequence 5 of a list of 41")
    def valeria_reads_the_fifth(self, found: re.Match[str]) -> None:
        """List 41 sequences, of which she reads the fifth."""
        del found
        self._person("Valeria Montes", Role.COORDINATOR)
        self._forty_one()
        self._list(NO_FILTERS, SequenceOrder.CAMERA_ORDER)

    @_step(Keyword.GIVEN, r"the open batch EST26-0518-3c9e holds sequence EST03_R1-0415")
    def the_batch_holds_the_sequence(self, found: re.Match[str]) -> None:
        """Cut the batch that holds the sequence, which two annotators answered."""
        del found
        self._person("Valeria Montes", Role.COORDINATOR)
        self._forty_one()
        self._answered_by_two()

    @_step(
        Keyword.GIVEN, r"Bruno S., an annotator, flagged the count in sequence EST03_R1-0398, .*"
    )
    def bruno_flagged_the_count(self, found: re.Match[str]) -> None:
        """Seed the doubt that Bruno S. wrote, which points to the 12th second of a medium."""
        del found
        self._found()
        offer = OfferScene(self.scene).batch(sequences=1)
        self.batch, self.field_id = offer, offer.fields[0]
        self._say(self._person("Bruno S.", Role.ANNOTATOR), Role.ANNOTATOR, "doubt", 1, 12)

    @_step(Keyword.GIVEN, r"Irene Vásquez, an expert, replied to the doubt")
    def irene_replied(self, found: re.Match[str]) -> None:
        """Seed the reply of Irene Vásquez, an expert."""
        del found
        self._say(self._person("Irene Vásquez", Role.EXPERT), Role.EXPERT, "reply", 2, None)

    def _say(
        self, author: PersonId, role: Role, text: str, minute: int, seconds: int | None
    ) -> None:
        assert self.batch is not None
        assert self.field_id is not None
        row = self.scene.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(self.batch.sequences[0]),
            str(self.field_id),
        )
        if not row:
            self.world.give_field_of_a_sequence(self.batch.sequences[0], self.field_id)
            row = self.world.rows(
                "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
                str(self.batch.sequences[0]),
                str(self.field_id),
            )
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO message (id, text, written_at, author_role, instant, erased,"
                " sequence, author, addressed_to, points_to, replies_to, flagged_answer,"
                " escalation, field_of_a_sequence, counted) VALUES (?, ?, ?, ?, ?, 0, ?, ?,"
                " NULL, NULL, NULL, NULL, NULL, ?, 1)",
                (
                    str(uuid.uuid4()),
                    text,
                    (FIRST + dt.timedelta(minutes=minute)).isoformat(),
                    role.value,
                    None if seconds is None else seconds * 1_000_000,
                    str(self.batch.sequences[0]),
                    str(author),
                    str(row[0][0]),
                ),
            )

    # --- When

    def _listing_now(self) -> SequenceList:
        return self.world.service.get_sequence_listing(
            self.valeria, consult_scope(self.station), self.asked_filters, self.asked_order
        )

    def _list(self, filters: SequenceFilters, order: SequenceOrder) -> SequenceList:
        self.asked_filters, self.asked_order = filters, order
        self.listing = self._listing_now()
        return self.listing

    def _view_now(self) -> SequenceView:
        assert self.opened is not None
        return self.world.service.get_sequence_view(self.valeria, self.opened)

    def _open(self, sequence: SequenceId) -> SequenceView:
        self.opened = sequence
        self.view = self._view_now()
        return self.view

    def _queue_now(self) -> ReviewQueue:
        return self.world.service.get_review_queue(
            self.valeria, consult_scope(self.station), self.asked_reason, None
        )

    def _messages_now(self) -> list[ConversationMessage]:
        assert self.asked_row is not None
        return self.world.service.list_conversation_messages(self.valeria, self.asked_row)

    @_step(Keyword.WHEN, r"Valeria Montes asks for the sequences of station EST03 .*")
    def valeria_asks_for_the_sequences(self, found: re.Match[str]) -> None:
        """Ask for the very unsure sequences of the station."""
        del found
        filters = NO_FILTERS.model_copy(
            update={
                "partition_filters": NO_FILTERS.partition_filters.model_copy(
                    update={"confidence_band": ConfidenceBand.VERY_UNSURE}
                )
            }
        )
        self._list(filters, SequenceOrder.CAMERA_ORDER)

    @_step(Keyword.WHEN, r"Valeria Montes opens (EST03_R1-0415|the species of EST03_R1-0415)")
    def valeria_opens_the_sequence(self, found: re.Match[str]) -> None:
        """Open the sequence that two annotators answered."""
        del found
        self._open(self.sequences[_THE_ONE])

    @_step(Keyword.WHEN, r"Valeria Montes shows the answers on purpose after a warning")
    def valeria_shows_the_answers(self, found: re.Match[str]) -> None:
        """Show the answers of the species field, which leaves it out of her review work."""
        del found
        row = FieldOfASequenceId(uuid.UUID(self._row(self.sequences[_THE_ONE])))
        self.world.service.open_field_answers(self.valeria, {row})

    @_step(Keyword.WHEN, r"Valeria Montes asks for the review queue of «Muestreo 2026», .*")
    def valeria_asks_for_the_queue(self, found: re.Match[str]) -> None:
        """Ask for the doubtful fields whose answers disagree."""
        del found
        self.asked_reason = ReviewReason.ANSWERS_DISAGREE
        self.queue = self._queue_now()

    @_step(Keyword.WHEN, r"Valeria Montes asks to partition the sequences listed")
    def valeria_asks_to_partition(self, found: re.Match[str]) -> None:
        """Ask which of the narrowed filters an annotation partition cannot carry."""
        del found
        self.uncarried = self._uncarried_now()

    @_step(Keyword.WHEN, r"Valeria Montes, a coordinator, sorts the 41 sequences .*")
    def valeria_sorts_the_list(self, found: re.Match[str]) -> None:
        """Sort the list by the model's confidence, lowest first."""
        del found
        self._list(NO_FILTERS, SequenceOrder.MODEL_CONFIDENCE_LOWEST_FIRST)

    @_step(Keyword.WHEN, r"Valeria Montes asks for the next sequence")
    def valeria_asks_for_the_next(self, found: re.Match[str]) -> None:
        """Open the sixth sequence of the list she read, without listing again."""
        del found
        assert self.listing is not None
        self._open(self.listing.lines[5].sequence)

    @_step(Keyword.WHEN, r"Valeria Montes, a coordinator, opens the batch .* from sequence .*")
    def valeria_opens_the_batch(self, found: re.Match[str]) -> None:
        """Read the progress of the batch that holds the sequence."""
        del found
        assert self.batch is not None
        self.progress = self._progress_now()

    @_step(Keyword.WHEN, r"Valeria Montes opens the doubt on the count in sequence EST03_R1-0398")
    def valeria_opens_the_doubt(self, found: re.Match[str]) -> None:
        """Read the messages about the count."""
        del found
        assert self.batch is not None
        assert self.field_id is not None
        self.asked_row = FieldOfASequenceId(
            uuid.UUID(
                str(
                    self.world.rows(
                        "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
                        str(self.batch.sequences[0]),
                        str(self.field_id),
                    )[0][0]
                )
            )
        )
        self.messages = self._messages_now()

    def _progress_now(self) -> BatchProgress:
        assert self.batch is not None
        return self.world.service.get_batch_progress(self.valeria, self.batch.batch)

    def _uncarried_now(self) -> list[str]:
        return self.world.service.list_uncarried_filters(
            self.valeria,
            consult_scope(self.station),
            self.narrowed,
            PartitionKind.ANNOTATION_BATCHES,
        )

    # --- Then

    def _the_view(self) -> SequenceView:
        return self._view_now()

    @_step(Keyword.THEN, r"PACHA shows that 41 sequences match, .*")
    def forty_one_match(self, found: re.Match[str]) -> None:
        """Read the three counts of the list."""
        del found
        listing = self._listing_now()
        counts = (listing.match_count, listing.in_open_batch, listing.with_doubtful_fields)
        assert counts == (_SEQUENCES, _IN_BATCH, _DOUBTFUL)

    @_step(Keyword.THEN, r"PACHA lists the 41 sequences in the camera's order")
    def in_the_cameras_order(self, found: re.Match[str]) -> None:
        """Read that the list follows the order of the camera."""
        del found
        assert [line.sequence for line in self._listing_now().lines] == list(self.sequences)

    @_step(Keyword.THEN, r"PACHA shows its three photos with the detector's boxes and .*")
    def three_photos_and_proposals(self, found: re.Match[str]) -> None:
        """Read the three media and the proposal of the model."""
        del found
        view = self._the_view()
        assert (view.code, len(view.media)) == ("EST03_R1-0415", 3)
        assert [p.confidence for p in view.proposals] == [0.3]

    @_step(Keyword.THEN, r"PACHA shows the species Open with the answers of Lorena Castillo .*")
    def the_species_is_open(self, found: re.Match[str]) -> None:
        """Read the state, the authors and the disagreement."""
        del found
        species = self._the_view().fields[0]
        assert species.state is FieldState.OPEN
        assert species.answers is not None
        assert {a.author for a in species.answers} == set(self.answerers.values())
        assert species.answers_agree is False

    @_step(Keyword.THEN, r"PACHA shows the open batch EST26-0518-3c9e that holds the sequence")
    def the_batch_holds_it(self, found: re.Match[str]) -> None:
        """Read the batch that holds the sequence."""
        del found
        assert self.batch is not None
        assert [(b.batch, b.holds_now) for b in self._the_view().batches] == [
            (self.batch.batch, True)
        ]

    @_step(Keyword.THEN, r"PACHA shows the sequence's history, from the camera to the last answer")
    def the_history(self, found: re.Match[str]) -> None:
        """Read that the history starts at the camera and ends at the last answer."""
        del found
        events = [entry.event for entry in self._the_view().history]
        assert events[0] is HistoryEvent.CAMERA_TOOK_IT
        assert events[-1] is HistoryEvent.ANSWER_ARRIVED
        assert events.count(HistoryEvent.ANSWER_ARRIVED) == 2  # Two answered.

    @_step(Keyword.THEN, r"PACHA shows that the species has two answers, but neither who .*")
    def two_answers_and_nobody(self, found: re.Match[str]) -> None:
        """Read the count without the authors, for an expert who has not shown them."""
        del found
        species = self._the_view().fields[0]
        assert (species.answer_count, species.answers, species.answers_agree) == (2, None, None)

    @_step(Keyword.THEN, r"the species leaves the review work of Valeria Montes")
    def the_species_leaves_her_work(self, found: re.Match[str]) -> None:
        """Read that her showing is kept and that the answers now show."""
        del found
        row = self._row(self.sequences[_THE_ONE])
        assert str(self.valeria) in str(
            self.world.rows("SELECT shown_by FROM field_of_a_sequence WHERE id = ?", row)[0][0]
        )
        self._open(self.sequences[_THE_ONE])
        assert self._the_view().fields[0].answers is not None

    @_step(Keyword.THEN, r"PACHA shows only that the species has two answers that disagree")
    def only_the_disagreement(self, found: re.Match[str]) -> None:
        """Read the count and the disagreement without the authors, for a holder of the batch."""
        del found
        species = self._the_view().fields[0]
        assert (species.answer_count, species.answers, species.answers_agree) == (2, None, False)

    @_step(Keyword.THEN, r"PACHA shows neither who gave them, nor their doubts, .*")
    def nothing_else_until_she_answers(self, found: re.Match[str]) -> None:
        """Read that the conversation stays hidden too."""
        del found
        assert self._the_view().fields[0].answers is None
        row = FieldOfASequenceId(uuid.UUID(self._row(self.sequences[_THE_ONE])))
        with pytest.raises(ConversationNotReadable):
            self.world.service.list_conversation_messages(self.valeria, row)

    @_step(Keyword.THEN, r"PACHA shows the 25 doubtful fields, one per line, .*")
    def twenty_five_lines(self, found: re.Match[str]) -> None:
        """Read the 25 lines of the queue."""
        del found
        lines = self._queue_now().lines
        assert len(lines) == 25  # The scenario's figure.
        assert {line.reason for line in lines} == {ReviewReason.ANSWERS_DISAGREE}

    @_step(Keyword.THEN, r"all 25 show that they wait outside an open review batch")
    def all_wait_outside(self, found: re.Match[str]) -> None:
        """Read that no line is held by a review batch."""
        del found
        holdings = {line.holding for line in self._queue_now().lines}
        assert holdings == {ReviewHolding.WAITING_OUTSIDE_BATCH}

    @_step(Keyword.THEN, r"no field can be answered from the review queue")
    def nothing_to_answer_from_the_queue(self, found: re.Match[str]) -> None:
        """Read that asking for the queue wrote no record."""
        del found
        written = len(self.world.outbox.appended)
        self._queue_now()
        assert len(self.world.outbox.appended) == written

    @_step(Keyword.THEN, r"PACHA shows the two answers that disagree and who gave them")
    def the_two_answers_and_who(self, found: re.Match[str]) -> None:
        """Read the answers with their authors."""
        del found
        species = self._the_view().fields[0]
        assert species.answers is not None
        assert {a.author for a in species.answers} == set(self.answerers.values())
        assert species.answers_agree is False

    @_step(Keyword.THEN, r"PACHA opens a partition with EST07 as the scope and .*")
    def the_partition_opens(self, found: re.Match[str]) -> None:
        """Read that the scope's locks answer, and that the band stays among the filters."""
        del found
        assert self.narrowed.partition_filters.confidence_band is ConfidenceBand.VERY_UNSURE
        scope = station_scope(self.station)
        free = SequenceId(uuid.uuid4())
        OfferScene(self.scene).describe([free])
        self.world.reads.by_station[self.station] = {free}
        service = self.world.service
        service.get_last_batch_size(self.valeria, scope.kind)
        assert service.list_askable_fields(self.valeria, scope) != []
        assert service.list_scope_locks(self.valeria, scope) == []

    @_step(Keyword.THEN, r"PACHA says that it cannot carry the filter by who answered")
    def it_cannot_carry_who_answered(self, found: re.Match[str]) -> None:
        """Read the one filter that the partition cannot carry."""
        del found
        assert self._uncarried_now() == ["answered_by"]

    @_step(Keyword.THEN, r"only the sequences that no open annotation batch holds enter the .*")
    def only_the_free_sequences_enter(self, found: re.Match[str]) -> None:
        """Read that the partition's own rule needs no filter for «in no batch»."""
        del found
        free = self.narrowed.model_copy(update={"where": SequenceWhere.IN_NO_BATCH})
        assert uncarried_filters(free, PartitionKind.ANNOTATION_BATCHES) == ["answered_by"]

    @_step(Keyword.THEN, r"the first sequence of the list is the night sequence of EST03 .*")
    def the_night_sequence_is_first(self, found: re.Match[str]) -> None:
        """Read that the sequence with 0.18 comes first."""
        del found
        assert self._listing_now().lines[0].sequence == self.sequences[30]
        assert (
            self.world.consult.descriptions[self.sequences[30]].confidence == 0.18
        )  # The scenario's figure.

    @_step(Keyword.THEN, r"PACHA shows the sixth sequence of the list without going back .*")
    def the_sixth_sequence(self, found: re.Match[str]) -> None:
        """Read that the view is of the sixth sequence."""
        del found
        assert self.listing is not None
        assert self._the_view().sequence == self.listing.lines[5].sequence

    @_step(Keyword.THEN, r"PACHA shows the batch in the list of batches, with its progress .*")
    def the_batch_with_its_progress(self, found: re.Match[str]) -> None:
        """Read the progress and the people who hold the batch."""
        del found
        assert self.batch is not None
        progress = self._progress_now()
        assert progress.batch == self.batch.batch
        assert progress.holders == set(self.answerers.values())
        assert 0.0 <= progress.share_complete < 1.0

    @_step(Keyword.THEN, r"the list of batches is where Valeria Montes could free .*")
    def the_list_of_batches(self, found: re.Match[str]) -> None:
        """Accept the step, which names an act of UC-06 V8 and no operation of this use case."""
        del found

    @_step(Keyword.THEN, r"PACHA shows the doubt that Bruno S\. wrote with the flag, .*")
    def the_doubt_then_the_reply(self, found: re.Match[str]) -> None:
        """Read the two messages, oldest first."""
        del found
        messages = self._messages_now()
        assert [m.text for m in messages] == ["doubt", "reply"]
        assert [m.author for m in messages] == [
            self.scene.people["Bruno S."],
            self.scene.people["Irene Vásquez"],
        ]

    @_step(Keyword.THEN, r"each message shows its author, role and date, .*")
    def each_message_shows_its_parts(self, found: re.Match[str]) -> None:
        """Read the role, the date, the field and the moment that each message points to."""
        del found
        messages = self._messages_now()
        assert [m.role for m in messages] == [Role.ANNOTATOR, Role.EXPERT]
        assert all(m.field == self.field_id for m in messages)
        assert [m.instant for m in messages] == [dt.timedelta(seconds=12), None]
        assert messages[0].sent_at < messages[1].sent_at
