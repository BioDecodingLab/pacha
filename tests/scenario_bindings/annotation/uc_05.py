"""The scenario binding of UC-05, Hand back a batch.

Five worlds run, each in a folder of its own, and each wires the real service, outbox, bus and
subscriber over a file, and plays the cloud store, which receives each record that the people sign
(tests/acceptance/steps/scenario.py):

- The main flow and E3, in ``HandBackMain``: an annotator hands back a batch for lack of time, and
  the preview and the result read her answers, her open sequence and the sequences she set aside;
  in E3 another reason needs its note.
- V1, in ``HandBackOffline``: the hand-back waits for the connection, and PACHA records nothing.
- V3, in ``HandBackWithdrawn``: she withdraws the hand-back and finishes the open sequence first.
- V4, in ``HandBackWorld``: PACHA hands back a specialist's review batch at her time limit. Her
  answers from the trip arrive afterwards, and a coordinator counts them from the list of late
  acts, on a computer of her own (tests/support/late_desk.py).
- V2, V5 and E2, in ``HandBackOthers``: experts hand back review batches, a media problem holds an
  annotation batch, and a hand-back meets an assignment that closed another way. V5 reports pending
  at the hold, which no merged operation writes.

E1 waits for the summary of an annotator's answers (task Q-A6, #161).
"""

import datetime as dt
import hashlib
import re
import uuid
from collections.abc import Callable, Iterable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.annotation.rule_effect import NO_EFFECT
from pacha.shared_kernel.dtos import BatchNaming, NamedPerson, Notice, UnsavedWork
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    HandBackReason,
    NotCountedReason,
    NoticeKind,
    Role,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    FieldValueId,
    MediaId,
    TrackId,
)
from pacha.shared_kernel.records import Record
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.annotation.hand_back_flows import HandBackMain
from tests.scenario_bindings.annotation.hand_back_offline import HandBackOffline
from tests.scenario_bindings.annotation.hand_back_others import HandBackOthers
from tests.scenario_bindings.annotation.hand_back_withdraw import HandBackWithdrawn
from tests.support.annotation import KEY, PartitionWorld
from tests.support.answers import give_facts
from tests.support.late_desk import LateDesk
from tests.support.review_answers import ReviewScene
from tests.support.scenario_worlds import ShellBeside
from tests.support.take import Scene

_NAMED: Final = re.compile(
    r"(?P<coordinator>\w+) named specialist \"(?P<name>\w+)\", a specialist in birds,"
    r" on the birds review batch, with (?P<days>\d+) days"
)
_HOLDS: Final = re.compile(r"the batch holds (?P<fields>\d+) doubtful fields")
_ANSWERED: Final = 5
_LATER: Final = 2
"""How many fields the specialist answers before the trip, and offline on it."""

_OTHERS: Final = frozenset({"V2", "V5", "E2"})
_WAITS: Final = {
    "E1": "get_answer_summary and list_person_answers of task Q-A6 (#161)",
}
_NOT_WRITTEN: Final = "its world is not written"


@dataclass
class HandBackWorld:
    """A world for the flow of UC-05 in which PACHA hands back at a specialist's time limit.

    Attributes:
        scene: The wired module with the people it made.
        naming: The coordinator, the specialist and her days, until the batch's step cuts it.
        work: The specialist's work on the batch, once a coordinator named her on it.
        offline: The records of the answers that she gave on the trip.
        told: The notices of each person after the hand-back, by name.
        desk: Alma's computer with the list of late acts, once the laptop is back online.
        beside: Closes the shell and the computer that the steps opened beside the module.
    """

    scene: Scene
    naming: tuple[str, str, int] | None = None
    work: ReviewScene | None = None
    offline: list[Record] = field(default_factory=list)
    told: dict[str, list[Notice]] = field(default_factory=dict)
    desk: LateDesk | None = None
    beside: ExitStack = field(default_factory=ExitStack)

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world in a folder, and close its files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with PartitionWorld.open(folder) as world:
            made = cls(Scene(world))
            with made.beside:
                yield made

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        if step.text == "an organisation with the default consensus rule":
            return  # A hand-back reads no rule, so the founding's rows add nothing here.
        text = step.text
        if (named := re.fullmatch(r'coordinator "(?P<name>\w+)" is identified', text)) is not None:
            self.scene.person(named["name"], Role.COORDINATOR)
        elif (naming := _NAMED.fullmatch(text)) is not None:
            self.naming = (naming["coordinator"], naming["name"], int(naming["days"]))
        elif (holds := _HOLDS.fullmatch(text)) is not None and self.naming is not None:
            self._name_specialist(*self.naming, fields=int(holds["fields"]))
        elif text.endswith("answered 5 of them and then travelled"):
            before = len(self.world.outbox.appended)
            self._answer(range(_ANSWERED))
            made = self.world.outbox.appended[before:]
            self.world.arrive(*(record for act in made for record in act))
        elif text.endswith("answered 2 more offline on the laptop and left a third open"):
            with self.world.outbox.held() as held:
                self._answer(range(_ANSWERED, _ANSWERED + _LATER))
            self.offline = list(held)
            her = self._her_work()
            self.world.work.keep_open_work(
                her.expert,
                her.fields[_ANSWERED + _LATER],
                UnsavedWork(tracks=(), track_answers=(), chosen_value=str(her.values[0])),
                assignment=her.assignment,
                changed_at=self.world.clock.now(),
            )
        else:
            self._unknown(step)

    def _name_specialist(self, coordinator: str, name: str, days: int, *, fields: int) -> None:
        # The coordinator names her once the batch's doubtful fields are known, and the cloud
        # store lands the naming.
        specialist = self.scene.person(name, Role.SPECIALIST)
        offer = self.scene.review_batch(doubts=fields)
        named = NamedPerson(person=specialist, time_limit=dt.timedelta(days=days))
        self.world.service.assign_batch(
            self.scene.people[coordinator],
            {BatchNaming(batch=offer.batch, people=frozenset({named}))},
        )
        self.world.arrive(*self.scene.written())
        give_facts(self.world, offer.sequences)
        ((assignment,),) = self.world.rows("SELECT id FROM assignment")
        rows = self.world.rows("SELECT sequence, id FROM field_of_a_sequence")
        row_of = {str(sequence): FieldOfASequenceId(uuid.UUID(str(row))) for sequence, row in rows}
        self.work = ReviewScene(
            scene=self.scene,
            world=self.world,
            expert=specialist,
            offer=offer,
            assignment=AssignmentId(uuid.UUID(str(assignment))),
            fields=tuple(row_of[str(sequence)] for sequence in offer.sequences),
            observation_field=offer.fields[0],
            track=TrackId(uuid.uuid4()),
            values=(FieldValueId(uuid.uuid4()), FieldValueId(uuid.uuid4())),
            person=FieldValueId(uuid.uuid4()),
            media=(MediaId(uuid.uuid4()), MediaId(uuid.uuid4())),
        )
        self.work.seed()

    def _her_work(self) -> ReviewScene:
        assert self.work is not None
        return self.work

    def _answer(self, places: Iterable[int]) -> None:
        her = self._her_work()
        for place in places:
            self.world.service.record_answer(her.expert, her.fields[place], her.value_answer())

    def _time_passes(self) -> None:
        """Let the 14 days pass while the shell beside the module tells people."""
        assert self.naming is not None
        _, name, days = self.naming
        people = self.scene.people
        shell = self.beside.enter_context(
            ShellBeside.beside(self.world, self.world.folder / "shell")
        )
        shell.audience.coordinator_set = frozenset({people["Alma"]})
        assert shell.notices_of(people[name]) == []
        # The coordinator's computer hands back, so its key signs the record (D-580).
        self.world.people.keys[KEY] = people["Alma"]
        before = len(self.world.outbox.appended)
        self.world.clock.advance(dt.timedelta(days=days, minutes=1))
        self.world.service.hand_back_overdue_assignments(self.world.clock.now())
        made = self.world.outbox.appended[before:]
        # The hand-back counts only when it arrives after the 14 days (D-370).
        self.world.minutes += days * 24 * 60 + 1
        self.world.arrive(*(record for act in made for record in act))
        self.told = {each: shell.notices_of(people[each]) for each in (name, "Alma")}

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        if step.text == "the 14 days pass":
            self._time_passes()
        elif step.text.endswith("comes back online"):
            self.desk = self.beside.enter_context(LateDesk.beside(self.world))
            self.desk.synchronise(self._her_answers_arrive)
        else:
            self._unknown(step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        checks: tuple[tuple[str, Callable[[], bool]], ...] = (
            ("with the reason that the time ran out", self._time_ran_out),
            ("loses the work on the open field", self._open_work_lost),
            ("closes as Handed back", self._closed),
            ("count at an expert's weight", self._first_answers_count),
            ("is on the experts' offer", self._on_offer),
            ("tells Ilse and the coordinators", self._both_told),
            ("arrive after the hand-back and stay", self._later_answers_out),
            ("Alma may count them", self._alma_counts_them),
        )
        check = next((each for part, each in checks if part in step.text), None)
        return self._unknown(step) if check is None else check()

    def _both_told(self) -> bool:
        her = self._her_work()
        told = {
            name: [(each.kind, each.assignment) for each in notices]
            for name, notices in self.told.items()
        }
        notice = [(NoticeKind.TIME_LIMIT_PASSED, her.assignment)]
        return told == {"Ilse": notice, "Alma": notice}

    def _time_ran_out(self) -> bool:
        reasons = self.world.rows("SELECT reason FROM hand_back")
        return reasons == [(HandBackReason.HER_TIME_RAN_OUT.value,)]

    def _open_work_lost(self) -> bool:
        her = self._her_work()
        return self.world.service.get_open_assignment(her.expert, AssignmentKind.REVIEW) is None

    def _closed(self) -> bool:
        return self.world.rows("SELECT state FROM assignment") == [
            (AssignmentState.HANDED_BACK.value,)
        ]

    def _counted(self) -> list[tuple[object, ...]]:
        return self.world.rows(
            "SELECT author_role, not_counted_reason, COUNT(*) FROM answer"
            " GROUP BY author_role, counted, not_counted_reason ORDER BY counted DESC"
        )

    def _first_answers_count(self) -> bool:
        return self._counted() == [(Role.EXPERT.value, None, _ANSWERED)]

    def _on_offer(self) -> bool:
        expert = self.scene.person("Lorena", Role.EXPERT)
        offered = self.world.service.list_offered_review_batches(expert, local_media_only=False)
        her = self._her_work()
        without = self.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE id NOT IN (SELECT o.field_of_a_sequence"
            " FROM observation o JOIN answer a ON a.id = o.id WHERE a.counted = 1)"
        )
        assert len(without) == len(her.fields) - _ANSWERED
        return [each.batch for each in offered] == [her.offer.batch]

    def _later_answers_out(self) -> bool:
        closed = NotCountedReason.ASSIGNMENT_CLOSED.value
        return self._counted() == [
            (Role.EXPERT.value, None, _ANSWERED),
            (Role.EXPERT.value, closed, _LATER),
        ]

    def _her_answers_arrive(self) -> None:
        assert self.desk is not None
        for record in self.offline:
            self.desk.arrive(record)

    def _alma_counts_them(self) -> bool:
        """Read the group in the coordinator's list, and the preview that she reads first."""
        assert self.desk is not None
        late = {record.identifier for record in self.offline}
        (group,) = self.desk.listed()
        assert (group.author, group.left) == (self._her_work().expert, False)
        assert group.reason is NotCountedReason.ASSIGNMENT_CLOSED
        assert {act.record for act in group.acts} == late
        # The preview admits only acts that she may count, and this world's organisation has no
        # rule yet, so no field would change (tests/contract_bindings show one that would).
        effect = self.world.service.get_late_acts_effect(self.scene.people["Alma"], late)
        return effect == NO_EFFECT

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        kept = (
            database_digest(self.world.own.connection),
            len(self.world.outbox.appended),
            len(self.world.history.arrivals),
        )
        return hashlib.sha256(repr(kept).encode()).digest()

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-05 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)


type _FlowWorld = (
    HandBackMain | HandBackOffline | HandBackWithdrawn | HandBackWorld | HandBackOthers
)
"""The world of one flow, which performs that flow's steps."""


@dataclass
class HandBackWorlds:
    """The worlds of the flows that run, each in a folder of its own.

    Attributes:
        main: The world of the main flow.
        offline: The world of V1.
        withdrawn: The world of V3.
        time_limit: The world of V4.
        others: The world of V2, V5 and E2.
    """

    main: HandBackMain
    offline: HandBackOffline
    withdrawn: HandBackWithdrawn
    time_limit: HandBackWorld
    others: HandBackOthers

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open the worlds, and close their files at the end of the with block.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The worlds.
        """
        for name in ("main", "v1", "v3", "v4", "others"):
            (folder / name).mkdir()
        with (
            HandBackMain.open(folder / "main") as main,
            HandBackOffline.open(folder / "v1") as offline,
            HandBackMain.open(folder / "v3") as held,
            HandBackWorld.open(folder / "v4") as time_limit,
            PartitionWorld.open(folder / "others") as world,
        ):
            yield cls(main, offline, HandBackWithdrawn(held), time_limit, HandBackOthers(world))

    def _world(self, step: Step) -> _FlowWorld:
        if step.flow in _WAITS:
            pytest.skip(f"{PENDING} UC-05 flow {step.flow} waits for {_WAITS[step.flow]}")
        if step.flow in _OTHERS:
            return self.others
        worlds: dict[str, _FlowWorld] = {
            "main": self.main,
            "V1": self.offline,
            "V3": self.withdrawn,
            "V4": self.time_limit,
            "E3": self.main,
        }
        if step.flow not in worlds:
            pytest.skip(f"{PENDING} UC-05 flow {step.flow}: {_NOT_WRITTEN}")
        return worlds[step.flow]

    def given(self, step: Step) -> None:
        """Build the state that a Given step states, in the world of the step's flow.

        Args:
            step: The step to arrange.
        """
        self._world(step).given(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, in the world of the step's flow.

        Args:
            step: The step to perform.
        """
        self._world(step).when(step)

    def then(self, step: Step) -> bool:
        """Tell whether a Then step holds, in the world of the step's flow.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        return self._world(step).then(step)

    def snapshot(self) -> bytes:
        """Digest the state of every world."""
        return hashlib.sha256(
            self.main.snapshot()
            + self.offline.snapshot()
            + self.withdrawn.snapshot()
            + self.time_limit.snapshot()
            + self.others.snapshot()
        ).digest()


open_world = HandBackWorlds.open
__all__ = ["HandBackWorld", "HandBackWorlds", "open_world"]
