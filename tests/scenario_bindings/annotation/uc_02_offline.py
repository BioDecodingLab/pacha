"""The steps of UC-02 E3, E11 and E13: photos, a connection or another computer interrupt Nora.

Media's real service brings the photos to Nora's laptop, and the exchange of Synchronisation runs
over a fake cloud store, so each flow crosses the modules that the running application crosses
(D-1057). The answers that Nora writes with no connection wait apart and land once she sends them.
"""

import datetime as dt
import uuid
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.errors import AssignmentNoLongerOpen
from pacha.shared_kernel.dtos import OutboxSummary
from pacha.shared_kernel.enumerations import (
    AssignmentState,
    HandBackReason,
    NotCountedReason,
    NoticeKind,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    BatchId,
    MediaId,
    RecordId,
    SequenceId,
)
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.annotation.uc_02_changes import perform
from tests.support.answers import give_facts, given_value
from tests.support.exchange_world import PERSON
from tests.support.take import Scene

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld
    from tests.scenario_bindings.annotation.uc_02_changes import ChangeSteps
    from tests.scenario_bindings.annotation.uc_02_laptop import LaptopMedia

FLOWS: Final = frozenset({"E3", "E11", "E13"})
"""The flows that these steps belong to."""
SIZES: Final = {"E3": 14, "E11": 1, "E13": 37}
"""The sequences of Nora's first batch in each flow; E3's holds 2 whose photos are on her laptop."""
_OTHER_CODE: Final = "KUY26-0625-a71f"
# A GB of the scenarios is a binary one, as the floor of the free room that PACHA keeps (CE-3).
_GB: Final = 1024**3
_HERE: Final = 14
_WAITING: Final = 10
_MISSING: Final = 12


class OfflineSteps:  # pylint: disable=too-many-instance-attributes  # One stretch offline.
    """Performs the steps of the flows in which something keeps Nora from her work."""

    def __init__(self, world: "AnswerWorld", changes: "ChangeSteps") -> None:
        """Keep the world of the scenario and the steps that answer and send for Nora.

        Args:
            world: The world of the scenario.
            changes: The steps that hold Nora's computer, her laptop and her coordinator.
        """
        self._world = world
        self._changes = changes
        self._other: tuple[BatchId, AssignmentId, tuple[SequenceId, ...]] | None = None
        self._offered: tuple[str, ...] = ()
        self._waiting = 0
        self._needed = 0
        self._warned = False
        self._queued: list[RecordId] = []

    def given(self, step: Step) -> bool:
        """Arrange Nora's batches, her laptop's room or her answers with no connection.

        Args:
            step: The step.

        Returns:
            True when this module arranged it.
        """
        if step.flow not in FLOWS or self._world.scene is None:
            return False
        arrange: dict[str, Callable[[], None]] = {
            "Nora holds a batch whose photos of 12 sequences have not reached the computer of"
            " Nora": self._photos_missing,
            f'Nora also holds batch "{_OTHER_CODE}", whose photos are already on the computer': (
                lambda: self._take_other(2)
            ),
            "Nora has 4 GB free on the laptop": self._four_gb_free,
            'Nora answers six sequences of batch "KUY26-0518-3c9e" on the laptop at a field'
            " station with no connection": self._six_on_the_laptop,
        }
        act = arrange.get(step.text)
        if act is None:
            return False
        act()
        return True

    def when(self, step: Step) -> bool:
        """Carry out what Nora, her laptop or the connection does.

        Args:
            step: The step.

        Returns:
            True when this module performed it.
        """
        if step.flow not in FLOWS:
            return False
        acts: dict[str, Callable[[], None]] = {
            "the connection drops while Nora works": self._drop,
            "Nora has been offline for an hour": self._an_hour,
            "no sequence with its photos is left": self._no_photo_left,
            "Nora continues there": self._continue_there,
            "the connection returns": self._return,
            "Nora answers the 12 sequences and ends the first batch": self._end_the_first,
            f'Nora takes batch "{_OTHER_CODE}", whose media need 1.8 GB': self._take_on_laptop,
            "other files take 1 GB while the media arrive": self._other_files_take_room,
            "1 GB of the media has arrived": self._ask_the_wait,
            "Nora deletes old personal videos": self._free_room,
            "Nora answers all 24 sequences": self._answer_all,
            "Nora ends the batch": lambda: self._end(self._other_batch[1]),
            "Nora hands the batch back from the desktop, which lists the 31 answers the cloud"
            " store has received": self._hand_back,
            "the laptop connects": self._laptop_connects,
        }
        return perform(acts, step.text)

    def then(self, step: Step) -> bool | None:
        """Tell whether a Then step of these flows holds, reading the state only.

        Args:
            step: The step.

        Returns:
            Whether it holds, or None when this module does not read it.
        """
        if step.flow not in FLOWS:
            return None
        holder = self._world.scene_now.holder
        service = self._world.world.service
        checks: dict[str, Callable[[], bool]] = {
            "PACHA keeps giving Nora the sequences whose photos are there": (
                lambda: self._gives_one_here(self._world.scene_now.assignment)
            ),
            "the answers of Nora wait in the outbox": self._answers_wait,
            "the top bar counts the answers to be sent": self._answers_wait,
            "a line under the photo reminds Nora once that the answers count only when they"
            " arrive": lambda: self._summary().reminder_due,
            "PACHA says that 12 sequences wait for their photos, naming no files": (
                lambda: self._waiting == _MISSING
            ),
            f'PACHA offers to continue in batch "{_OTHER_CODE}"': lambda: (
                self._offered == (_OTHER_CODE,)
            ),
            "the answers of Nora go out in one send, in the order Nora answered": self._in_order,
            "the photos of the 12 sequences arrive": self._all_arrived,
            "the assignment of Nora on the first batch is Complete": lambda: self._complete(
                self._world.scene_now.assignment
            ),
            "the free room of Nora is down to the 2 GB that PACHA keeps free": (
                lambda: self._laptop.store.free_bytes == 2 * _GB
            ),
            "the other 0.8 GB do not come": lambda: self._held_count() == _HERE,
            "PACHA gives Nora the 14 sequences whose media are there": (
                lambda: self._held_count() == _HERE and self._gives_one_here(self._other_batch[1])
            ),
            "PACHA says that 10 sequences wait for 0.8 GB more": lambda: (
                (self._waiting, self._needed) == (_WAITING, _WAITING * (8 * _GB // 100))
            ),
            "the missing media arrive": lambda: self._held_count() == _HERE + _WAITING,
            "Nora can end the batch": lambda: (
                service.count_sequences_left(holder, self._other_batch[1]) == 0
            ),
            "the assignment of Nora is Complete": lambda: self._complete(self._other_batch[1]),
            "PACHA warns Nora that answers still waiting on another computer will not count": (
                lambda: self._warned
            ),
            "PACHA tells Nora on the laptop at once that the assignment is closed, because Nora"
            " handed the batch back from another computer": self._handed_back_notice,
            "PACHA saves nothing more of the assignment": self._saves_nothing,
            "the photos and videos of the batch leave the laptop": lambda: (
                not self._laptop.store.copies
            ),
            "the six answers of the laptop arrive after the hand-back and stay in the history, not"
            " counted": lambda: len(self._uncounted()) == 12,
            'coordinator "Alma" sees them under Nora and the batch and may count them': (
                self._under_nora_and_the_batch
            ),
        }
        check = checks.get(step.text)
        return None if check is None else check()

    # --- E3

    def _photos_missing(self) -> None:
        # Media made the first 12 sequences on her laptop, whose photos still lie in the cloud.
        world = self._world.world
        sequences = self._world.scene_now.offer.sequences
        self._give_photos(sequences)
        world.media.here.update(set(sequences) - set(self._laptop.sequences))

    def _take_other(self, sequences: int) -> None:
        self._other = self._take_batch(_OTHER_CODE, sequences=sequences)
        self._changes.land_what_she_wrote()

    def _give_photos(self, sequences: tuple[SequenceId, ...]) -> None:
        # Each sequence on her screen has one photo, which its view shows.
        for sequence in sequences:
            self._world.world.media.orders[sequence] = (MediaId(uuid.uuid4()),)

    def _wait_to_be_sent(self) -> None:
        # Nora's exchange sends the records of its own computer, so one record there stands for
        # each answer that waits.
        # A second apart, so that the identifiers of her answers keep the order she gave them in.
        self._changes.pass_time(dt.timedelta(seconds=1))
        (record,) = self._changes.computer.append(1)
        self._queued.append(record.identifier)

    def _drop(self) -> None:
        # One exchange reached the store before the connection dropped, from which the outbox
        # counts her time offline; then she answers one of the two sequences whose photos came.
        self._changes.send()
        self._changes.disconnect()
        first = self._next(self._world.scene_now.assignment)
        self._changes.answer_offline((first,))
        self._wait_to_be_sent()
        self._changes.computer.service.get_outbox_summary(PERSON)

    def _an_hour(self) -> None:
        self._changes.pass_time(dt.timedelta(hours=1))

    def _no_photo_left(self) -> None:
        scene = self._world.scene_now
        self._changes.answer_offline((self._next(scene.assignment),))
        self._wait_to_be_sent()
        self._laptop.wire(self._world.world.folder, scene.holder)
        self._laptop.take(scene.offer.batch)
        self._waiting = self._laptop.wait(scene.assignment).sequences_waiting
        offered = self._world.world.service.list_open_assignments(scene.holder, scene.holder)
        self._offered = tuple(
            str(each.code) for each in offered if each.assignment != scene.assignment
        )

    def _continue_there(self) -> None:
        _, assignment, sequences = self._other_batch
        service, holder = self._world.world.service, self._world.scene_now.holder
        for _ in sequences:
            shown = self._next(assignment)
            assert shown in sequences, "the other batch's photos are on her computer"
            service.list_fields_to_answer(holder, assignment)
            self._answer_offline(assignment, shown)
            self._wait_to_be_sent()

    def _return(self) -> None:
        self._changes.connect()
        self._changes.send()
        self._laptop.update()
        self._world.world.media.here.update(
            each for each in self._laptop.sequences if self._laptop.holds(each)
        )

    def _end_the_first(self) -> None:
        scene = self._world.scene_now
        for sequence in self._laptop.sequences:
            self._answer(scene.assignment, sequence)
        self._changes.land_what_she_wrote()
        self._end(scene.assignment)

    def _gives_one_here(self, assignment: AssignmentId) -> bool:
        shown = self._world.world.service.get_next_sequence(
            self._world.scene_now.holder, assignment
        )
        return shown is not None and shown.sequence in self._world.world.media.here

    def _summary(self) -> OutboxSummary:
        return self._changes.computer.service.get_outbox_summary(PERSON)

    def _answers_wait(self) -> bool:
        return self._summary().answers_waiting == len(self._queued) > 0

    def _in_order(self) -> bool:
        computer = self._changes.computer
        arrived = [
            item.record.identifier for item in computer.arrived() if item.record.type == "Answer"
        ]
        return arrived == self._queued and not computer.waiting()

    def _all_arrived(self) -> bool:
        return all(self._laptop.holds(each) for each in self._laptop.sequences)

    # --- E11

    def _four_gb_free(self) -> None:
        laptop = self._changes.open_laptop_apart(photos=_HERE + _WAITING)
        # 14 photos of 1 GB together and 10 of 0.8 GB together: the batch's 1.8 GB.
        first = [_GB // _HERE] * (_HERE - 1) + [_GB - (_HERE - 1) * (_GB // _HERE)]
        laptop.weigh(first + [8 * _GB // 100] * _WAITING)
        laptop.store.free_bytes = 4 * _GB

    def _take_on_laptop(self) -> None:
        holder = self._world.scene_now.holder
        self._other = self._take_batch(
            _OTHER_CODE, sequences=len(self._laptop.sequences), held=self._laptop.sequences
        )
        self._changes.land_what_she_wrote()
        self._laptop.wire(self._world.world.folder, holder)
        self._laptop.take(self._other[0])

    def _other_files_take_room(self) -> None:
        self._laptop.store.free_bytes -= _GB
        self._laptop.update()
        self._bring_to_annotation()

    def _ask_the_wait(self) -> None:
        wait = self._laptop.wait(self._other_batch[1])
        self._waiting, self._needed = wait.sequences_waiting, wait.room_needed

    def _free_room(self) -> None:
        self._laptop.store.free_bytes += _GB
        self._laptop.update()
        self._bring_to_annotation()

    def _bring_to_annotation(self) -> None:
        self._world.world.media.here.update(
            each for each in self._laptop.sequences if self._laptop.holds(each)
        )

    def _held_count(self) -> int:
        return sum(self._laptop.holds(each) for each in self._laptop.sequences)

    def _answer_all(self) -> None:
        _, assignment, sequences = self._other_batch
        for sequence in sequences:
            self._answer(assignment, sequence)
        self._changes.land_what_she_wrote()

    # --- E13

    def _six_on_the_laptop(self) -> None:
        sequences = self._world.scene_now.offer.sequences
        self._changes.code(self._world.scene_now.offer.batch, "KUY26-0518-3c9e")
        self._changes.take_on_the_laptop()
        self._changes.answer_and_land(sequences[:31])
        self._changes.answer_offline(sequences[31:37])

    def _hand_back(self) -> None:
        scene = self._world.scene_now
        service = self._world.world.service
        preview = service.get_hand_back_preview(scene.holder, scene.assignment)
        # The screen warns on every hand-back that answers waiting on another computer will not
        # count (UC-05 main.2). The service gives the count beside that warning, which leaves out
        # the six answers that wait on the laptop.
        self._warned = preview.answered == 31
        self._changes.land_the_act_of(
            lambda: service.hand_back_assignment(
                scene.holder, scene.assignment, HandBackReason.NO_TIME, None
            )
        )

    def _laptop_connects(self) -> None:
        self._changes.send()
        self._laptop.update()

    def _handed_back_notice(self) -> bool:
        notice = self._world.world.service.get_assignment_notice(
            self._world.scene_now.holder, self._world.scene_now.assignment
        )
        return notice.kind is NoticeKind.HANDED_BACK_ELSEWHERE

    def _saves_nothing(self) -> bool:
        scene = self._world.scene_now
        # Her last sequence already has a box, so the refused answer is all that the call adds.
        with pytest.raises(AssignmentNoLongerOpen), self._world.world.outbox.held():
            self._changes.answer(scene.offer.sequences[36])
        return len(self._uncounted()) == 12

    def _uncounted(self) -> list[tuple[object, ...]]:
        return self._world.world.rows(
            "SELECT id FROM answer WHERE assignment = ? AND counted = 0 AND not_counted_reason = ?",
            str(self._world.scene_now.assignment),
            NotCountedReason.ASSIGNMENT_CLOSED.value,
        )

    def _under_nora_and_the_batch(self) -> bool:
        scene = self._world.scene_now
        rows = self._world.world.rows(
            "SELECT DISTINCT a.holder, b.batch FROM answer r"
            " JOIN assignment a ON a.id = r.assignment"
            " JOIN batch_assignment b ON b.id = a.id WHERE r.counted = 0"
        )
        return rows == [(str(scene.holder), str(scene.offer.batch))]

    # --- Helpers

    @property
    def _laptop(self) -> "LaptopMedia":
        laptop = self._changes.laptop
        assert laptop is not None, "the laptop opens before the flow uses it"
        return laptop

    @property
    def _other_batch(self) -> tuple[BatchId, AssignmentId, tuple[SequenceId, ...]]:
        assert self._other is not None, "Nora takes the other batch first"
        return self._other

    def _take_batch(
        self, code: str, *, sequences: int, held: tuple[SequenceId, ...] = ()
    ) -> tuple[BatchId, AssignmentId, tuple[SequenceId, ...]]:
        world, scene = self._world.world, self._world.scene_now
        offer = Scene(world).annotation_batch(
            held=held, sequences=sequences, founded=(scene.listed, scene.number)
        )
        give_facts(world, offer.sequences)
        self._give_photos(offer.sequences)
        world.media.sizes[offer.batch] = 1_000
        world.service.take_batch(scene.holder, offer.batch)
        assignment = AssignmentId(world.outbox.appended[-1][0].identifier)
        self._changes.code(offer.batch, code)
        return offer.batch, assignment, offer.sequences

    def _next(self, assignment: AssignmentId) -> SequenceId:
        shown = self._world.world.service.get_next_sequence(
            self._world.scene_now.holder, assignment
        )
        assert shown is not None, "a sequence with its photos is left"
        return shown.sequence

    def _answer(self, assignment: AssignmentId, sequence: SequenceId) -> None:
        scene, service = self._world.scene_now, self._world.world.service
        given = (scene.chose(scene.values[0]), given_value(scene.number, "1"))
        track = scene.add_track(sequence)
        answer = scene.answer_tracks({track: given}, sequence=sequence)
        broken = service.list_rule_violations(scene.holder, sequence, answer)
        assert not broken, broken
        service.record_sequence_answers(scene.holder, assignment, sequence, answer)

    def _answer_offline(self, assignment: AssignmentId, sequence: SequenceId) -> None:
        with self._world.world.outbox.held() as records:
            self._answer(assignment, sequence)
        self._changes.keep_late(records)

    def _end(self, assignment: AssignmentId) -> None:
        self._world.world.service.end_batch(self._world.scene_now.holder, assignment)
        self._changes.land_what_she_wrote()

    def _complete(self, assignment: AssignmentId) -> bool:
        (state,) = self._world.world.rows(
            "SELECT state FROM assignment WHERE id = ?", str(assignment)
        )
        return state == (AssignmentState.COMPLETE.value,)


__all__ = ["FLOWS", "SIZES", "OfflineSteps"]
