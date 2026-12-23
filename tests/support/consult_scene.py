"""The shared contract world of the eight queries that consult sequences and pending work.

The world founds an organisation and holds the following (UC-52, UC-51 V4, UC-33 E6):

- an annotation batch of three sequences that Wanda, Iker and Greta hold and answered, whose first
  sequence is Final and carries a model's proposal and two messages;
- a fresh annotation batch of three sequences that nobody answered;
- a review batch of two doubtful fields, both waiting in the review queue, and a third doubtful
  field that waits outside any batch;
- a description of each of the eight sequences, which the fake reads of Media and the Field
  register give (tests/support/consult_reads.py).

The queries read the module's own rows, so each clause is read from those rows and from the figures
of this scene (tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.consulting import MediumDescription, SequenceDescription
from pacha.shared_kernel.dtos import (
    BatchProgress,
    ConsultScope,
    InferenceRequest,
    InferenceScope,
    PartitionFilters,
    ReviewQueue,
    SequenceFilters,
    SequenceList,
    SequenceView,
    WhatToStart,
)
from pacha.shared_kernel.enumerations import (
    FieldProgress,
    FieldState,
    FileState,
    HistoryEvent,
    PartitionKind,
    ReviewHolding,
    ReviewReason,
    Role,
    SequenceOrder,
)
from pacha.shared_kernel.identifiers import (
    CameraId,
    CardId,
    DeploymentId,
    FieldOfASequenceId,
    MediaId,
    MessageId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    StationId,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import SEEDED_ARRIVAL, PartitionWorld
from tests.support.annotation_founding import founding_record
from tests.support.answers import insert_proposal
from tests.support.assign_queries import AssignScene

FIRST: Final = dt.datetime(2029, 12, 30, 8, 0, tzinfo=dt.UTC)
"""When the camera fired for the first sequence; each next one a minute later."""
IMPORTED: Final = dt.datetime(2029, 12, 31, 8, 0, tzinfo=dt.UTC)
"""When the card was imported."""
IMPORTER: Final = PersonId(uuid.UUID(int=12))
"""Who imported the card."""
NO_PARTITION_FILTERS: Final = PartitionFilters(
    camera=None,
    species=None,
    observation_type=None,
    species_basis=None,
    field_state=None,
    day_or_night=None,
    difficulty=None,
    confidence_band=None,
    individually_identified=None,
)
NO_FILTERS: Final = SequenceFilters(
    partition_filters=NO_PARTITION_FILTERS,
    card=None,
    batch=None,
    code=None,
    where=None,
    answered_by=None,
)
"""The filters of a listing that sets none."""
STATION: Final = StationId(uuid.UUID(int=7))
CAMERA: Final = CameraId(uuid.UUID(int=9))
DEPLOYMENT: Final = DeploymentId(uuid.UUID(int=8))
CARD: Final = CardId(uuid.UUID(int=10))
MODEL: Final = ModelId(uuid.UUID(int=11))
CONFIDENCE: Final = 0.18
"""How sure the model is of the first sequence, the lowest of the scene."""


def consult_scope(station: StationId) -> ConsultScope:
    """Make the scope of a listing that names one station and no period."""
    return ConsultScope(
        surveys=frozenset(),
        stations=frozenset({station}),
        deployments=frozenset(),
        prioritised_set=None,
        period_start=None,
        period_end=None,
    )


def code_of(position: int) -> str:
    """Give the code of the sequence at a place in the camera's order, counting from 1."""
    return f"INV01_R1-{position:04d}"


def describe(
    sequence: SequenceId, place: int, *, confidence: float | None = None
) -> SequenceDescription:
    """Describe a sequence as the fake reads of Media give it, with one available day medium.

    Args:
        sequence: The sequence.
        place: Its place in the camera's order, counting from 1; it fixes the code and the time.
        confidence: How sure the model is of it, or None before the model has run.

    Returns:
        Its description.
    """
    return SequenceDescription(
        sequence=sequence,
        code=code_of(place),
        station=STATION,
        camera=CAMERA,
        deployment=DEPLOYMENT,
        card=CARD,
        captured_at=FIRST + dt.timedelta(minutes=place),
        media=(MediumDescription(MediaId(uuid.uuid4()), FileState.AVAILABLE, is_night=False),),
        confidence=confidence,
        imported_at=IMPORTED,
        imported_by=IMPORTER,
    )


@dataclass
class ConsultScene:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """The coordinator's world, with the sequences, batches and queue that the queries read.

    Attributes:
        assign: The scene of the batches and the people, which the assign queries also read.
        scope: A scope that covers every sequence of the scene.
        sequences: The eight sequences in the camera's order: the answered batch's, the fresh
            batch's and the review batch's.
        messages: The two messages about the first sequence's field, oldest first.
    """

    assign: AssignScene
    scope: ConsultScope
    sequences: tuple[SequenceId, ...]
    messages: tuple[MessageId, MessageId]

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open the world in a folder and close its files at the end of the with block.

        Args:
            folder: A folder of the test's own.

        Yields:
            The scene.
        """
        with PartitionWorld.open(folder) as world:
            world.arrive(founding_record(world.clock))
            yield cls._build(AssignScene._build(world))  # noqa: SLF001  # pylint: disable=protected-access  # The scene is ours to build.

    @classmethod
    def _build(cls, assign: AssignScene) -> Self:
        world = assign.world
        sequences = (*assign.answered.sequences, *assign.fresh.sequences, *assign.review.sequences)
        scope = consult_scope(STATION)
        world.consult.covered[scope] = frozenset(sequences)
        for place, sequence in enumerate(sequences, start=1):
            world.consult.descriptions[sequence] = describe(
                sequence, place, confidence=CONFIDENCE if place == 1 else None
            )
        first = sequences[0]
        field = assign.answered.fields[0]
        row = assign.row_of(first)
        assign.scene.finalise(first, field)
        insert_proposal(world, first, row, (assign.values[0], CONFIDENCE, MODEL))
        for place, sequence in enumerate(assign.review.sequences):
            assign.offers.queue(sequence, assign.review.fields[0], _REASONS[place], waiting=True)
        assign.offers.queue(sequences[1], field, ReviewReason.ANSWERS_DISAGREE, waiting=True)
        made = cls(
            assign,
            scope,
            sequences,
            (add_message(world, row, "a", 1), add_message(world, row, "b", 2)),
        )
        made._arrive_answers()
        return made

    def _arrive_answers(self) -> None:
        # The seeded answers wait for their arrival, so give each the minute that it reached the
        # cloud store, in the order of their identifiers (tests/support/take.py).
        waiting = self.world.rows(
            "SELECT o.id FROM observation o JOIN answer a ON a.id = o.id"
            " WHERE o.arrived_at IS NULL ORDER BY o.id"
        )
        with self.world.own.transaction() as connection:
            for minute, (identifier,) in enumerate(waiting):
                connection.execute(
                    "UPDATE observation SET arrived_at = ? WHERE id = ?",
                    ((IMPORTED + dt.timedelta(minutes=minute)).isoformat(), str(identifier)),
                )

    def add_animal(
        self, sequence: SequenceId, field: ObservationFieldId, state: FieldState, text: str
    ) -> FieldOfASequenceId:
        """Give a field of a sequence a second row, as a second animal does, with one message.

        Args:
            sequence: The sequence.
            field: Its observation field, with a row already or with this as its first.
            state: Where the new row stands.
            text: The text of the one message that the new row holds.

        Returns:
            The new row.
        """
        row = FieldOfASequenceId(uuid.uuid4())
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
                " needs_another_expert, final_under_waiver, names_sensitive_species,"
                " disputed_blank, refused, arrived_at, sequence, shown_by, field)"
                " VALUES (?, ?, 0.0, 1, 0, 0, 0, 0, 0, ?, ?, '[]', ?)",
                (str(row), state.value, SEEDED_ARRIVAL, str(sequence), str(field)),
            )
        add_message(self.world, str(row), text, 3)
        return row

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.assign.world

    @property
    def coordinator(self) -> PersonId:
        """The coordinator who asks."""
        return self.assign.coordinator

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        return self.assign.snapshot()


_REASONS: Final = (ReviewReason.FLAG, ReviewReason.ANSWERS_DISAGREE)


def add_message(world: PartitionWorld, row: str, text: str, minute: int) -> MessageId:
    """Write one counted message of an annotator on a field of a sequence."""
    message = MessageId(uuid.uuid4())
    with world.own.transaction() as connection:
        connection.execute(
            "INSERT INTO message (id, text, written_at, author_role, instant, erased, sequence,"
            " author, addressed_to, points_to, replies_to, flagged_answer, escalation,"
            " field_of_a_sequence, counted) SELECT ?, ?, ?, 'annotator', NULL, 0, f.sequence,"
            " ?, NULL, NULL, NULL, NULL, NULL, f.id, 1 FROM field_of_a_sequence f WHERE f.id = ?",
            (
                str(message),
                text,
                (FIRST + dt.timedelta(minutes=minute)).isoformat(),
                str(uuid.uuid4()),
                row,
            ),
        )
    return message


def _listing(scene: ConsultScene, result: object) -> bool:
    assert isinstance(result, SequenceList)
    return (
        result.match_count == len(scene.sequences)
        and result.in_open_batch == len(scene.assign.answered.sequences) * 2
        and result.with_doubtful_fields == 3  # The scene queues three fields.
        and result.with_proposals == 1
        and result.nothing_matches is None
        and not result.current_model_untested
        and [line.sequence for line in result.lines] == list(scene.sequences)
    )


def _view(scene: ConsultScene, result: object) -> bool:
    assert isinstance(result, SequenceView)
    first = scene.sequences[0]
    events = [entry.event for entry in result.history]
    return (
        result.sequence == first
        and result.code == code_of(1)
        and len(result.media) == 1
        and [f.answer_count for f in result.fields] == [3]
        and result.fields[0].state is FieldState.FINAL
        and result.fields[0].answers is not None
        and [p.confidence for p in result.proposals] == [CONFIDENCE]
        and [(b.batch, b.holds_now) for b in result.batches]
        == [(scene.assign.answered.batch, True)]
        and events[:2] == [HistoryEvent.CAMERA_TOOK_IT, HistoryEvent.CARD_IMPORTED]
        and events.count(HistoryEvent.MODEL_RAN) == 1
        and events.count(HistoryEvent.ANSWER_ARRIVED) == 3  # Three people answered.
    )


def _queue(scene: ConsultScene, result: object) -> bool:
    assert isinstance(result, ReviewQueue)
    holdings = sorted(line.holding.value for line in result.lines)
    return (
        len(result.lines) == 3  # The scene queues three fields.
        and holdings
        == sorted(
            [
                ReviewHolding.HELD_BY_OPEN_REVIEW_BATCH.value,
                ReviewHolding.HELD_BY_OPEN_REVIEW_BATCH.value,
                ReviewHolding.WAITING_OUTSIDE_BATCH.value,
            ]
        )
        and result.nothing_matches is None
        and scene.assign.review.batch in {line.review_batch for line in result.lines}
    )


def _progress(scene: ConsultScene, result: object) -> bool:
    assert isinstance(result, BatchProgress)
    assign = scene.assign
    return (
        result.batch == assign.answered.batch
        and result.field_progress == (FieldProgress.ANSWERED,)
        and abs(result.share_complete - 1 / 3) < 1e-9  # One of three is Final.
        and result.holders == {assign.wanda, assign.iker, assign.greta}
    )


def _messages(scene: ConsultScene, result: object) -> bool:
    assert isinstance(result, list)
    return [message.text for message in result] == ["a", "b"] and all(
        message.field == scene.assign.answered.fields[0] and message.role is Role.ANNOTATOR
        for message in result
    )


def _start(scene: ConsultScene, result: object) -> bool:
    assert isinstance(result, WhatToStart)
    offered = {scene.assign.answered.batch, scene.assign.fresh.batch}
    return result.batches_on_offer == len(offered) and result.recommended in offered


def _answered(scene: ConsultScene, result: object) -> bool:
    return result == sorted(scene.assign.answered.sequences, key=str)


def _uncarried(scene: ConsultScene, result: object) -> bool:
    del scene
    return result == ["card", "answered_by"]


def _arrange_listing(scene: ConsultScene) -> dict[str, object]:
    return {"scope": scene.scope, "filters": NO_FILTERS, "order": SequenceOrder.CAMERA_ORDER}


def _arrange_uncarried(scene: ConsultScene) -> dict[str, object]:
    filters = NO_FILTERS.model_copy(update={"card": CARD, "answered_by": scene.assign.iker})
    return {
        "scope": scene.scope,
        "filters": filters,
        "partition_kind": PartitionKind.ANNOTATION_BATCHES,
    }


def _arrange_answered(scene: ConsultScene) -> dict[str, object]:
    asked = InferenceScope(
        cards=frozenset(),
        deployments=frozenset(),
        survey=None,
        batches=frozenset({scene.assign.answered.batch, scene.assign.fresh.batch}),
    )
    scene.world.consult.requested[asked] = frozenset(
        (*scene.assign.answered.sequences, *scene.assign.fresh.sequences)
    )
    return {"member": scene.assign.zoe, "request": InferenceRequest(scope=asked, named_model=None)}


def _arrange_conversation(scene: ConsultScene) -> dict[str, object]:
    return {
        "field_of_a_sequence": FieldOfASequenceId(
            uuid.UUID(scene.assign.row_of(scene.sequences[0]))
        )
    }


QUERIES: Final[
    dict[
        str,
        tuple[Callable[[ConsultScene], dict[str, object]], Callable[[ConsultScene, object], bool]],
    ]
] = {
    "get_sequence_listing": (_arrange_listing, _listing),
    "get_sequence_view": (lambda s: {"sequence": s.sequences[0]}, _view),
    "get_review_queue": (lambda s: {"scope": s.scope, "reason": None, "field": None}, _queue),
    "list_uncarried_filters": (_arrange_uncarried, _uncarried),
    "get_batch_progress": (lambda s: {"batch": s.assign.answered.batch}, _progress),
    "list_conversation_messages": (_arrange_conversation, _messages),
    "get_what_to_start": (lambda s: {"member": s.assign.zoe}, _start),
    "list_answered_sequences": (_arrange_answered, _answered),
}
"""What each query is asked in the scene, and what the scene's rows say it answers."""

_MEMBER_ONLY: Final = frozenset({"get_what_to_start", "list_answered_sequences"})


@dataclass
class ConsultBinding:
    """The contract binding of one of the eight queries.

    Attributes:
        operation: The query under test.
        scene: The world.
    """

    operation: str
    scene: ConsultScene

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for one query.

        Args:
            operation: The query's name.

        Returns:
            The binding's open_world.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with ConsultScene.open(folder) as scene:
                yield cls(operation, scene)

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the call: no clause of these queries breaks a condition, so every one is plain.

        Args:
            clause: The clause to arrange, which asks for the same call whatever it is.

        Returns:
            The service and the arguments of the call.
        """
        del clause  # A query with no exception breaks no precondition for a test.
        arrange, _ = QUERIES[self.operation]
        who = "member" if self.operation in _MEMBER_ONLY else "coordinator"
        asking = self.scene.assign.zoe if who == "member" else self.scene.coordinator
        return Call(self.scene.world.service, {who: asking, **arrange(self.scene)})

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        scene = self.scene
        if precondition.identifier == "P1":
            asking = call.arguments["member" if "member" in call.arguments else "coordinator"]
            return asking in scene.world.people.readings
        known = {scene.assign.answered.batch, scene.assign.fresh.batch, scene.assign.review.batch}
        named = {call.arguments["batch"]} if "batch" in call.arguments else set()
        filters = call.arguments.get("filters")
        if isinstance(filters, SequenceFilters) and filters.batch is not None:
            named.add(filters.batch)
        return named <= known

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether the result follows the contract's definition in this scene.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the call returned.

        Returns:
            True when the result is what the scene's rows give.
        """
        del call
        assert clause.identifier == "R", f"a query has no postcondition {clause.identifier}"
        _, read = QUERIES[self.operation]
        return read(self.scene, result)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the outbox received."""
        return self.scene.snapshot()
