"""The scenario binding of UC-01, Take a batch.

The world wires the real service, outbox, bus and subscriber over a file of its own, and fakes
what other modules and the cloud store do: the people, the facts and sizes of the media, the disk,
the limit of people for a batch and the arrival check of Synchronisation and membership
(tests/acceptance/steps/scenario.py). The steps of the offer, the take's result and the open
assignments live in tests/scenario_bindings/annotation/offer_steps.py.

The following steps report pending, each at the step that names work this world lacks:

- The arrival of a batch's media on her computer (UC-01 main.4, E9). Annotation's view tells
  Media's AssignmentMedia that the take counted, and the core runs AssignmentMedia after each
  exchange, which tests/integration/local_api/test_core_assignment_media.py checks. This world
  holds Annotation alone, so it has no local store for the media to reach.
- E9's case of a take that never reached the cloud store, which needs the second read of the
  store (VerdictView.get_verdict, still a skeleton) and a reaction that drops the take's rows.
- E6's take whose connection drops before the record leaves her computer, which task S-UNSENT
  (#557) refuses. The first half of E6 runs: the enforcement point refuses her list of batches
  while the cloud store does not answer (UC-01 E6, D-370).
- V1's step that states the lead of 4.04 points. The scenario gives each person a reliability of
  her own, and the rule counts each answer at its role's starting reliability until a calibration
  learns the person's (D-695, D-940), so the steps before it arrange the four review batches
  (tests/scenario_bindings/annotation/offer_review.py) and the flow pends there.
"""

import hashlib
import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

from pacha.annotation import errors
from pacha.shared_kernel.bus import Arrival
from pacha.shared_kernel.enumerations import PersonStatus, Role
from pacha.shared_kernel.errors import ContractError
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Record, Verdict, encode_record, fingerprint_of
from pacha.shared_kernel.values import ArrivalKey, PersonReading
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.annotation.offer_steps import OfferSteps
from tests.support.annotation import PartitionWorld
from tests.support.bus import stamp_at
from tests.support.fake_people import FakePeople
from tests.support.offer_scene import OfferScene
from tests.support.take import Offer, Scene

_BATCH_CODE: Final = re.compile(r"CAM\d{2}-\d{4}-[0-9a-f]{4}")
_CHANGE_FIRST: Final = re.compile(
    r"Greta, a coordinator, (?P<change>.+), and that change reaches the cloud store"
    r" before Nadia's request"
)
_ANONYMOUS: Final = ""
"""The key of a batch that a step names without its code, such as «a batch»."""


@dataclass
class TakeWorld:  # pylint: disable=too-many-instance-attributes  # One scenario's state.
    """A world for the flows of UC-01 that only take a batch.

    Attributes:
        scene: The wired module with the people it made.
        batches: The batches on offer, by the code that the feature file gives them.
        refused: The exception that the last take raised, or None.
        taken: The record of the last take that the service wrote, or None.
        at_arrival: The people as the arrival check reads them, after a coordinator's change
            that reached the cloud store before the person's computer received it (UC-01 E4);
            None when no change came first.
        landed: The records that already arrived, so each lands once.
        steps: The steps of the offer, the take's result and the open assignments.
    """

    scene: Scene
    batches: dict[str, Offer] = field(default_factory=dict)
    refused: Exception | None = None
    taken: Record | None = None
    at_arrival: FakePeople | None = None
    landed: set[object] = field(default_factory=set)
    steps: OfferSteps = field(init=False)

    def __post_init__(self) -> None:
        """Give the offer's steps this world's batches and people."""
        self.steps = OfferSteps(OfferScene(self.scene), self.batches, self._person)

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
            yield cls(Scene(world))

    # --- the people and the batches the steps name

    def _person(self, name: str) -> PersonId:
        known = self.scene.people.get(name)
        return known if known is not None else self.scene.person(name, Role.ANNOTATOR)

    def _batch(self, step: Step) -> Offer:
        found = _BATCH_CODE.search(step.text)
        key = _ANONYMOUS if found is None else found.group()
        if key not in self.batches:
            self.batches[key] = OfferScene(self.scene).batch(sequences=2)
        return self.batches[key]

    def _land_what_was_written(self) -> None:
        # The cloud store holds the batch's records before anyone takes it.
        waiting = [r for r in self.scene.written() if r.identifier not in self.landed]
        self.landed.update(r.identifier for r in waiting)
        self.scene.world.arrive(*waiting)

    def _assignments_of(self, name: str) -> list[tuple[object, ...]]:
        return self.scene.world.rows(
            "SELECT id FROM assignment WHERE holder = ?", str(self._person(name))
        )

    def _first_name(self, step: Step) -> str:
        return step.text.split()[0].removesuffix("'s")

    # --- Given

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        if self.steps.given(step):
            return
        text = step.text
        offer = self._batch(step)
        if re.fullmatch(r"\w+ is choosing (a batch|batch \S+)", text):
            self._person(self._first_name(step))
        elif text.startswith("other people's answers meanwhile complete"):
            for sequence in offer.sequences:
                for observation_field in offer.fields:
                    self.scene.finalise(sequence, observation_field)
        elif text.endswith("computer already knows this"):
            return  # The rows of this computer already show what the step says.
        elif text.startswith("Greta, a coordinator, cancels"):
            with self.scene.world.own.transaction() as connection:
                connection.execute(
                    "UPDATE batch SET state = 'Cancelled', cancel_reason = ? WHERE id = ?",
                    ("a coordinator cancelled it", str(offer.batch)),
                )
        elif "reached the cloud store before Nadia takes the batch" in text:
            self._another_person_took_the_last_place(offer)
        elif (first := _CHANGE_FIRST.fullmatch(text)) is not None:
            self._change_before_the_take_arrives(first.group("change"), step)
        else:
            self._unknown(step)

    def _change_before_the_take_arrives(self, change: str, step: Step) -> None:
        # Her computer has not received the change, so its people view keeps her as she was. Only
        # the arrival check reads the change, since it judges the take by the state at the
        # take's arrival (UC-01 E4, D-370).
        nadia = self._person("Nadia")
        now = self.scene.world.people.get_person(nadia)
        if change == "removes Nadia's annotator role":
            changed = PersonReading(
                status=now.status, roles_in_force=now.roles_in_force - {Role.ANNOTATOR}
            )
        elif change == "sets Nadia inactive":
            changed = PersonReading(status=PersonStatus.INACTIVE, roles_in_force=now.roles_in_force)
        else:
            self._unknown(step)
        self.at_arrival = FakePeople({**self.scene.world.people.readings, nadia: changed})

    def _another_person_took_the_last_place(self, offer: Offer) -> None:
        world = self.scene.world
        # The first case of the scenario ended with every field Final; the second starts with the
        # fields open again and one place left.
        with world.own.transaction() as connection:
            connection.execute("UPDATE field_of_a_sequence SET state = 'Open'")
        world.limits.allowed[offer.batch] = 1
        self._land_what_was_written()
        kurt = self._person("Kurt")
        world.arrive(self.scene.foreign_take(kurt, offer))

    # --- When

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        if self.steps.when(step):
            return
        if not re.fullmatch(r"\w+ tries to take (a batch|\S+)", step.text):
            self._unknown(step)
        world = self.scene.world
        offer = self._batch(step)
        self._land_what_was_written()
        self.refused = self.taken = None
        try:
            world.service.take_batch(self._person(self._first_name(step)), offer.batch)
        except ContractError as refusal:
            self.refused = refusal
            return
        (self.taken,) = world.outbox.appended[-1]
        if self.at_arrival is not None:
            self._arrive_judged(self.taken, self.at_arrival)

    def _arrive_judged(self, record: Record, people: FakePeople) -> None:
        # This world plays the arrival check of Synchronisation and membership. The check judges
        # the take by the author's standing at its arrival, with the rule that her computer
        # applied when she took the batch (UC-01 E4, D-370).
        world = self.scene.world
        reason = _why_not_counted(people.get_person(record.author))
        verdict = Verdict.COUNTS if reason is None else Verdict.NOT_COUNTED
        world.minutes += 1
        judged = record.model_copy(update={"verdict": verdict, "reason": reason})
        key = ArrivalKey(stamp_at(world.minutes), record.identifier)
        world.history.land(Arrival(key, judged, fingerprint_of(encode_record(record))))
        world.bus.catch_up()

    # --- Then

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        held = self.steps.then(step)
        if held is not None:
            return held
        holds: dict[str, Callable[[Step], bool]] = {
            "PACHA says that nothing is left for her in that batch": self._nothing_left,
            "PACHA says that the batch already has the people its consensus rule needs": self._full,
            "PACHA shows her the batches again": self._back_to_the_list,
            "PACHA issues no assignment": self._no_assignment,
            "PACHA says she cannot take a batch": self._not_counted,
            (
                "Nadia's take stays in the history, marked not counted with its reason"
            ): self._not_counted,
            (
                "PACHA says the batch is no longer on offer because a coordinator cancelled it"
            ): self._cancelled,
        }
        # The feature file names the person in one scenario and says «her» in another.
        text = re.sub(
            r"^PACHA shows \w+ the batches again$", "PACHA shows her the batches again", step.text
        )
        check = holds.get(text)
        if check is None:
            self._unknown(step)
        assert check is not None  # _unknown raises, so a check exists past this line.
        return check(step)

    def _refusal_says(self, error: type[Exception], words: str) -> bool:
        return isinstance(self.refused, error) and words in str(self.refused)

    def _nothing_left(self, step: Step) -> bool:
        del step
        return self._refusal_says(errors.BatchNothingLeftForHolder, "no field left")

    def _full(self, step: Step) -> bool:
        del step
        return self._refusal_says(
            errors.BatchNothingLeftForHolder, "people its consensus rule needs"
        )

    def _cancelled(self, step: Step) -> bool:
        del step
        return self._refusal_says(errors.BatchNoLongerOnOffer, "cancelled")

    def _back_to_the_list(self, step: Step) -> bool:
        # The window shows the offer again after any refusal; the offer itself is a query that
        # a later task builds, so this step only reads that the take was refused.
        del step
        return self.refused is not None

    def _no_assignment(self, step: Step) -> bool:
        return not self._assignments_of("Nadia") and not self._assignments_of(
            self._first_name(step)
        )

    def _not_counted(self, step: Step) -> bool:
        del step
        judged = [
            item
            for item in self.scene.world.history.arrivals.values()
            if self.taken is not None and item.record.identifier == self.taken.identifier
        ]
        return (
            len(judged) == 1
            and judged[0].record.verdict is Verdict.NOT_COUNTED
            and judged[0].record.reason is not None
            and not self._assignments_of("Nadia")
        )

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-01 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        world = self.scene.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(f"{len(world.outbox.appended)}:{len(world.history.arrivals)}".encode())
        return digest.digest()


def _why_not_counted(reading: PersonReading) -> str | None:
    # The two cases of UC-01 E4, each with the reason that the history keeps for the take.
    if reading.status is PersonStatus.INACTIVE:
        return "she was set inactive before her take arrived"
    if Role.ANNOTATOR not in reading.roles_in_force:
        return "her annotator role ended before her take arrived"
    return None


open_world = TakeWorld.open
__all__ = ["Keyword", "TakeWorld", "open_world"]
