"""The steps of UC-02 V15: the annotator names an individual tapir and joins its two tracks.

The batch asks the species and the individual (tests/support/named_tapirs.py). PACHA lists the known
individuals once she answered the species, so the first step saves the species of both tracks
with «not identifiable» as their individual. Each track has one box of hers, on a frame of its own,
as the two tracks of an animal that the tracker lost and found again.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable
from typing import TYPE_CHECKING, Final

import pytest

from pacha.annotation.errors import IndividualOnTwoTracks
from pacha.annotation.service import TYPE_FIELD_NAME
from pacha.shared_kernel.dtos import SequenceAnswer
from pacha.shared_kernel.identifiers import (
    IndividualId,
    MediaId,
    ObservationFieldId,
    SequenceId,
    TrackId,
)
from tests.acceptance.steps.scenario import Step
from tests.support.answers import give_facts
from tests.support.boxes import BoxScene
from tests.support.catalogue import both_flanks
from tests.support.named_tapirs import UNSURE, TapirScene, known

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_02 import AnswerWorld

_KNOWN: Final = "T-07"
_TORN_EAR: Final = "torn ear edge"


@dataclasses.dataclass
class IndividualSteps:
    """Performs the steps of V15 over the world of one scenario.

    Attributes:
        world: The world of the scenario.
        scene: The batch with the two tracks of the tapir, once the first step makes it.
        codes: The individual of each code.
        narrowed: The codes of the known tapirs with a torn ear edge.
        refused: Whether PACHA refused the same individual on the second track.
    """

    world: "AnswerWorld"
    scene: TapirScene | None = None
    codes: dict[str, IndividualId] = dataclasses.field(default_factory=dict)
    narrowed: list[str] = dataclasses.field(default_factory=list)
    refused: bool = False

    def given(self, step: Step) -> bool:
        """Build the state of the Given step of V15.

        Args:
            step: The step.

        Returns:
            True when the step is V15's.
        """
        steps: dict[str, Callable[[], None]] = {
            'a clip from station "KUY03" in which the tracker lost a tapir at 0:06 and picked it '
            "up as a second animal": self._two_tracks,
        }
        return _perform(steps, step)

    def when(self, step: Step) -> bool:
        """Carry out a When step of V15, through the service layer.

        Args:
            step: The step.

        Returns:
            True when the step is one of V15's.
        """
        steps: dict[str, Callable[[], None]] = {
            "Nora narrows the known tapirs to those with a torn ear edge": self._narrow,
            'Nora looks at the reference photos and earlier sightings of "T-07" beside the '
            "animal": self._look,
            'Nora picks "T-07" for the first track': self._pick,
            'Nora gives "T-07" to the second track too': self._pick_again,
            "Nora joins the two tracks": self._join,
        }
        return _perform(steps, step)

    def then(self, step: Step) -> bool | None:
        """Read a Then step of V15.

        Args:
            step: The step.

        Returns:
            Whether what the step states holds, or None when the step is not one of V15's.
        """
        steps: dict[str, Callable[[], bool]] = {
            'the first track is named "T-07"': lambda: (
                self._names_shown()
                == {self._tapirs.answers.track: _KNOWN, self._tapirs.second_track: None}
            ),
            "PACHA refuses, because one individual cannot be on two tracks of the same sequence": (
                lambda: self.refused and self._names_shown()[self._tapirs.second_track] is None
            ),
            'the joined track keeps "T-07"': lambda: (
                self._names_shown() == {self._tapirs.answers.track: _KNOWN}
            ),
        }
        read = steps.get(step.text)
        return None if read is None else read()

    @property
    def _tapirs(self) -> TapirScene:
        assert self.scene is not None  # The first step of V15 makes the scene.
        return self.scene

    def _two_tracks(self) -> None:
        answers = self.world.scene_now
        self.scene = scene = TapirScene.over(answers)
        frames = BoxScene(answers, (*answers.media, MediaId(uuid.uuid4())), self._type_field())
        answers.world.media.orders[answers.sequence] = frames.media
        for track, medium in zip((answers.track, scene.second_track), answers.media, strict=True):
            frames.give_type_field(track)
            frames.place(track, medium)
        torn = scene.catalogue.characteristic(_TORN_EAR)
        for code, marks in ((_KNOWN, frozenset({torn})), ("T-03", frozenset())):
            draft = scene.catalogue.draft(code, characteristics=marks, photos=both_flanks())
            self.codes[code] = scene.catalogue.individual(draft)
        self._save(scene.naming({answers.track: UNSURE, scene.second_track: UNSURE}))

    def _type_field(self) -> ObservationFieldId:
        ((found,),) = self.world.scene_now.world.rows(
            "SELECT id FROM observation_field"
            " WHERE fixed = 1 AND json_extract(name, '$.original') = ?",
            TYPE_FIELD_NAME,
        )
        return ObservationFieldId(uuid.UUID(str(found)))

    def _narrow(self) -> None:
        answers = self._tapirs.answers
        listed = answers.world.service.list_known_individuals(
            answers.holder, answers.sequence, answers.track
        )
        assert {each.code for each in listed} == {_KNOWN, "T-03"}
        self.narrowed = [
            each.code
            for each in listed
            if _TORN_EAR in {mark.wording for mark in each.characteristics}
        ]

    def _look(self) -> None:
        assert self.narrowed == [_KNOWN]
        answers = self._tapirs.answers
        tapir, service = self.codes[_KNOWN], answers.world.service
        seen = self._seen_before(tapir)
        listed = service.list_known_individuals(answers.holder, answers.sequence, answers.track)
        photos = next(each.reference_photos for each in listed if each.individual == tapir)
        assert len(photos) == len(both_flanks())
        sightings = service.list_individual_sightings(answers.holder, tapir)
        assert [each.medium for each in sightings] == [seen]

    def _seen_before(self, tapir: IndividualId) -> MediaId:
        """Seed an earlier sighting of the tapir, and give the photo that shows it."""
        answers, photo = self._tapirs.answers, MediaId(uuid.uuid4())
        earlier = SequenceId(uuid.uuid4())
        reads = answers.world.reads
        give_facts(answers.world, [earlier])
        facts = reads.facts[earlier]
        reads.facts[earlier] = dataclasses.replace(
            facts, captured_at=facts.captured_at - dt.timedelta(days=30)
        )
        answers.world.media.orders[earlier] = (photo,)
        with answers.world.by_hand() as rows:
            rows.execute(
                "INSERT INTO track (id, number, kind, origin, sequence, individual)"
                " VALUES (?, 1, 'animal', 'drawn', ?, ?)",
                (str(uuid.uuid4()), str(earlier), str(tapir)),
            )
        return photo

    def _pick(self) -> None:
        scene = self._tapirs
        picked = known(self.codes[_KNOWN])
        self._save(scene.naming({scene.answers.track: picked, scene.second_track: UNSURE}))

    def _pick_again(self) -> None:
        scene = self._tapirs
        picked = known(self.codes[_KNOWN])
        with pytest.raises(IndividualOnTwoTracks):
            self._save(scene.naming({scene.answers.track: picked, scene.second_track: picked}))
        self.refused = True

    def _join(self) -> None:
        answers = self._tapirs.answers
        answers.world.service.join_tracks(
            answers.holder, answers.sequence, answers.track, self._tapirs.second_track
        )
        # Her screen lists the tracks again after the join, and the row of this step names the read.
        assert list(self._names_shown()) == [answers.track]

    def _save(self, answer: SequenceAnswer) -> None:
        # Time passes between two saves, and her latest answer is the one written last (D-371).
        self._tapirs.answers.world.clock.advance(dt.timedelta(minutes=1))
        self._tapirs.answers.record(answer)

    def _names_shown(self) -> dict[TrackId, str | None]:
        """Read the individual that her screen shows on each track."""
        answers = self._tapirs.answers
        shown = answers.world.service.list_tracks(answers.holder, answers.sequence)
        return {each.track: each.individual for each in shown}


def _perform(steps: dict[str, Callable[[], None]], step: Step) -> bool:
    act = steps.get(step.text)
    if act is not None:
        act()
    return act is not None
