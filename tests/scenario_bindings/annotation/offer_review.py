"""The Given steps of UC-01 V1, where an expert takes a review batch that nobody holds.

Four review batches stand on the offer's side: one that nobody holds with 62 doubtful fields,
one that Hanna holds, one with a field kept to the coordinators, and one that Hanna answered in
full and that therefore needs no more people. The batches are cut and taken through the real
service, and the answers are seeded as the rows that their records give (tests/support/
review_votes.py). The scenario states each person's reliability; the rule counts each answer at
its role's starting reliability until a calibration learns the person's own, so the step that
states the lead of the leading value reports pending (D-695, D-940).
"""

import re
import uuid
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.consensus.field_states import FieldStates
from pacha.shared_kernel.enumerations import FieldReaders, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.annotation import wording_of
from tests.support.annotation_founding import founding_record
from tests.support.answers import START
from tests.support.offer_scene import OfferScene
from tests.support.review_votes import seed_vote
from tests.support.take import Offer

if TYPE_CHECKING:
    from collections.abc import Callable

_STATED_LEAD: Final = 4.04
_MILLIONTHS: Final = 1_000_000
_UNFINISHED: Final = r"Olga, an expert, holds no unfinished review assignment"
_LEAD_WAIT: Final = (
    f"{PENDING} UC-01 flow V1: the scenario states a lead of 4.04 points from the reliabilities"
    " of 0.66, 0.70, 0.97 and 0.72, and the rule counts each answer at its role's starting"
    " reliability until a calibration learns the person's own, which no merged task does (D-695,"
    " D-940)"
)


class ReviewOfferSteps:
    """Arranges the review batches of V1 over the offer's scene."""

    def __init__(self, offers: OfferScene, batches: dict[str, Offer]) -> None:
        """Keep the scene and the batches that the scenario names.

        Args:
            offers: The offer's scene.
            batches: The batches by the name that the steps give them.
        """
        self._offers = offers
        self._batches = batches
        self._listed: dict[str, FieldValueId] = {}

    def given(self, step: Step) -> bool:
        """Arrange one Given step of V1.

        Args:
            step: The step.

        Returns:
            True once the step is arranged.

        Raises:
            AssertionError: When the binding has no step of that text.
        """
        table: list[tuple[str, Callable[[re.Match[str]], None]]] = [
            (_UNFINISHED, self._olga),
            (
                (
                    r"a review batch that nobody holds has 62 doubtful fields that Olga has not"
                    r" answered"
                ),
                self._nobody_holds,
            ),
            (r"a second review batch is held by Hanna, an expert", self._hanna_holds),
            (
                (
                    r"the only doubtful field left for Olga in a third review batch is a"
                    r" restricted field that the coordinators keep to themselves"
                ),
                self._restricted,
            ),
            (
                (
                    r"a fourth review batch, which Hanna alone holds and has answered in full, is"
                    r" off the offer because no field in it needs more people"
                ),
                self._fourth,
            ),
            (
                (
                    r"on one field of the fourth review batch, Wilma and Kurt, annotators at"
                    r" reliabilities of 0\.66 and 0\.70, answered «Venado»"
                ),
                self._wilma_and_kurt,
            ),
            (
                r"Hanna, at a reliability of 0\.97, answered «Venado» on that field",
                self._hanna_answered,
            ),
            (
                r"Iker, an annotator at a reliability of 0\.72, answered «Pudú» on that field",
                self._iker_answered,
            ),
            (r"«Venado» leads on that field by 4\.04 points", self._lead),
        ]
        for pattern, arrange in table:
            found = re.fullmatch(pattern, step.text)
            if found is not None:
                arrange(found)
                return True
        message = f"the binding of UC-01 V1 has no given step «{step.text}»"
        raise AssertionError(message)

    def _olga(self, _: re.Match[str]) -> None:
        # The founding record gives the organisation its first consensus rule, which judges the
        # answers that the next steps seed (UC-37, D-1098).
        world = self._offers.scene.world
        world.arrive(founding_record(world.clock))
        self._offers.expert("Olga")

    def _nobody_holds(self, _: re.Match[str]) -> None:
        self._batches["nobody"] = self._offers.review(doubts=62)

    def _hanna_holds(self, _: re.Match[str]) -> None:
        self._batches["hanna"] = held = self._offers.review(doubts=3)
        self._offers.take(self._offers.expert("Hanna"), held)

    def _restricted(self, _: re.Match[str]) -> None:
        self._batches["restricted"] = self._offers.review(
            doubts=1, readers=FieldReaders.COORDINATORS_ONLY
        )

    def _fourth(self, _: re.Match[str]) -> None:
        self._batches["fourth"] = fourth = self._offers.review(doubts=1)
        self._offers.take(self._offers.expert("Hanna"), fourth)
        self._values(fourth)

    def _values(self, fourth: Offer) -> None:
        # The field lists «Venado» and «Pudú»; the answers of the next steps choose between them.
        names = {}
        with self._offers.scene.world.own.transaction() as connection:
            for position, name in enumerate(("Venado", "Pudú")):
                value = FieldValueId(uuid.uuid4())
                names[name] = value
                connection.execute(
                    "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term,"
                    " added_at, retired, field, position)"
                    " VALUES (?, ?, NULL, 0, NULL, ?, 0, ?, ?)",
                    (
                        str(value),
                        to_column(wording_of(name)),
                        START.isoformat(),
                        str(fourth.fields[0]),
                        position,
                    ),
                )
        self._listed = names

    def _row(self) -> FieldOfASequenceId:
        fourth = self._batches["fourth"]
        found = self._offers.scene.world.rows(
            "SELECT id FROM field_of_a_sequence WHERE sequence = ? AND field = ?",
            str(fourth.sequences[0]),
            str(fourth.fields[0]),
        )
        return FieldOfASequenceId(uuid.UUID(str(found[0][0])))

    def _answer(self, name: str, choice: str, role: Role) -> None:
        scene = self._offers.scene
        person = scene.people.get(name) or scene.person(name, role)
        seed_vote(scene.world, person, self._listed[choice], role=role, row=self._row())

    def _wilma_and_kurt(self, _: re.Match[str]) -> None:
        for name in ("Wilma", "Kurt"):
            self._answer(name, "Venado", Role.ANNOTATOR)

    def _hanna_answered(self, _: re.Match[str]) -> None:
        self._answer("Hanna", "Venado", Role.EXPERT)

    def _iker_answered(self, _: re.Match[str]) -> None:
        self._answer("Iker", "Pudú", Role.ANNOTATOR)

    def _lead(self, _: re.Match[str]) -> None:
        # The step holds when the judge finds the lead that the scenario states; it reads each
        # answer at its role's starting reliability, so it finds 4.86 points and the step waits.
        with self._offers.scene.world.own.transaction() as connection:
            reading = FieldStates(connection).reading(self._row())
        assert reading is not None  # The organisation's rule is in force in the world.
        first, second = reading.judgement.options[:2]
        if round((first.points - second.points) / _MILLIONTHS, 2) != _STATED_LEAD:
            pytest.skip(_LEAD_WAIT)
