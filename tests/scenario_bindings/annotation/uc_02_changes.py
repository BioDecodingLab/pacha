"""The steps of UC-02 E4, E9, E10 and E15: a coordinator changes her work while Nora answers.

Each change is the coordinator's command over the same module, and the cloud store lands its
records in the order the scenario states. An answer that Nora writes with no connection is held
back from the module and lands later, as the file of a computer that was offline does (D-370).
"""

import datetime as dt
import uuid
from collections.abc import Callable
from contextlib import ExitStack
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.errors import AssignmentNoLongerOpen, SequenceNoLongerInBatch
from pacha.shared_kernel.dtos import SequenceAnswer
from pacha.shared_kernel.enumerations import (
    AnswerDisposition,
    AssignmentState,
    FieldReaders,
    NotCountedReason,
    NoticeKind,
    Role,
    SynchronisationTrigger,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    FieldValueId,
    MediaId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.records import Record
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.annotation.uc_02_laptop import LaptopMedia
from tests.support.annotation_founding import ORGANISATION
from tests.support.answers import AnswerScene, give_facts, give_field_record, given_value
from tests.support.clock import FakeClock
from tests.support.exchange_world import Computer, HalfWritingStore, World, world_in
from tests.support.take import Scene

if TYPE_CHECKING:
    from collections.abc import Mapping

    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

FLOWS: Final = frozenset({"E4", "E9", "E10", "E15"})
"""The flows that these steps belong to."""
SIZES: Final = {"E4": 37, "E9": 4, "E10": 88, "E15": 23}
"""The sequences of Nora's batch in each flow; E10's holds the 31 she answered and 57 more."""
ON_THE_LAPTOP: Final = {"E3": 12, "E4": 1, "E9": 1, "E13": 1, "V12": 1}
"""The photos on Nora's laptop by flow, from whose card Media makes the batch's first ones."""
_REASON: Final = "Las fotos de KUY07 tienen la hora equivocada"
_AWAY: Final = "Creí que seguías fuera"
_NOT_ASKED: Final = "Altura de la vegetación"


def perform(acts: "Mapping[str, Callable[[], None]]", text: str) -> bool:
    """Run the act that a step's text names, if it names one.

    Args:
        acts: The acts of a module's steps, by the step's text.
        text: The step's text.

    Returns:
        True when an act ran.
    """
    act = acts.get(text)
    if act is None:
        return False
    act()
    return True


class ChangeSteps:  # pylint: disable=too-many-instance-attributes  # One laptop's history.
    """Performs the steps of the flows in which a coordinator changes Nora's work."""

    def __init__(self, world: "AnswerWorld") -> None:
        """Keep the world of the scenario.

        Args:
            world: The world of the scenario.
        """
        self._world = world
        self._laptop: LaptopMedia | None = None
        self._coordinator: PersonId | None = None
        self._late: list[Record] = []
        self._shared: tuple[World, Computer] | None = None
        self._tracks: dict[SequenceId, TrackId] = {}
        self._open: SequenceId | None = None
        self._offline: tuple[BatchId, AssignmentId] | None = None
        self._value: FieldValueId | None = None

    def open_laptop(self, stack: ExitStack, folder: Path, flow: str) -> tuple[SequenceId, ...]:
        """Make the media of the batch's first sequences on Nora's laptop, before she takes it."""
        self._laptop = LaptopMedia(stack, folder, photos=ON_THE_LAPTOP[flow])
        return self._laptop.sequences

    def open_laptop_apart(self, *, photos: int) -> LaptopMedia:
        """Make a laptop whose card holds the photos of a batch that she takes later."""
        stack, folder = self._world.stack, self._world.folder
        assert stack is not None, "the world opens in its own folder"
        assert folder is not None, "the world opens in its own folder"
        self._laptop = LaptopMedia(stack, folder, photos=photos)
        return self._laptop

    @property
    def laptop(self) -> LaptopMedia | None:
        """Nora's laptop, or None in a flow that moves no media."""
        return self._laptop

    @property
    def _scene(self) -> AnswerScene:
        return self._world.scene_now

    @property
    def coordinator(self) -> PersonId:
        """The coordinator Alma, made on first need."""
        if self._coordinator is None:
            self._coordinator = Scene(self._world.world).person("Alma", Role.COORDINATOR)
            self._world.coordinators.coordinators.add(self._coordinator)
        return self._coordinator

    def answer(self, sequence: SequenceId) -> None:
        """Answer the species and the count of one sequence through the command."""
        scene = self._scene
        given = (scene.chose(scene.values[0]), given_value(scene.number, "2"))
        answer = scene.answer_tracks({self._track(sequence): given}, sequence=sequence)
        scene.record(answer, sequence=sequence)

    def answer_and_land(self, sequences: tuple[SequenceId, ...]) -> None:
        """Answer each sequence with a connection, so its records reach the cloud store."""
        for sequence in sequences:
            self.answer(sequence)
        self._world.land_what_was_written()

    def answer_offline(self, sequences: tuple[SequenceId, ...]) -> None:
        """Answer each sequence with no connection, and keep the records for the later send."""
        with self._world.world.outbox.held() as held:
            for sequence in sequences:
                self.answer(sequence)
        self._late.extend(held)

    def land_the_act_of(self, act: Callable[[], None]) -> None:
        """Run a coordinator's act on her computer, and land its records at once."""
        with self._world.world.outbox.held() as records:
            act()
        self._world.world.arrive_in_one_file(*records)

    @property
    def _exchange(self) -> tuple[World, Computer]:
        if self._shared is None:
            stack, folder = self._world.stack, self._world.folder
            assert stack is not None, "the world opens in its own folder"
            assert folder is not None, "the world opens in its own folder"
            shared = stack.enter_context(world_in(folder / "exchange"))
            self._shared = (shared, shared.computer("nora"))
        return self._shared

    @property
    def computer(self) -> Computer:
        """Nora's computer, with the real exchange of Synchronisation, made on first need."""
        return self._exchange[1]

    def disconnect(self) -> None:
        """Cut the connection of Nora's computer: every write to the cloud store then fails."""

        def refused() -> Exception:
            message = "the cloud store does not answer"
            return CloudStoreUnreachableError(message)

        self._cloud.refuse = refused

    def connect(self) -> None:
        """Bring the connection of Nora's computer back."""
        self._cloud.refuse = None

    @property
    def _cloud(self) -> HalfWritingStore:
        cloud = self._exchange[0].cloud
        assert isinstance(cloud, HalfWritingStore), "the fake store can lose its connection"
        return cloud

    def pass_time(self, elapsed: dt.timedelta) -> None:
        """Let time pass on the clock that Nora's computer reads."""
        clock = self._exchange[0].clock
        assert isinstance(clock, FakeClock), "the scene's clock moves by hand"
        clock.advance(elapsed)

    def keep_late(self, records: list[Record]) -> None:
        """Keep the records of an act that Nora did with no connection, for the later send."""
        self._late.extend(records)

    def land_what_she_wrote(self) -> None:
        """Land in the cloud store everything that the module wrote so far."""
        self._world.land_what_was_written()

    def send(self) -> None:
        """Run the exchange once her connection is back, then land what waited on her computer."""
        self.computer.synchronise(SynchronisationTrigger.REQUEST)
        late, self._late = self._late, []
        self._world.world.arrive(*late)

    def take_on_the_laptop(self) -> None:
        """Take the batch on her laptop, whose first photo arrives before the flow goes on."""
        if self._laptop is None:
            return
        # Media brings the photos of an assignment whose take has arrived, and of no other.
        self._world.land_what_was_written()
        self._laptop.wire(self._world.world.folder, self._scene.holder)
        self._laptop.take(self._scene.offer.batch)
        self._laptop.update()
        assert self._laptop.store.copies, "the photo arrives before the flow goes on"

    def given(self, step: Step) -> bool:
        """Arrange the work of Nora before the coordinator changes it.

        Args:
            step: The step.

        Returns:
            True when this module arranged it.
        """
        # The background's steps, which identify Nora, stay with the world.
        if step.flow not in FLOWS or self._world.scene is None:
            return False
        sequences = self._scene.offer.sequences
        text = step.text
        arrange: dict[str, Callable[[], None]] = {
            "the connection of Nora drops for an afternoon while Nora works on the batch": (
                self.take_on_the_laptop
            ),
            "30 answers of Nora reached the cloud store before the connection dropped": (
                lambda: self.answer_and_land(sequences[:30])
            ),
            "Nora has 6 answers in the outbox and a clip open": self._six_and_a_clip,
            'Nora is answering batch "KUY26-0901-e4d8" with a clip open': self._answering,
            'Nora is answering batch "KUY26-0902-5f1a" offline, and some answers of Nora wait'
            " in the outbox": self._answering_offline,
            'Nora has answered 31 sequences of batch "KUY26-0518-3c9e" and has the next one open': (
                self._answered_31
            ),
            'Nora works on batch "KUY26-0702-c41a", which asks the species and'
            f' "{_NOT_ASKED}"': self._vegetation,
            "Nora has answered 20 sequences: 18 answers reached the cloud store and 2 wait in"
            " the outbox after the connection dropped": self._answered_20,
            'Nora has the next sequence open, with "Media" chosen and the species not yet'
            " chosen": self._media_chosen,
        }
        act = arrange.get(text)
        if act is None:
            return False
        act()
        return True

    def code(self, batch: BatchId, code: str) -> None:
        """Give the batch the code by which the steps call it."""
        with self._world.world.own.transaction() as connection:
            connection.execute("UPDATE batch SET code = ? WHERE id = ?", (code, str(batch)))

    def _six_and_a_clip(self) -> None:
        sequences = self._scene.offer.sequences
        self.answer_offline(sequences[30:36])
        self._open_sequence(sequences[36])

    def _answering(self) -> None:
        self.code(self._scene.offer.batch, "KUY26-0901-e4d8")
        self.take_on_the_laptop()
        self.answer_and_land(self._scene.offer.sequences[:2])
        self._open_sequence(self._scene.offer.sequences[2])

    def _answering_offline(self) -> None:
        world, holder = self._world.world, self._scene.holder
        asked = (self._scene.listed, self._scene.number)
        offer = Scene(world).annotation_batch(sequences=2, founded=asked)
        give_facts(world, offer.sequences)
        world.media.sizes[offer.batch] = 1_000
        world.service.take_batch(holder, offer.batch)
        assignment = AssignmentId(world.outbox.appended[-1][0].identifier)
        self._world.land_what_was_written()
        self.code(offer.batch, "KUY26-0902-5f1a")
        self._offline = (offer.batch, assignment)
        first, _ = offer.sequences
        scene = self._scene
        track = scene.add_track(first)
        given = (scene.chose(scene.values[0]), given_value(scene.number, "2"))
        with world.outbox.held() as held:
            world.service.record_sequence_answers(
                holder, assignment, first, scene.answer_tracks({track: given}, sequence=first)
            )
        self._late.extend(held)

    def _answered_31(self) -> None:
        self.code(self._scene.offer.batch, "KUY26-0518-3c9e")
        self.answer_and_land(self._scene.offer.sequences[:31])
        self._open_sequence(self._scene.offer.sequences[31])

    def _vegetation(self) -> None:
        scene, world = self._scene, self._world.world
        self.code(scene.offer.batch, "KUY26-0702-c41a")
        # The batch's second field is the vegetation's height, a list from which she takes «Media».
        with world.own.transaction() as connection:
            connection.execute(
                "UPDATE observation_field SET kind = 'list of values' WHERE id = ?",
                (str(scene.number),),
            )
        give_field_record(world, scene.number)
        self._value = self._world.add_value("Media", on=scene.number)

    def _height(self, sequence: SequenceId) -> None:
        scene = self._scene
        assert self._value is not None, "the vegetation's height is added first"
        given = (scene.chose(scene.values[0]), given_value(scene.number, str(self._value)))
        answer = scene.answer_tracks({self._track(sequence): given}, sequence=sequence)
        scene.record(answer, sequence=sequence)

    def _open_sequence(self, sequence: SequenceId) -> None:
        # Its animal has a box before anything changes, so a Then step that tries to save
        # the clip adds nothing but the refused answer.
        self._open = sequence
        self._track(sequence)
        # The sequence on her screen has a photo, which its view shows.
        self._world.world.media.orders[sequence] = (MediaId(uuid.uuid4()),)

    def _track(self, sequence: SequenceId) -> TrackId:
        track = self._tracks.get(sequence)
        if track is None:
            track = self._tracks[sequence] = self._scene.add_track(sequence)
        return track

    def _answered_20(self) -> None:
        sequences = self._scene.offer.sequences
        for sequence in sequences[:18]:
            self._height(sequence)
        self._world.land_what_was_written()
        with self._world.world.outbox.held() as held:
            for sequence in sequences[18:20]:
                self._height(sequence)
        self._late.extend(held)

    def _media_chosen(self) -> None:
        scene = self._scene
        shown, *later = scene.offer.sequences[20:]
        self._open_sequence(shown)
        # The core keeps a value that she has not saved only in work that she set aside, so her
        # «Media» stays that way. Each later sequence is set aside after this one, which keeps it
        # the next that she gets (UC-02 V11.2).
        chosen = given_value(scene.number, str(self._value))
        self._set_aside(shown, scene.answer_tracks({self._track(shown): (chosen,)}, sequence=shown))
        for sequence in later:
            self._set_aside(sequence, scene.answer_tracks({}, sequence=sequence))

    def _set_aside(self, sequence: SequenceId, partial: SequenceAnswer) -> None:
        holder, assignment = self._scene.holder, self._scene.assignment
        self._world.world.service.set_aside_sequence(holder, assignment, sequence, partial)

    def when(self, step: Step) -> bool:
        """Carry out the coordinator's change, or Nora's act after it.

        Args:
            step: The step.

        Returns:
            True when this module performed it.
        """
        if step.flow not in FLOWS:
            return False
        acts: dict[str, Callable[[], None]] = {
            'coordinator "Alma" replaces Nora with annotator "Tobias" and keeps the answers of'
            " Nora": self._replace,
            "the connection of Nora returns": self._back_after_replacement,
            "the coordinator cancels the batch and keeps its answers, because the photos of"
            ' station "KUY07" carry the wrong time': self._cancel_online,
            "the coordinator cancels that batch and keeps its answers": self._cancel_offline,
            'coordinator "Alma", who thinks Nora is still away, frees the 57 sequences that'
            " nobody has answered in the batch": self._free,
            f'coordinator "Alma" marks "{_NOT_ASKED}" as restricted and keeps it to the'
            " coordinators": self._restrict,
            "the connection returns": self.send,
            "Nora answers the species of the open sequence": self._answer_the_species,
            "Alma blanks those 2 values": self._blank,
        }
        return perform(acts, step.text)

    def _replace(self) -> None:
        tobias = Scene(self._world.world).person("Tobias", Role.ANNOTATOR)
        coordinator = self.coordinator
        self.land_the_act_of(
            lambda: self._world.world.service.reassign_assignment(
                coordinator, self._scene.assignment, tobias, "Cambio de plan", set()
            )
        )

    def _back_after_replacement(self) -> None:
        self.send()
        # The window asks why the assignment closed as soon as the records arrive.
        self._world.world.service.get_assignment_notice(self._scene.holder, self._scene.assignment)
        if self._laptop is not None:
            self._laptop.update()

    def _cancel(self, batch: BatchId, reason: str) -> None:
        coordinator = self.coordinator
        self.land_the_act_of(
            lambda: self._world.world.service.cancel_batch(
                coordinator, batch, reason, AnswerDisposition.KEEP
            )
        )

    def _cancel_online(self) -> None:
        self._cancel(self._scene.offer.batch, _REASON)
        if self._laptop is not None:
            self._laptop.update()

    def _cancel_offline(self) -> None:
        assert self._offline is not None
        batch, assignment = self._offline
        coordinator, world = self.coordinator, self._world.world
        with world.outbox.held() as records:
            world.service.cancel_batch(coordinator, batch, _REASON, AnswerDisposition.KEEP)
            # Alma cancelled, and no record of her act has reached Nora's computer, so it gives
            # no notice yet.
            with pytest.raises(InvalidInputError):
                world.service.get_assignment_notice(self._scene.holder, assignment)
        world.arrive_in_one_file(*records)
        self.send()

    def _free(self) -> None:
        coordinator = self.coordinator
        self.land_the_act_of(
            lambda: self._world.world.service.free_unanswered_sequences(
                coordinator, self._scene.offer.batch, _AWAY, warning_confirmed=True
            )
        )

    def _restrict(self) -> None:
        coordinator = self.coordinator
        # The restriction reads the rule of the organisation that the background founded.
        self._world.world.people.organisation = ORGANISATION
        self.land_the_act_of(
            lambda: self._world.world.service.restrict_observation_field(
                coordinator,
                self._scene.number,
                FieldReaders.COORDINATORS_ONLY,
                1,
                blank_answers=False,
                warning_confirmed=True,
            )
        )

    def _answer_the_species(self) -> None:
        assert self._open is not None
        scene = self._scene
        given = (scene.chose(scene.values[0]),)
        answer = scene.answer_tracks({self._tracks[self._open]: given}, sequence=self._open)
        # The window shows the rules that her answer breaks before it saves (UC-02 main.3).
        assert not self._world.world.service.list_rule_violations(scene.holder, self._open, answer)
        scene.record(answer, sequence=self._open)
        self._world.land_what_was_written()

    def _blank(self) -> None:
        pytest.skip(
            f"{PENDING} UC-02 flow E15: no operation of the catalog blanks an answer that arrived"
            " after its field was restricted (D-953)"
        )

    def then(self, step: Step) -> bool | None:
        """Tell whether a Then step of these flows holds, reading the state only.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read it.
        """
        if step.flow not in FLOWS:
            return None
        checks: dict[str, Callable[[], bool]] = {
            "PACHA tells Nora that the assignment is closed, because Nora was replaced": (
                lambda: self._notice(NoticeKind.REPLACED) == "Cambio de plan"
            ),
            "the 30 answers that arrived before the change count": lambda: self._counted(30),
            "the 6 answers from the outbox arrive after the change and stay in the history without"
            " counting": lambda: self._not_counted(6, self._scene.assignment),
            "the work of Nora on the open clip is lost": self._lost,
            "the work of Nora on the open sequence is lost": self._lost,
            "the photos and videos of the batch leave the computer of Nora": self._left,
            "PACHA tells Nora at once, with that reason": (
                lambda: self._notice(NoticeKind.BATCH_CANCELLED) == _REASON
            ),
            "the answers of Nora that reached the cloud count": lambda: self._counted(2),
            "Nora learns of the cancellation only when the connection returns": (
                self._learned_once_back
            ),
            "the answers that waited in the outbox arrive after the cancellation and are not"
            " counted": lambda: self._not_counted(1, self._offline_assignment()),
            "those answers stay in the history with the reason, on the coordinator's list grouped"
            " by batch and person": lambda: self._listed(
                self._offline_batch(), NotCountedReason.ASSIGNMENT_CLOSED
            ),
            "PACHA tells Nora at once, with the reason of Alma": (
                lambda: self._notice(NoticeKind.SEQUENCES_FREED) == _AWAY
            ),
            "the 31 sequences that Nora answered remain in the batch": self._31_remain,
            "the assignment of Nora is Complete": self._complete,
            "PACHA tells Nora that the field is no longer asked in the batch": (
                lambda: self._notice(NoticeKind.FIELD_RESTRICTED) is None
            ),
            'PACHA removes the field from the screen and drops "Media" from the open sequence': (
                self._no_longer_asked
            ),
            "PACHA shows the answer saved": self._species_saved,
            "the 2 outbox answers arrive after the mark": self._2_arrived,
            "their species answers count": lambda: self._species_counted(18, 20),
            f'their "{_NOT_ASKED}" values are not counted and stay in the history': (
                lambda: self._heights() == [(0, NotCountedReason.ROLE_OR_ACCESS_ENDED.value)] * 2
            ),
            "Alma sees those 2 values in the list": lambda: self._listed(
                self._scene.offer.batch, NotCountedReason.ROLE_OR_ACCESS_ENDED
            ),
        }
        check = checks.get(step.text)
        return None if check is None else check()

    def _notice(self, kind: NoticeKind) -> str | None:
        notice = self._world.world.service.get_assignment_notice(
            self._scene.holder, self._offline_assignment()
        )
        assert notice.kind is kind, notice
        return notice.reason

    def _offline_assignment(self) -> AssignmentId:
        return self._scene.assignment if self._offline is None else self._offline[1]

    def _rows(self, assignment: AssignmentId) -> list[tuple[int, str | None]]:
        rows = self._world.world.rows(
            "SELECT counted, not_counted_reason FROM answer WHERE assignment = ?", str(assignment)
        )
        return [(int(str(c)), None if r is None else str(r)) for c, r in rows]

    def _counted(self, sequences: int) -> bool:
        # Each sequence has two answers, one for the species and one for the count.
        return self._rows(self._scene.assignment).count((1, None)) == 2 * sequences

    def _not_counted(self, sequences: int, assignment: AssignmentId) -> bool:
        closed = (0, NotCountedReason.ASSIGNMENT_CLOSED.value)
        return self._rows(assignment).count(closed) == 2 * sequences

    def _lost(self) -> bool:
        assert self._open is not None
        before = self._rows(self._scene.assignment)
        closed = (AssignmentNoLongerOpen, SequenceNoLongerInBatch)
        with pytest.raises(closed), self._world.world.outbox.held():
            self.answer(self._open)
        answered = self._world.world.service.get_current_answer(self._scene.holder, self._open)
        return answered is None and self._rows(self._scene.assignment) == before

    def _left(self) -> bool:
        return self._laptop is not None and not self._laptop.store.copies

    def _learned_once_back(self) -> bool:
        return self._notice(NoticeKind.BATCH_CANCELLED) == _REASON

    def _offline_batch(self) -> BatchId:
        assert self._offline is not None
        return self._offline[0]

    def _listed(self, batch: BatchId, reason: NotCountedReason) -> bool:
        # The coordinator's list groups late answers by batch and person, so each row names both.
        rows = self._world.world.rows(
            "SELECT b.batch, a.holder, r.not_counted_reason FROM answer r"
            " JOIN assignment a ON a.id = r.assignment"
            " JOIN batch_assignment b ON b.id = a.id WHERE r.counted = 0"
        )
        return rows == [(str(batch), str(self._scene.holder), reason.value)] * 2

    def _31_remain(self) -> bool:
        (held,) = self._world.world.rows(
            "SELECT COUNT(*) FROM batch_membership WHERE batch = ? AND held = 1",
            str(self._scene.offer.batch),
        )
        return held == (31,)

    def _complete(self) -> bool:
        (state,) = self._world.world.rows(
            "SELECT state FROM assignment WHERE id = ?", str(self._scene.assignment)
        )
        return state == (AssignmentState.COMPLETE.value,)

    def _no_longer_asked(self) -> bool:
        shown = self._world.world.service.get_next_sequence(
            self._scene.holder, self._scene.assignment
        )
        assert shown is not None
        asked = {field.field for field in shown.fields}
        given = {a.field for t in shown.tracks for a in t.field_answers}
        return self._scene.number not in asked | given and shown.sequence == self._open

    def _species_saved(self) -> bool:
        assert self._open is not None
        service = self._world.world.service
        current = service.get_current_answer(self._scene.holder, self._open)
        left = service.count_sequences_left(self._scene.holder, self._scene.assignment)
        return current is not None and left == 2

    def _2_arrived(self) -> bool:
        return not self._late and len(self._heights()) == 2

    def _values_of(
        self, field: uuid.UUID, sequences: tuple[SequenceId, ...]
    ) -> list[tuple[object, ...]]:
        marks = ",".join("?" for _ in sequences)
        return self._world.world.rows(
            "SELECT a.counted, a.not_counted_reason FROM answer a"  # noqa: S608  # Only placeholders are joined.
            " JOIN observation o ON o.id = a.id"
            " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
            f" WHERE f.field = ? AND o.sequence IN ({marks})",
            str(field),
            *(str(s) for s in sequences),
        )

    def _species_counted(self, first: int, last: int) -> bool:
        late = self._scene.offer.sequences[first:last]
        return self._values_of(self._scene.listed, late) == [(1, None)] * len(late)

    def _heights(self) -> list[tuple[object, ...]]:
        return self._values_of(self._scene.number, self._scene.offer.sequences[18:20])


__all__ = ["FLOWS", "ON_THE_LAPTOP", "SIZES", "ChangeSteps", "perform"]
