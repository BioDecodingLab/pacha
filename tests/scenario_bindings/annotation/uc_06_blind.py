"""The steps of V7 of UC-06: a blind batch, on which people draw boxes without a model's help.

The model ran on every sequence of the deployment before Alma partitions it, so each holds a
track that the detector found, with a box, a species and a sex that the models proposed. A blind
batch must hide all of it from the annotators who take it (UC-02 V17.1, D-796). Two annotators
take the accepted batch and draw their own boxes through the commands of UC-01 and UC-02. They
draw them within the When step that accepts the partition, so that each Then step only reads.
"""

import datetime as dt
import re
import uuid
from typing import TYPE_CHECKING, Final

from pacha.annotation.service import TYPE_FIELD_NAME
from pacha.shared_kernel.dtos import (
    AgreementScope,
    Box,
    BoxPlacement,
    FrameRef,
    Period,
)
from pacha.shared_kernel.enumerations import BatchKind, FieldReaders, Role
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldValueId,
    MediaId,
    ModelId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    TrackId,
)
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.annotation.uc_06_shared import land_written, run_step
from tests.support.annotation_founding import founding_record
from tests.support.answers import insert_proposal, insert_row
from tests.support.assign_queries import give_value
from tests.support.partition_data import FIRST_DAY, add_card, field_id, request_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_06 import PartitionScenario

_WEEK: Final = Period(start=dt.date(2026, 3, 1), end=dt.date(2026, 3, 7))
_HER_BOXES: Final = (
    Box(bbox_x=0.2, bbox_y=0.3, bbox_width=0.3, bbox_height=0.3),
    Box(bbox_x=0.6, bbox_y=0.5, bbox_width=0.2, bbox_height=0.2),
)
_ANNOTATORS: Final = ("Wanda", "Iker")


class BlindSteps:
    """Performs the steps of V7 over the world of one scenario."""

    def __init__(self, scenario: "PartitionScenario") -> None:
        """Keep the scenario whose world the steps arrange.

        Args:
            scenario: The coordinator's session of partitioning.
        """
        self._s = scenario
        self._sequences: list[SequenceId] = []
        self._people: dict[str, PersonId] = {}
        self._assignments: dict[str, AssignmentId] = {}
        self._steps: list[tuple[Keyword, re.Pattern[str], Callable[[re.Match[str]], None]]] = [
            (Keyword.GIVEN, re.compile(pattern), method)
            for pattern, method in (
                (r"the organisation has turned on the sex model", self._sex_model),
                (r'deployment "KUY09A", .* in the first week of March', self._week_of_sequences),
            )
        ]
        self._steps += [
            (Keyword.WHEN, re.compile(pattern), method)
            for pattern, method in (
                (r"Alma asks for batches of deployment .* marks them blind", self._ask_blind),
                (r"Alma accepts the partition", self._accept),
            )
        ]
        self._steps += [
            (Keyword.THEN, re.compile(pattern), method)
            for pattern, method in (
                (r"PACHA locks the whole deployment .* whatever the period", self._whole),
                (r"PACHA proposes one batch of 28 sequences .*", self._one_batch),
                (r"the annotators of the batch see no proposal .*", self._no_proposal),
                (r"the annotators draw their own boxes", self._own_boxes),
                (r"Measure inter-observer agreement takes its box score .*", self._box_score),
            )
        ]

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Perform a step of V7, if it is one of them.

        Args:
            keyword: Whether the step arranges, acts or reads.
            step: The step.

        Returns:
            True when this class performed it, False for a step of the background.
        """
        return run_step(self._steps, keyword, step)

    def _fields(self) -> frozenset[ObservationFieldId]:
        return frozenset({field_id("Especie"), field_id("Sexo")})

    # --- Given

    def _sex_model(self, found: re.Match[str]) -> None:
        del found
        world = self._s.world
        world.arrive(founding_record(world.clock))
        world.people.give(self._s.alma, Role.COORDINATOR)
        for name in ("Especie", "Sexo"):
            world.give_field(field_id(name), FieldReaders.EVERY_MEMBER)

    def _week_of_sequences(self, found: re.Match[str]) -> None:
        del found
        world = self._s.world
        self._sequences = add_card(
            world,
            card="KUY09_R1",
            station_code="KUY09",
            deployment_code="KUY09A",
            camera="A",
            count=28,
            per_day=4,
            first=FIRST_DAY.replace(month=3, day=1),
        )
        species = FieldValueId(uuid.uuid4())
        sex = FieldValueId(uuid.uuid4())
        give_value(world, field_id("Especie"), species, "tapir", 0)
        give_value(world, field_id("Sexo"), sex, "female", 0)
        for sequence in self._sequences:
            self._detect(sequence, {field_id("Especie"): species, field_id("Sexo"): sex})

    def _detect(
        self, sequence: SequenceId, proposed: dict[ObservationFieldId, FieldValueId]
    ) -> None:
        # What the detector and the species and sex models leave on a sequence they ran on.
        world = self._s.world
        medium = MediaId(uuid.uuid4())
        world.media.orders[sequence] = (medium,)
        track = TrackId(uuid.uuid4())
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'animal', 'detected', ?, NULL)",
                (str(track), str(sequence)),
            )
        model = ModelId(uuid.uuid4())
        for field, value in proposed.items():
            row = insert_row(world, sequence, field, track, state="Unannotated", needed=0)
            proposal = insert_proposal(world, sequence, str(row), (value, 0.9, model))
            with world.own.transaction() as connection:
                connection.execute(
                    "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation,"
                    " track) VALUES (?, '[0.1,0.1,0.2,0.2]', 'detected', 0.9, NULL, ?, ?, ?)",
                    (str(uuid.uuid4()), str(medium), proposal, str(track)),
                )

    # --- When

    def _ask_blind(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        s.scope = s.deployment_scope("KUY09A")
        s.period = _WEEK
        s.fields = self._fields()
        s.lock = s.new_lock()
        service = s.world.service
        service.get_last_batch_size(s.alma, BatchKind.ANNOTATION)
        service.list_askable_fields(s.alma, s.scope)
        service.list_scope_locks(s.alma, s.scope)
        s.world.service.lock_partition(s.alma, s.lock, s.scope)
        s.proposal = s.world.service.get_partition_proposal(
            s.alma,
            s.lock,
            request_of(s.scope, s.fields, size=100, blind=True, period=s.period),
        )

    def _accept(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        s.world.service.accept_partition(s.alma, s.lock, list(s.proposal.batches), 100)
        land_written(self._s.world)
        ((batch,),) = s.world.rows("SELECT id FROM batch")
        for name in _ANNOTATORS:
            self._take_and_draw(name, BatchId(uuid.UUID(str(batch))))

    def _take_and_draw(self, name: str, batch: BatchId) -> None:
        world = self._s.world
        person = PersonId(uuid.uuid4())
        world.people.give(person, Role.ANNOTATOR)
        self._people[name] = person
        world.service.take_batch(person, batch)
        (taken,) = world.outbox.appended[-1]
        land_written(self._s.world)
        self._assignments[name] = AssignmentId(taken.identifier)
        # Two photos, so that the box score has boxes of other photos to draw its chance from
        # (D-796).
        for sequence, box in zip(self._sequences[:2], _HER_BOXES, strict=True):
            (medium,) = world.media.orders[sequence]
            frame = FrameRef(medium=medium, instant=None)
            world.service.place_box(
                person, sequence, BoxPlacement(track=None, frame=frame, box=box)
            )
            land_written(self._s.world)

    # --- Then

    def _whole(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        (conflict,) = s.world.service.list_scope_locks(s.bruna, s.deployment_scope("KUY09A"))
        assert conflict.holder == s.alma
        assert conflict.asked_for == s.deployment_scope("KUY09A")

    def _one_batch(self, found: re.Match[str]) -> None:
        del found
        (batch,) = self._s.proposal.batches
        assert set(batch.sequences) == set(self._sequences)
        assert len(batch.sequences) == 28
        assert batch.blind
        assert not batch.carries_proposals

    def _no_proposal(self, found: re.Match[str]) -> None:
        # The sequence that PACHA shows next holds no proposal and no box of the detector, and
        # each sequence on which she drew lists her own track alone.
        del found
        service = self._s.world.service
        for name in _ANNOTATORS:
            shown = service.get_next_sequence(self._people[name], self._assignments[name])
            assert shown is not None
            assert shown.blind
            assert shown.proposals == ()
            assert all(box.box in _HER_BOXES for track in shown.tracks for box in track.boxes)
            assert all(track.boxes for track in shown.tracks)
            for sequence, drawn in zip(self._sequences[:2], _HER_BOXES, strict=True):
                (hers,) = service.list_tracks(self._people[name], sequence)
                assert [box.box for box in hers.boxes] == [drawn]

    def _own_boxes(self, found: re.Match[str]) -> None:
        # Each drew the animal on a track of her own, which the record of her box names. The two
        # boxes lie on each other, so both people's answers count on one track (UC-37 main.1).
        del found
        world, first = self._s.world, self._sequences[0]
        drawn = world.rows(
            "SELECT DISTINCT COALESCE(b.drawn_track, b.track) FROM bounding_box b"
            " JOIN observation o ON o.id = b.observation JOIN answer a ON a.id = o.id"
            " WHERE o.sequence = ?",
            str(first),
        )
        assert len(drawn) == len(_ANNOTATORS)
        shown = [world.service.list_tracks(self._people[name], first) for name in _ANNOTATORS]
        assert len({track.track for tracks in shown for track in tracks}) == 1

    def _box_score(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        ((batch,),) = s.world.rows("SELECT id FROM batch")
        scope = AgreementScope(
            surveys=frozenset(),
            deployments=frozenset(),
            batches=frozenset({BatchId(uuid.UUID(str(batch)))}),
            people=frozenset(),
            period_start=None,
            period_end=None,
        )
        s.world.reads.agreed[scope] = frozenset(self._sequences)
        ((type_field,),) = s.world.rows(
            "SELECT id FROM observation_field WHERE fixed = 1"
            " AND json_extract(name, '$.original') = ?",
            TYPE_FIELD_NAME,
        )
        asked = {ObservationFieldId(uuid.UUID(str(type_field)))}
        report = s.world.service.get_agreement_figures(s.alma, scope, asked, None)
        assert report.box_agreement is not None
        assert not report.box_agreement.no_blind_batch
        assert [score.batch for score in report.box_agreement.blind_batch_scores] == [
            uuid.UUID(str(batch))
        ]
