"""The scenario binding of UC-02, Annotate sequence, for the flows whose every operation has a body.

The flows main, V1, V2, V3, V5, V7, V11, V13, V14, V16, V18, V19 and V20 run now, and so do E1 to E5
and E8 to E15. V18 and E15 each stop as pending at a step that waits for an operation. V1, V7 and
V14 have their steps in ``uc_02_following.py``, where Models and datasets fills the boxes. V3, V5,
V13, V16 and V18 have their steps in ``uc_02_ranks.py``, ``uc_02_proposals.py``,
``uc_02_stretch.py``, ``uc_02_recompute.py`` and ``uc_02_guide.py``, and E2 has them in
``uc_02_recovery.py``. Every other flow reports pending with its reason from ``uc_02_waiting.py``,
and the task that binds a flow's steps adds the flow to ``_MINE``.

The world wires the real service, outbox, bus and subscriber over a file of its own, and fakes
what other modules do (tests/support/answers.py). Its batch asks a list field that plays the
species and the count, and a flow adds the behaviour, the sex or the life stage when its
background names them. The window counts the tracks of each species and sends that number as the
count (UC-02 main.3), so this world sends it too unless a step raises it.

The screen names each field and value through ``list_fields_to_answer``, because
``get_next_sequence`` gives no names (UC-02 main.1). Each step of main.1 therefore lists the
fields beside the next sequence, and the steps that read a name or a definition read that list.
Setting a sequence aside opens the next one without the list, as V11.1 calls no such query. The
world stores each name and definition as a wording, the form that query reads (D-807).
"""

# pylint: disable=too-many-lines  # One binding holds every step of the use case.

import datetime as dt
import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.annotation.answering import (
    COUNT_ABOVE_TRACKS,
    COUNT_COLUMN,
    MISSING_FIELD,
    SPECIES_COLUMN,
)
from pacha.annotation.domain import READY_DOUBT
from pacha.annotation.errors import FieldWithoutAnswer
from pacha.annotation.service import Annotation
from pacha.shared_kernel.dtos import (
    Box,
    BoxPlacement,
    CommentPreview,
    FieldAnswer,
    FieldToAnswer,
    FrameRef,
    HeightBand,
    RaisedCount,
    RuleViolation,
    SequenceAnswer,
    SequenceToAnswer,
)
from pacha.shared_kernel.enumerations import (
    AnswerKind,
    AssignmentState,
    FieldReaders,
    MediaKind,
    Role,
    TrackKind,
    ViolationSeverity,
)
from pacha.shared_kernel.files import database_digest, to_column
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    MediaId,
    ModelId,
    ObservationFieldId,
    TrackId,
)
from pacha.shared_kernel.records import Record
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.annotation import (
    uc_02_changes,
    uc_02_ending,
    uc_02_offline,
    uc_02_recovery,
)
from tests.scenario_bindings.annotation.uc_02_blank import BlankSteps
from tests.scenario_bindings.annotation.uc_02_changes import ChangeSteps
from tests.scenario_bindings.annotation.uc_02_complete import SEQUENCES, CompleteSteps
from tests.scenario_bindings.annotation.uc_02_doubts import DoubtSteps
from tests.scenario_bindings.annotation.uc_02_ending import EndingSteps
from tests.scenario_bindings.annotation.uc_02_following import FollowingSteps
from tests.scenario_bindings.annotation.uc_02_guide import GuideSteps
from tests.scenario_bindings.annotation.uc_02_offline import OfflineSteps
from tests.scenario_bindings.annotation.uc_02_people import PeopleSteps
from tests.scenario_bindings.annotation.uc_02_proposals import ProposalSteps
from tests.scenario_bindings.annotation.uc_02_ranks import RankSteps
from tests.scenario_bindings.annotation.uc_02_recompute import RecomputeSteps
from tests.scenario_bindings.annotation.uc_02_recovery import RecoverySteps
from tests.scenario_bindings.annotation.uc_02_repair import SEQUENCES as REPAIR_SEQUENCES
from tests.scenario_bindings.annotation.uc_02_repair import RepairSteps
from tests.scenario_bindings.annotation.uc_02_stretch import StretchSteps
from tests.scenario_bindings.annotation.uc_02_waiting import WAITING
from tests.support.annotation import PartitionWorld, wording_of
from tests.support.annotation_founding import founding_record
from tests.support.answers import START, AnswerScene, given_value, unseen
from tests.support.consensus import FakeExperts
from tests.support.coordinators import FakeCoordinators
from tests.support.media_beside import snapshot_of

_BAND: Final = HeightBand(from_metres=3500, to_metres=4000)
"""The invented 500 m band of station KUY03's altitude, which the main flow shows (UC-02 main.2)."""
# The dictionary gives the ready doubt in English; the screen and the record carry its Spanish.
_READY_TEXTS: Final = {"I don't know": READY_DOUBT}
_VARIANTS: Final = (1, 2, 3, 4, 5, 6, 7, 8, 11, 12, 13, 14, 16, 18, 19, 20)
_EXCEPTIONS: Final = (1, 2, 3, 4, 5, 8, 9, 10, 11, 12, 13, 14, 15)
_MINE: Final = frozenset(
    {"main", *(f"V{number}" for number in _VARIANTS), *(f"E{number}" for number in _EXCEPTIONS)}
)
"""The flows whose steps this binding performs; every other flow reports pending."""
_STEPS_WAIT: Final = "its steps wait for the task that builds the rest of UC-02's operations"
# E12's three instants, which the scenario gives on the days of the fake clock's start (a Monday).
_LAPTOP_TIME: Final = dt.datetime(2030, 1, 7, 23, 0, tzinfo=dt.UTC)
_DESKTOP_TIME: Final = dt.datetime(2030, 1, 8, 9, 0, tzinfo=dt.UTC)
_CONNECT_TIME: Final = dt.datetime(2030, 1, 8, 12, 0, tzinfo=dt.UTC)
_AN_HOUR: Final = dt.timedelta(hours=1)
# The batch of the main flow holds the answered sequence and the 105 left after it (UC-02 main.4),
# and V11's batch holds the clip and one sequence after it (UC-02 V11.1).
_SEQUENCES: Final = {
    "main": 106,
    "V11": 2,
    "V19": SEQUENCES,
    **REPAIR_SEQUENCES,
    **uc_02_changes.SIZES,
    **uc_02_ending.SIZES,
    **uc_02_offline.SIZES,
    **uc_02_recovery.SIZES,
}
_DEFINITION: Final = "Se desplaza paso a paso, sin prisa"
"""The invented one-line definition of the behaviour «Camina» (UC-02 main.2)."""
# The extra fields that a background names, with the Camtrap DP column each fills (D-083).
_EXTRA_FIELDS: Final = {"behaviour": "behavior", "sex": "sex", "life stage": "lifeStage"}


@dataclass
class AnswerWorld:  # pylint: disable=too-many-instance-attributes  # One annotator's screen.
    """A world for the flows of UC-02 that read the next sequence and record answers.

    Attributes:
        world: The wired module.
        scene: Nora's batch, taken, once the background identifies her.
        values: The values of the fields that a step names, by their names.
        fields: The extra fields that a background names, such as the sex.
        draft: What Nora answered on each track and has not saved yet.
        comment: Her comment on the answer, or None.
        shown: The sequence that the screen shows now.
        asked: The fields that the screen names for her assignment, with their choices.
        first_shown: The first sequence that the screen showed her.
        violations: The rules that her last save broke.
        refused: Whether PACHA refused her last save.
        preview: The preview of her comment.
        landed: The records that already arrived, so each lands once.
        folder: The scenario's folder, which holds Media's world beside this one in E1 and E14.
        stack: Closes the worlds that a step opens, at the scenario's end.
        guides: The steps of V18, which read the guide.
        stretch: The steps of V13, which mark a stretch of a clip.
        following: The steps of V1, V7 and V14, where the filling model follows an animal.
        proposals: The steps of V5, which accept proposals and remove an animal.
        recompute: The steps of V16, which make the proposals again on a brighter copy.
        recovery: The steps of E2, where the power goes off before she saves.
        experts: The experts on hand for the consensus rule; one is, whom no step names.
        ranks: The steps of V3, which answer a genus.
        doubts: The steps of V4, where she flags a field and an expert replies.
    """

    world: PartitionWorld
    scene: AnswerScene | None = None
    values: dict[str, FieldValueId] = field(default_factory=dict)
    fields: dict[str, ObservationFieldId] = field(default_factory=dict)
    draft: dict[TrackId, dict[ObservationFieldId, FieldAnswer]] = field(default_factory=dict)
    comment: str | None = None
    shown: SequenceToAnswer | None = None
    asked: list[FieldToAnswer] = field(default_factory=list)
    first_shown: SequenceToAnswer | None = None
    violations: list[RuleViolation] = field(default_factory=list)
    refused: bool = False
    preview: CommentPreview | None = None
    landed: set[object] = field(default_factory=set)
    folder: Path | None = None
    stack: ExitStack | None = None
    experts: FakeExperts = field(default_factory=FakeExperts)
    coordinators: FakeCoordinators = field(default_factory=FakeCoordinators)
    guides: GuideSteps = field(init=False)
    stretch: StretchSteps = field(init=False)
    following: FollowingSteps = field(init=False)
    proposals: ProposalSteps = field(init=False)
    complete: CompleteSteps = field(init=False)
    repair: RepairSteps = field(init=False)
    ranks: RankSteps = field(init=False)
    doubts: DoubtSteps = field(init=False)
    recompute: RecomputeSteps = field(init=False)
    changes: ChangeSteps = field(init=False)
    blank: BlankSteps = field(init=False)
    ending: EndingSteps = field(init=False)
    offline: OfflineSteps = field(init=False)
    people: PeopleSteps = field(init=False)
    recovery: RecoverySteps = field(init=False)

    def __post_init__(self) -> None:
        """Make the steps of the flows that have a module of their own, over this world."""
        self.recompute = RecomputeSteps(self)
        self.complete = CompleteSteps(self)
        self.repair = RepairSteps(self)
        self.proposals = ProposalSteps(self)
        self.guides = GuideSteps(self)
        self.stretch = StretchSteps(self)
        self.following = FollowingSteps(self)
        self.ranks = RankSteps(self, self.experts)
        self.doubts = DoubtSteps(self)
        self.changes = ChangeSteps(self)
        self.blank = BlankSteps(self)
        self.ending = EndingSteps(self, self.changes)
        self.offline = OfflineSteps(self, self.changes)
        self.people = PeopleSteps(self)
        self.recovery = RecoverySteps(self)

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        experts, coordinators = FakeExperts(), FakeCoordinators()
        experts.grant(Role.EXPERT, START)
        with (
            PartitionWorld.open(folder, experts=experts, coordinators=coordinators) as world,
            ExitStack() as stack,
        ):
            yield cls(world, folder=folder, stack=stack, experts=experts, coordinators=coordinators)

    @property
    def _scene(self) -> AnswerScene:
        return self.scene_now

    @property
    def scene_now(self) -> AnswerScene:
        """Nora's batch, once the background identifies her."""
        if self.scene is None:
            message = "the background identifies Nora before any other step"
            raise AssertionError(message)
        return self.scene

    @property
    def _service(self) -> Annotation:
        return self.world.service

    def land_what_was_written(self) -> None:
        """Let every record that the service wrote since the last arrival arrive, in order."""
        self._land_what_was_written()

    def _land_what_was_written(self) -> None:
        # The cloud store receives the batch, the take and the answers in the order written.
        written = [record for batch in self.world.outbox.appended for record in batch]
        waiting = [r for r in written if r.identifier not in self.landed]
        self.landed.update(r.identifier for r in waiting)
        self.world.arrive(*waiting)

    def _answers_of_nora(self) -> list[tuple[object, ...]]:
        # One row per answer: its kind, whether it counts and is flagged, its field and number.
        return self.world.rows(
            "SELECT a.answer_kind, a.counted, a.flagged, s.field, o.number_value, a.id"
            " FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence s ON s.id = o.field_of_a_sequence"
            " WHERE a.classified_by = ? ORDER BY s.field",
            str(self._scene.holder),
        )

    def _species_answer(self) -> tuple[object, ...]:
        (species,) = [row for row in self._answers_of_nora() if row[3] == str(self._scene.listed)]
        return species

    def _tracks(self) -> list[TrackId]:
        rows = self.world.rows(
            "SELECT id FROM track WHERE sequence = ? ORDER BY number", str(self._scene.sequence)
        )
        return [TrackId(uuid.UUID(str(row[0]))) for row in rows]

    # --- Given

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        _refuse_other_flows(step)
        parts = (
            self.changes,
            self.blank,
            self.ending,
            self.people,
            self.offline,
            self.complete,
            self.repair,
            self.proposals,
            self.stretch,
            self.following,
            self.recompute,
            self.ranks,
            self.doubts,
        )
        if any(part.given(step) for part in parts):
            return
        text = step.text
        arrange: dict[str, Callable[[Step], None]] = {
            "an organisation with the default consensus rule": self._found,
            'annotator "Nora" is identified': self._identify,
            "a sequence with one track of a small animal": self._small_cat,
            "Nora opens PACHA for the first time": self._first_time,
            "the batch asks the species, the count, the behaviour, the sex and the life stage": (
                lambda _: self.ask("behaviour", "sex", "life stage")
            ),
            "the batch asks for the species, the count and the sex": lambda _: self.ask("sex"),
            "the batch holds a sequence of three photos and a clip taken at night at station"
            ' "KUY03"': self._night_media,
            "the model is less sure of that sequence than of any other sequence already"
            " prepared": self._least_sure,
            "Nora is halfway through a clip with three Andean guans": self._three_guans,
            "Nora has repaired two tracks and labelled one": self._half_done,
            "Nora has repaired two tracks of a clip with three Andean guans and labelled one": (
                self._interrupted_clip
            ),
            "a clip shows seven Andean guans crossing in a group, too many to box one by one": (
                self._unboxed_group
            ),
        }
        if text.startswith("Nora holds an assignment, Being worked, on batch"):
            self._being_worked()
        elif text.startswith('the model proposes "fox" at 60 per cent'):
            self._propose(step)
        elif text.startswith("Nora answers") and "on the laptop, offline" in text:
            self._laptop_answer(step)
        elif text.startswith("Nora answers") and "on the desktop of the organisation" in text:
            self._desktop_answer(step)
        elif text in arrange:
            arrange[text](step)
        else:
            self._unknown(step)

    def _found(self, step: Step) -> None:
        # The founding record gives the organisation its rule's first version (UC-37).
        del step
        self.world.arrive(founding_record(self.world.clock))

    def _identify(self, step: Step) -> None:
        assert self.folder is not None, "the world opens in a folder of the scenario's own"
        held, media = self.repair.open_media(step.flow, self.folder)
        if step.flow in uc_02_changes.ON_THE_LAPTOP:
            assert self.stack is not None
            held = self.changes.open_laptop(self.stack, self.folder, step.flow)
        self.scene = AnswerScene.take(
            self.world, sequences=_SEQUENCES.get(step.flow, 1), held=held, media=media
        )
        scene = self.scene
        self.world.media.orders[scene.sequence] = scene.media
        self.repair.arranged()
        self.one_animal_track()
        # The species and the count fill their Camtrap DP columns, which the count rule and the
        # raised counts read (UC-02 E5).
        self._column(scene.listed, SPECIES_COLUMN)
        self._column(scene.number, COUNT_COLUMN)

    def _small_cat(self, step: Step) -> None:
        del step
        self.one_animal_track()
        if "Leopardus" not in self.values:
            self.add_value("Leopardus")

    def _column(self, observation_field: ObservationFieldId, column: str) -> None:
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET camtrap_column = ? WHERE id = ?",
                (column, str(observation_field)),
            )

    def one_animal_track(self) -> None:
        """Make the sequence's one track an animal, whose species takes one value (D-688)."""
        scene = self._scene
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE track SET kind = ? WHERE id = ?", (TrackKind.ANIMAL.value, str(scene.track))
            )
            connection.execute(
                "UPDATE observation_field SET several_values = 0 WHERE id = ?", (str(scene.listed),)
            )

    def add_value(
        self, name: str, *, on: ObservationFieldId | None = None, definition: str | None = None
    ) -> FieldValueId:
        """Add a value to a field, which the steps of other modules of this binding also use."""
        value = FieldValueId(uuid.uuid4())
        # Annotation's file keeps a value's name and definition as wordings (D-807).
        wording = None if definition is None else to_column(wording_of(definition))
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                " added_at, retired, field, position) VALUES (?, ?, ?, 0, NULL, ?, 0, ?, 3)",
                (
                    str(value),
                    to_column(wording_of(name)),
                    wording,
                    START.isoformat(),
                    str(on or self._scene.listed),
                ),
            )
        self.values[name] = value
        return value

    def named_value(self, name: str) -> FieldValueId:
        """Give the value of the list field that a step names, adding it when it is new."""
        return self.values.get(name) or self.add_value(name)

    def ask(self, *names: str) -> None:
        """Make the batch ask the extra fields that a step names, on the sequence's track."""
        # The batch's own records land first, since their arrival writes the fields that the batch
        # asks and would undo the fields that this step adds.
        self.land_what_was_written()
        # The coordinator's batch asks each extra field of every member, on the sequence's track.
        scene = self._scene
        for name in names:
            asked = ObservationFieldId(uuid.uuid4())
            self.world.give_field(asked, FieldReaders.EVERY_MEMBER)
            self._column(asked, _EXTRA_FIELDS[name])
            with self.world.own.transaction() as connection:
                connection.execute(
                    "INSERT INTO annotation_batch_asked_fields (annotation_batch,"
                    " observation_field) VALUES (?, ?)",
                    (str(scene.offer.batch), str(asked)),
                )
            scene.give_row(asked, scene.track, scene.sequence)
            self.fields[name] = asked
        if "behaviour" in self.fields:
            self.add_value("Camina", on=self.fields["behaviour"], definition=_DEFINITION)
        if "life stage" in self.fields:
            self.add_value("adult", on=self.fields["life stage"])

    def _being_worked(self) -> None:
        scene = self._scene
        with self.world.own.transaction() as connection:
            connection.execute(
                "UPDATE assignment SET state = ?, opened_at = ? WHERE id = ?",
                (AssignmentState.BEING_WORKED.value, START.isoformat(), str(scene.assignment)),
            )

    def _night_media(self, step: Step) -> None:
        del step
        scene = self._scene
        photo, clip = MediaId(uuid.uuid4()), MediaId(uuid.uuid4())
        self.world.media.orders[scene.sequence] = (*scene.media, photo, clip)
        self.world.media.kinds[clip] = MediaKind.CLIP
        facts = self.world.reads.facts
        facts[scene.sequence] = replace(facts[scene.sequence], station_code="KUY03")
        self.world.reads.bands[facts[scene.sequence].deployment] = _BAND

    def _propose(self, step: Step) -> None:
        model = ModelId(uuid.uuid4())
        for name, probability in zip(step.quoted, (0.6, 0.4), strict=True):
            self._scene.propose(self.named_value(name), probability, model)

    def _least_sure(self, step: Step) -> None:
        # Every other sequence already carries a surer result of the model (UC-02 main.2).
        del step
        facts = self.world.reads.facts
        for sequence in self._scene.offer.sequences:
            sure = 0.6 if sequence == self._scene.sequence else 0.9
            facts[sequence] = replace(facts[sequence], confidence=sure)

    def _three_guans(self, step: Step) -> None:
        del step
        scene = self._scene
        scene.add_track()
        scene.add_track()
        self.world.media.kinds[scene.media[0]] = MediaKind.CLIP
        self.named_value("Andean guan")

    def _travel_to(self, instant: dt.datetime) -> None:
        # The fake clock only moves forward, as the notaries' time does (D-371).
        self.world.clock.advance(instant - self.world.clock.now())

    def _land_at(self, instant: dt.datetime, records: list[Record]) -> None:
        # The harness stamps each arrival one minute after the fake clock's start for each count,
        # so the count is set to the minute of the instant that the scenario gives.
        minutes = int((instant - START) / dt.timedelta(minutes=1))
        self.world.minutes = max(self.world.minutes, minutes - 1)
        self.landed.update(record.identifier for record in records)
        self.world.arrive(*records)

    def _written_since(self) -> list[Record]:
        written = [record for batch in self.world.outbox.appended for record in batch]
        return [record for record in written if record.identifier not in self.landed]

    def _laptop_answer(self, step: Step) -> None:
        # The batch and the take arrived long before, and her laptop keeps the answer in its
        # outbox, since it has no connection (UC-02 E12).
        self._land_what_was_written()
        self._travel_to(_LAPTOP_TIME)
        scene = self._scene
        scene.record(scene.answer(self._species_on(step.quoted[0])[scene.listed], number="1"))

    def _desktop_answer(self, step: Step) -> None:
        self._travel_to(_DESKTOP_TIME)
        scene = self._scene
        scene.record(scene.answer(self._species_on(step.quoted[0])[scene.listed], number="1"))
        # The desktop has its connection, so only this act's records arrive now.
        self._land_at(_DESKTOP_TIME, list(self.world.outbox.appended[-1]))

    def _laptop_connects(self, step: Step) -> None:
        del step
        self._travel_to(_CONNECT_TIME)
        scene = self._scene
        # E12.2: the answer still waits in her outbox, so PACHA marks its time as estimated.
        self._service.mark_time_estimated(scene.holder, scene.sequence, scene.listed)
        self._land_at(_CONNECT_TIME, self._written_since())
        # E12.1: her older answer arrived last, so the later answer stays Current.
        self._service.supersede_earlier_answer(scene.holder, scene.sequence, scene.listed)
        self._land_at(_CONNECT_TIME, self._written_since())

    def _half_done(self, step: Step) -> None:
        # Her repairs keep the tracks as they now stand; she labelled only the first one.
        del step
        first, *repaired = self._tracks()
        self.draft = {first: self._species_on("Andean guan"), **{t: {} for t in repaired}}

    def _interrupted_clip(self, step: Step) -> None:
        self._three_guans(step)
        self._half_done(step)
        self.recovery.make_the_clip_the_surest()

    def _unboxed_group(self, step: Step) -> None:
        # No detector box covers the group, so the sequence starts without a track (UC-02 E5).
        del step
        scene = self._scene
        with self.world.own.transaction() as connection:
            connection.execute("DELETE FROM bounding_box WHERE track = ?", (str(scene.track),))
            connection.execute(
                "DELETE FROM field_of_a_sequence WHERE track = ?", (str(scene.track),)
            )
            connection.execute("DELETE FROM track WHERE id = ?", (str(scene.track),))
        self.world.media.kinds[scene.media[0]] = MediaKind.CLIP
        self.named_value("Andean guan")

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        _refuse_other_flows(step)
        parts = (
            self.changes,
            self.blank,
            self.ending,
            self.people,
            self.offline,
            self.complete,
            self.repair,
            self.guides,
            self.stretch,
            self.following,
            self.proposals,
            self.recompute,
            self.recovery,
            self.ranks,
            self.doubts,
        )
        if any(part.when(step) for part in parts):
            return
        text = step.text
        acts: dict[str, Callable[[Step], None]] = {
            "Nora flags the species and writes no doubt": self._flag,
            "Nora asks for the next sequence of the batch": self._open_next,
            "Nora asks for the first sequence": self._open_first,
            'Nora answers the species "Andean fox"': self._name_species,
            'Nora answers "tapir"': self._name_species,
            'Nora answers the behaviour "Camina", the sex "No se ve" and the life stage "adult"': (
                self._answer_the_rest
            ),
            "the laptop connects at 12:00 and its answer arrives last": self._laptop_connects,
            "Nora saves the answer": lambda _: self.save(),
            "Nora sets the sequence aside": self._set_aside,
            "Nora reaches the end of the batch": self._reach_the_end,
            "Nora finishes the clip": self._finish_the_clip,
            'Nora answers "margay" and adds the comment "the tail looks long"': self._comment,
            "Nora confirms the comment": lambda _: self.save(),
            "Nora boxes the three guans that Nora can follow": self._box_three,
            "Nora raises the count to 7 and saves": self._raise_count,
            "Nora saves again": lambda _: self.save(second_look=True),
            "Nora tries to save without the sex": lambda _: self.save(),
            'Nora answers the sex "No se ve", because the photos were taken at night, and saves': (
                self._unseen_sex
            ),
        }
        act = acts.get(text)
        if act is None:
            self._unknown(step)
        assert act is not None  # _unknown raises, so an act exists past this line.
        act(step)

    def record_now(self, species: FieldAnswer) -> None:
        """Save the species and the count of the one track at once, as V2 and V3 do.

        Args:
            species: Nora's answer to the species.
        """
        scene = self._scene
        scene.record(scene.answer(species, number=str(len(self._tracks()))))
        self._land_what_was_written()

    def _flag(self, step: Step) -> None:
        del step
        self.record_now(self._scene.flag(None))

    def _ask_next(self, step: Step) -> None:
        del step
        self.shown = self._service.get_next_sequence(self._scene.holder, self._scene.assignment)
        self.first_shown = self.first_shown or self.shown

    def _open_next(self, step: Step) -> None:
        # The screen opens the next sequence with the names and choices of the fields she answers,
        # which list_fields_to_answer alone gives (UC-02 main.1).
        self._ask_next(step)
        scene = self._scene
        self.asked = self._service.list_fields_to_answer(scene.holder, scene.assignment)

    def _open_first(self, step: Step) -> None:
        # The first sequence comes with the guide that the screen lists beside it (UC-02 V18.1).
        self._open_next(step)
        self.guides.shown = self.guides.list_parts(from_help=False)

    def _first_time(self, step: Step) -> None:
        # Nora has not closed the guide, so the first sequence brings it (UC-02 V18).
        self._found(step)
        self._identify(step)

    def _species_on(self, name: str) -> dict[ObservationFieldId, FieldAnswer]:
        return {self._scene.listed: self._scene.chose(self.named_value(name))}

    def _name_species(self, step: Step) -> None:
        self.draft = {self._scene.track: self._species_on(step.quoted[-1])}

    def _answer_the_rest(self, step: Step) -> None:
        behaviour, _, stage = step.quoted
        given = self.draft[self._scene.track]
        given[self.fields["behaviour"]] = given_value(
            self.fields["behaviour"], str(self.values[behaviour])
        )
        given[self.fields["sex"]] = unseen(self.fields["sex"])
        given[self.fields["life stage"]] = given_value(
            self.fields["life stage"], str(self.values[stage])
        )

    def _unseen_sex(self, step: Step) -> None:
        del step
        self.draft[self._scene.track][self.fields["sex"]] = unseen(self.fields["sex"])
        self.save()

    def _sequence_answer(self, *, second_look: bool = False) -> SequenceAnswer:
        # The window counts the tracks of each species and sends that number as the count,
        # unless she raised it herself (UC-02 main.3, E5).
        scene = self._scene
        species = [g[scene.listed].value for g in self.draft.values() if scene.listed in g]
        given: dict[TrackId, tuple[FieldAnswer, ...]] = {}
        for track, answers in self.draft.items():
            sent = dict(answers)
            if scene.listed in sent and scene.number not in sent:
                same = species.count(sent[scene.listed].value)
                sent[scene.number] = given_value(scene.number, str(same))
            given[track] = tuple(sent.values())
        return scene.answer_tracks(given, comment=self.comment, second_look_confirmed=second_look)

    def save(self, *, second_look: bool = False) -> None:
        """Check and save what she answered on each track, as the screen does.

        Args:
            second_look: Whether she confirms the answer after PACHA asked her to look again.
        """
        # The screen checks the answer, then saves it. An error blocks the save, and the save
        # refuses it too (UC-02 E8.1). A warning saves the answer and asks for a second look, and
        # saving again confirms the answer as it stands (UC-02 E5.1, D-305).
        scene = self._scene
        answer = self._sequence_answer(second_look=second_look)
        self.violations = self._service.list_rule_violations(scene.holder, scene.sequence, answer)
        severities = {v.severity for v in self.violations}
        self.refused = ViolationSeverity.ERROR in severities
        if self.refused:
            with pytest.raises(FieldWithoutAnswer):
                scene.record(answer)
            return
        scene.record(answer)
        self._land_what_was_written()

    def _set_aside(self, step: Step) -> None:
        scene = self._scene
        partial = scene.answer_tracks({t: tuple(g.values()) for t, g in self.draft.items()})
        self._service.set_aside_sequence(scene.holder, scene.assignment, scene.sequence, partial)
        self._ask_next(step)

    def _reach_the_end(self, step: Step) -> None:
        # She answers every sequence after the clip, which brings the clip back last (UC-02 V11.2).
        scene = self._scene
        for sequence in scene.offer.sequences[1:]:
            track = scene.add_track(sequence)
            given = (scene.chose(self.named_value("Andean guan")), given_value(scene.number, "1"))
            scene.record(scene.answer_tracks({track: given}, sequence=sequence), sequence=sequence)
        self._land_what_was_written()
        self._open_next(step)

    def _finish_the_clip(self, step: Step) -> None:
        del step
        self.draft = {track: self._species_on("Andean guan") for track in self._tracks()}
        self.save()

    def _comment(self, step: Step) -> None:
        species, comment = step.quoted
        scene = self._scene
        self.draft = {scene.track: self._species_on(species)}
        self.comment = comment
        self.preview = self._service.get_comment_preview(scene.holder, scene.sequence, comment)

    def _box_three(self, step: Step) -> None:
        # Each box without a track starts a new animal (UC-02 V1.2), and her answers then create
        # the other fields of each one.
        del step
        scene = self._scene
        for left in (0.1, 0.4, 0.7):
            placement = BoxPlacement(
                track=None,
                frame=FrameRef(medium=scene.media[0], instant=None),
                box=Box(bbox_x=left, bbox_y=0.4, bbox_width=0.1, bbox_height=0.1),
            )
            self._service.place_box(scene.holder, scene.sequence, placement)

    def _raise_count(self, step: Step) -> None:
        (count,) = step.numbers
        scene = self._scene
        raised = given_value(scene.number, count)
        self.draft = {
            t: {**self._species_on("Andean guan"), scene.number: raised} for t in self._tracks()
        }
        self.save()

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.

        Raises:
            pytest.skip.Exception: The step reads a rule that a later task builds.
        """
        _refuse_other_flows(step)
        for steps in (
            self.changes,
            self.blank,
            self.ending,
            self.people,
            self.offline,
            self.complete,
            self.guides,
            self.stretch,
            self.following,
            self.proposals,
            self.repair,
            self.recompute,
            self.recovery,
            self.ranks,
            self.doubts,
        ):
            read = steps.then(step)
            if read is not None:
                return read
        holds: dict[str, Callable[[Step], bool]] = {
            'the doubt of the flag reads "I don\'t know"': self._ready_doubt,
            "PACHA counts 1 from the track": self._count,
            "PACHA counts 3 from the tracks": self._count,
            "PACHA saves the answers and sends the species to the experts": self._flagged,
            "PACHA shows that sequence in labelling mode": self._labelling,
            'PACHA lists one track, "Animal 1", with its best view': self._one_track,
            'PACHA shows beside the behaviour "Camina" its one-line definition': self._defined,
            "PACHA shows the answer saved, what Nora answered and 105 sequences left": self._saved,
            "PACHA shows nothing of how others answered": self._nothing_of_others,
            "PACHA keeps the two tracks and the label on the computer of Nora, without saving"
            " them as an answer": self._kept_aside,
            'PACHA keeps "Andean fox" Current, because it was written later': self._later_stays,
            'PACHA marks "puma" Superseded in the history, with its time marked as estimated': (
                self._earlier_is_superseded
            ),
            'coordinator "Alma" sees the 13 hours between the time of the laptop answer and its'
            " arrival": self._gap_is_shown,
            "PACHA shows the next sequence": self._next_one,
            "the assignment of Nora is not Complete while that sequence is left": self._not_done,
            "the clip returns with the work of Nora as Nora left it": self._returned,
            "PACHA shows the answer saved": self._saved,
            "PACHA shows the comment back and says who reads it": self._previewed,
            "the coordinator reads the comment": lambda _: self._reads(Role.COORDINATOR),
            "an expert reads the comment only after answering the species": (
                lambda _: self._reads(Role.EXPERT)
            ),
            "no other annotator reads the comment": lambda _: not self._reads(Role.ANNOTATOR),
            "PACHA says that the comment stays in the history and asks Nora to confirm it": (
                lambda _: self.preview is not None and not self._answers_of_nora()
            ),
            "PACHA saves the comment with the answer": self._comment_saved,
            "the comment opens no conversation, since it is not a doubt": self._no_conversation,
            "PACHA asks Nora to look again, because 7 is more than the 3 tracks": self._look_again,
            "the answer keeps the count 7": self._kept_count,
            'PACHA names the missing field "sex" and saves nothing for the sequence': (
                self._missing_sex
            ),
        }
        check = holds.get(step.text)
        if check is None:
            self._unknown(step)
        assert check is not None  # _unknown raises, so a check exists past this line.
        return check(step)

    def _species_history(self) -> list[tuple[object, ...]]:
        # Her answers on the species in the order she wrote them: state, value, whether its time
        # is estimated, the instant it was written and the instant its record arrived.
        scene = self._scene
        return self.world.rows(
            "SELECT a.state, v.field_value, a.time_estimated, o.classification_timestamp,"
            " o.arrived_at FROM answer a JOIN observation o ON o.id = a.id"
            " JOIN observation_values v ON v.observation = a.id"
            " WHERE o.field_of_a_sequence = ? ORDER BY o.classification_timestamp",
            scene.row_of(scene.listed),
        )

    def _later_stays(self, step: Step) -> bool:
        del step
        history = self._species_history()
        puma, fox = history
        # The answer written first arrived last, and the later one counts.
        return (
            (fox[0], fox[1]) == ("Current", str(self.values["Andean fox"]))
            and puma[1] == str(self.values["puma"])
            and dt.datetime.fromisoformat(str(puma[4])) > dt.datetime.fromisoformat(str(fox[4]))
        )

    def _earlier_is_superseded(self, step: Step) -> bool:
        del step
        puma, _ = self._species_history()
        return (puma[0], puma[1], puma[2]) == ("Superseded", str(self.values["puma"]), 1)

    def _gap_is_shown(self, step: Step) -> bool:
        # No operation lists the gap yet, so the step reads the two instants that a screen of the
        # coordinators subtracts: when she wrote the answer and when its record arrived.
        (hours,) = (int(number) for number in step.numbers)
        puma, _ = self._species_history()
        written, arrived = (dt.datetime.fromisoformat(str(puma[i])) for i in (3, 4))
        return (arrived - written) // _AN_HOUR == hours

    def _ready_doubt(self, step: Step) -> bool:
        doubts = self.world.rows(
            "SELECT m.text FROM message m JOIN answer a ON a.id = m.flagged_answer"
            " WHERE a.classified_by = ?",
            str(self._scene.holder),
        )
        return doubts == [(_READY_TEXTS[step.quoted[0]],)]

    def _count(self, step: Step) -> bool:
        # PACHA counts the tracks of each species, and a saved count keeps that number.
        (expected,) = step.numbers
        counts = [row[4] for row in self._answers_of_nora() if row[4] is not None]
        return len(self._tracks()) == int(expected) and counts in ([], [float(expected)])

    def _flagged(self, step: Step) -> bool:
        # A flag sends the field to an expert (D-564): the answer is unknown, which is not a
        # vote, and the doubt that flags it concerns the species of the sequence.
        del step
        answers = self._answers_of_nora()
        kind, _counted, flagged, _field, _number, answer = self._species_answer()
        doubt_on = self.world.rows(
            "SELECT s.field FROM message m JOIN field_of_a_sequence s"
            " ON s.id = m.field_of_a_sequence WHERE m.flagged_answer = ?",
            str(answer),
        )
        return (
            len(answers) == 2
            and all(row[1] == 1 for row in answers)
            and (kind, flagged) == (AnswerKind.UNKNOWN.value, 1)
            and doubt_on == [(str(self._scene.listed),)]
        )

    def _labelling(self, step: Step) -> bool:
        # She labels: the proposals show, surest first, beside the media in the camera's order
        # and the deployment's station with its 500 m band. The screen names the five fields the
        # batch asks, the same fields whose progress the sequence shows (UC-02 main.2, A92).
        del step
        shown = self.shown
        kinds = [MediaKind.STILL] * 3 + [MediaKind.CLIP]
        scene = self._scene
        batch_asks = {scene.listed, scene.number, *self.fields.values()}
        return (
            shown is not None
            and shown.sequence == scene.sequence
            and {f.field for f in self.asked} == {s.field for s in shown.fields} == batch_asks
            and not shown.blind
            and [m.kind for m in shown.media] == kinds
            and shown.deployment.station_code == "KUY03"
            and shown.deployment.height_band == _BAND
            and [(p.value, p.probability) for p in shown.proposals]
            == [(str(self.values["fox"]), 0.6), (str(self.values["dog"]), 0.4)]
        )

    def _one_track(self, step: Step) -> bool:
        del step
        shown = self.shown
        numbers = self.world.rows(
            "SELECT number FROM track WHERE sequence = ?", str(self._scene.sequence)
        )
        return (
            shown is not None
            and [t.observation_type for t in shown.tracks] == [TrackKind.ANIMAL]
            and shown.tracks[0].best_view in {m.medium for m in shown.media}
            and numbers == [(1,)]
        )

    def _defined(self, step: Step) -> bool:
        # The screen shows a choice's name and definition from list_fields_to_answer, which gives
        # each as its author wrote it (D-806, D-808).
        name = step.quoted[0]
        value = str(self.values[name])
        shown = [
            (choice.name, choice.definition)
            for asked in self.asked
            if asked.field == self.fields["behaviour"]
            for choice in asked.choices
            if choice.value == value
        ]
        return shown == [(name, _DEFINITION)]

    def _saved(self, step: Step) -> bool:
        # The saved answer reads back as she gave it, count included, beside the sequences
        # left: those the step names, or none once she finished the batch (UC-02 main.4).
        scene = self._scene
        current = self._service.get_current_answer(scene.holder, scene.sequence)
        left = self._service.count_sequences_left(scene.holder, scene.assignment)
        if current is None:
            return False
        expected = self._sequence_answer()
        return left == int(next(iter(step.numbers), "0")) and {
            (t.track, frozenset(t.field_answers)) for t in current.track_answers
        } == {(t.track, frozenset(t.field_answers)) for t in expected.track_answers}

    def _nothing_of_others(self, step: Step) -> bool:
        # The screen showed her no answer before her own, and the next sequence shows none.
        del step
        shown = [
            self.first_shown,
            self._service.get_next_sequence(self._scene.holder, self._scene.assignment),
        ]
        return all(
            sequence is not None and not any(t.field_answers for t in sequence.tracks)
            for sequence in shown
        )

    def _kept_aside(self, step: Step) -> bool:
        del step
        scene = self._scene
        (kept,) = self.world.work.kept
        holder, sequence, partial = kept
        labelled = [t for t in partial.track_answers if t.field_answers]
        return (
            (holder, sequence) == (scene.holder, scene.sequence)
            and len(partial.track_answers) == 3
            and len(labelled) == 1
            and not self._answers_of_nora()
        )

    def _next_one(self, step: Step) -> bool:
        del step
        return self.shown is not None and self.shown.sequence == self._scene.offer.sequences[1]

    def _not_done(self, step: Step) -> bool:
        del step
        scene = self._scene
        (state,) = self.world.rows(
            "SELECT state FROM assignment WHERE id = ?", str(scene.assignment)
        )
        left = self._service.count_sequences_left(scene.holder, scene.assignment)
        return state[0] != AssignmentState.COMPLETE.value and left == len(scene.offer.sequences)

    def _returned(self, step: Step) -> bool:
        del step
        shown = self.shown
        if shown is None or shown.sequence != self._scene.sequence:
            return False
        kept = {t: tuple(g.values()) for t, g in self.draft.items()}
        return {t.track: t.field_answers for t in shown.tracks} == kept

    def _previewed(self, step: Step) -> bool:
        del step
        return (
            self.preview is not None
            and self.preview.text == self.comment
            and bool(self.preview.readers)
        )

    def _reads(self, role: Role) -> bool:
        return self.preview is not None and role in self.preview.readers

    def _comment_saved(self, step: Step) -> bool:
        del step
        scene = self._scene
        current = self._service.get_current_answer(scene.holder, scene.sequence)
        return current is not None and current.comment == self.comment

    def _no_conversation(self, step: Step) -> bool:
        del step
        return self.world.rows("SELECT COUNT(*) FROM message") == [(0,)]

    def _look_again(self, step: Step) -> bool:
        count, tracks = (int(n) for n in step.numbers)
        rules = {(v.rule, v.severity) for v in self.violations}
        return (
            not self.refused
            and rules == {(COUNT_ABOVE_TRACKS, ViolationSeverity.WARNING)}
            and len(self._tracks()) == tracks < count
        )

    def _kept_count(self, step: Step) -> bool:
        (count,) = step.numbers
        scene = self._scene
        numbers = {row[4] for row in self._answers_of_nora() if row[4] is not None}
        current = self._service.get_current_answer(scene.holder, scene.sequence)
        guan = str(self.values["Andean guan"])
        return (
            numbers == {float(count)}
            and current is not None
            and current.raised_counts == (RaisedCount(species=guan, count=int(count)),)
        )

    def _missing_sex(self, step: Step) -> bool:
        del step
        sex = self.fields["sex"]
        return (
            self.refused
            and [(v.rule, v.field, v.severity) for v in self.violations]
            == [(MISSING_FIELD, sex, ViolationSeverity.ERROR)]
            and not self._answers_of_nora()
        )

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-02 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(snapshot_of(self.repair.beside))
        digest.update(self.people.snapshot())
        digest.update(
            f"{len(self.world.outbox.appended)}:{len(self.world.history.arrivals)}".encode()
        )
        return digest.digest()


def _refuse_other_flows(step: Step) -> None:
    """Report a flow pending, with its reason, unless this binding performs its steps.

    Raises:
        pytest.skip.Exception: The flow is not one of this binding's.
    """
    if step.flow not in _MINE:
        reason = WAITING.get(step.flow, _STEPS_WAIT)
        pytest.skip(f"{PENDING} UC-02 flow {step.flow}: {reason}")


open_world = AnswerWorld.open
__all__ = ["AnswerWorld", "open_world"]
