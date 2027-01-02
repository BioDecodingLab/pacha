"""The world of UC-11 flow V5, Export the dataset, which lifts the mark «not public» (uc_11.py).

Flow V5 lifts the mark «not public» from photos that show no person. A coordinator states that two
photos show neither a person nor a vehicle, and PACHA refuses when an annotator's answer on their
sequence holds a person, naming that answer (UC-11 V5.2). The lift belongs to Annotation, and the
package for publication that then takes the photos belongs to Publication, so the world is the
export's own, with the two photos among 96 media that carry the mark. ``uc_11.py`` hands this
world the steps of V5 and the steps of every other flow to the world of the export.
"""

import re
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.annotation.errors import AnswerHoldsPersonOrVehicle
from pacha.shared_kernel.dtos import PersonOrVehicleAnswer
from pacha.shared_kernel.enumerations import ExportPurpose
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import MediaId, PersonId
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.publication.season_photos import (
    detect_person,
    files_in,
    import_photos,
    land,
    show_people,
    take_photos,
    write_package,
)
from tests.scenario_bindings.publication.uc_11_world import ExportWorld
from tests.support.annotation import wording_of
from tests.support.answers import AnswerScene, blank_answer
from tests.support.scenario_worlds import digest_of, unknown_step

_MINE: Final = frozenset({"V5"})
"""The flows whose steps this binding performs; binding another flow's steps adds it here."""
_STEPS_WAIT: Final = "its steps wait for the task that builds the export of a package"
_MARKED: Final = 96
"""The media that show people in the scenario, whose marks the package leaves out."""
_STUMP_PHOTOS: Final = 2
"""The photos of a tree stump that the model took for a person."""
_SHOW_PEOPLE: Final = re.compile(
    r"96 media of «Survey 2025» show people by an answer or a proposal and are left out of its"
    r" package for publication"
)
_STUMP_STATION: Final = (
    "2 of them are photos of CAM06, a station where no sensitive species has been named"
)
_MODEL_ERRED: Final = "in these 2 photos the model took a tree stump for a person"
_ANSWERED: Final = re.compile(
    r"an annotator answered (?P<answer>blank|«persona») on the sequence of these photos"
)
_STATED: Final = (
    "Greta, a coordinator, states that the 2 photos show neither a person nor a vehicle"
)
_NAMED: Final = "PACHA names that answer and lifts nothing"
_LIFTED: Final = (
    "PACHA lifts their mark not public, signed by Greta, and the package for publication now takes"
    " their files, while the other 94 media showing people go in only as rows marked not public"
)


@dataclass
class LiftWorld:
    """The annotator's sequence of two photos, among 96 media that carry a mark not public.

    Attributes:
        export: The export's three modules over one data folder.
        scene: The annotator's taken batch, whose sequence holds the two photos of the tree stump.
        refused: The answers that PACHA named when it refused a lift, one for each photo.
        before: The digest of the module's file before Greta stated her case.
        package: The package for publication, which Greta writes once the marks are lifted.
    """

    export: ExportWorld
    scene: AnswerScene
    refused: list[AnswerHoldsPersonOrVehicle] = field(default_factory=list)
    before: bytes = b""
    package: Path | None = None

    @classmethod
    @contextmanager
    def open(cls, folder: Path) -> Iterator[Self]:
        """Open a world with the sequence and the coordinator, and close its files at the end.

        Args:
            folder: A folder of the scenario's own.

        Yields:
            The world.
        """
        with ExportWorld.open(folder) as export:
            yield cls(export, take_photos(export, import_photos(export)))

    @property
    def coordinator(self) -> PersonId:
        """Greta, who lifts the marks."""
        return self.export.coordinator

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        _refuse_other_flows(step)
        text = step.text
        if _SHOW_PEOPLE.fullmatch(text):
            # The model marks the two photos of the stump, in a later step.
            show_people(self.export, _MARKED - _STUMP_PHOTOS)
        elif text == _STUMP_STATION:
            return  # The two photos come from a card of the season's open station.
        elif text == _MODEL_ERRED:
            detect_person(self.scene)
        elif (answered := _ANSWERED.fullmatch(text)) is not None:
            self._annotator_answers(answered["answer"])
        else:
            self._unknown(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        _refuse_other_flows(step)
        if step.text != _STATED:
            self._unknown(step)
        self.before = self.snapshot()
        for medium in self.scene.media:
            try:
                self.scene.world.service.lift_not_public_mark(self.coordinator, medium)
            except AnswerHoldsPersonOrVehicle as refusal:
                self.refused.append(refusal)
        if not self.refused:
            # A Then step only reads, so the package that it reads is written here.
            land(self.scene)
            self.package = write_package(
                self.export, "publication", purpose=ExportPurpose.PUBLICATION
            )

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through queries only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        _refuse_other_flows(step)
        if step.text not in {_NAMED, _LIFTED}:
            self._unknown(step)
        named = self.scene.world.service.get_answer_holding_person_or_vehicle(
            self.coordinator, self.scene.media[0]
        )
        return self._lifted(named) if step.text == _LIFTED else self._refused(named)

    def _lifted(self, named: PersonOrVehicleAnswer | None) -> bool:
        assert self.package is not None, "the When step wrote the package"
        signed = self.scene.world.rows("SELECT medium, lifted_by FROM not_public_mark WHERE lifted")
        marked = {
            MediaId(uuid.UUID(str(medium)))
            for (medium,) in self.scene.world.rows(
                "SELECT medium FROM not_public_mark WHERE lifted = 0"
            )
        }
        carried = files_in(self.package)
        return (
            named is None
            and {(str(medium), str(self.coordinator)) for medium in self.scene.media} <= set(signed)
            and all(carried[medium] for medium in self.scene.media)
            and len(marked) == _MARKED - _STUMP_PHOTOS
            and not any(carried[medium] for medium in marked)
        )

    def _refused(self, named: PersonOrVehicleAnswer | None) -> bool:
        lifted = self.scene.world.rows(
            "SELECT COUNT(*) FROM not_public_mark WHERE lifted_by IS NOT NULL"
        )
        return (
            isinstance(named, PersonOrVehicleAnswer)
            and named.author == self.scene.holder
            and named.value == "persona"
            and len(self.refused) == _STUMP_PHOTOS
            and lifted == [(0,)]
            and self.snapshot() == self.before
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        return digest_of(self.scene.world) + self.export.snapshot()

    def _annotator_answers(self, answer: str) -> None:
        scene = self.scene
        if answer == "blank":
            scene.record(blank_answer(scene.sequence))
        else:
            with scene.world.own.transaction() as connection:
                connection.execute(
                    "UPDATE field_value SET name = ? WHERE id = ?",
                    (to_column(wording_of("persona")), str(scene.person)),
                )
            scene.record(scene.answer(scene.chose(scene.person)))
        land(scene)

    def _unknown(self, step: Step) -> NoReturn:
        unknown_step("UC-11", step)


def _refuse_other_flows(step: Step) -> None:
    """Report a flow pending, with its reason, unless this binding performs its steps.

    Raises:
        pytest.skip.Exception: The flow is not one of this binding's.
    """
    if step.flow not in _MINE:
        pytest.skip(f"{PENDING} UC-11 flow {step.flow}: {_STEPS_WAIT}")


__all__ = ["LiftWorld"]
