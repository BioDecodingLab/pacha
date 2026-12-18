"""The scenario binding of UC-09, Measure inter-observer agreement.

The world wires the real service over a file of its own and arranges the people, their field and
their answers as ``AgreementScene`` does (tests/support/agreement_scene.py). Flow E2 runs: a
coordinator asks for a rank that the species list lacks, and then for one that it holds.

Main, V1, V2 and V3 report pending at their first step, since this binding builds no step of them
and skips every step of every flow but E2. Each of them needs, further on, something that no merged
operation writes: the figure that a dataset version recorded (UC-08), the box score's keep-or-fix
alpha, which ``get_agreement_figures`` leaves empty because no operation stores the detector's
boxes that two people kept or changed (D-799), the agreement of tracks, which it leaves empty
because no operation stores whether a person judged a track a real animal, and the record of a
reveal, which the tasks of UC-52 write.
"""

import hashlib
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn, Self

import pytest

from pacha.shared_kernel.dtos import AgreementReport
from pacha.shared_kernel.enumerations import TaxonRank
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.files import database_digest
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.agreement_scene import AgreementScene
from tests.support.annotation import PartitionWorld

_ASKS: Final = re.compile(r"(?P<name>\w+) asks to compare species answers at the (?P<rank>\w+)")
_CHOOSES: Final = re.compile(r"(?P<name>\w+) chooses the (?P<rank>\w+)")
_RANKS: Final = {"family": TaxonRank.FAMILY, "genus": TaxonRank.GENUS}
_WAITS: Final = (
    "the figure that a dataset version recorded, the keep-or-fix alpha and the agreement of "
    "tracks, which no merged operation writes, and the record of a reveal"
)


@dataclass
class AgreementWorld:
    """A world for the flows of UC-09 that measure the answers of two annotators.

    Attributes:
        scene: The coordinator, the two annotators, their field and their answers.
        refusal: The refusal of the last rank that the coordinator asked for, or None.
        report: The report of the last measure that succeeded, or None.
    """

    scene: AgreementScene
    refusal: InvalidInputError | None = None
    report: AgreementReport | None = field(default=None)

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
            yield cls(AgreementScene.open(world))

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.world

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        self._wait_unless_mine(step)
        if step.text == "an organisation with the default consensus rule":
            return  # Agreement reads no rule, so the founding's rows add nothing here.
        if step.text == 'coordinator "Alma" is identified':
            self.world.people.names[self.scene.coordinator] = "Alma"
        elif (
            step.text == "the species list of the organisation holds the species and the genus only"
        ):
            return  # The scene's list holds species and one genus, and no other rank.
        else:
            self._unknown(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self._wait_unless_mine(step)
        asked = _ASKS.fullmatch(step.text) or _CHOOSES.fullmatch(step.text)
        if asked is None:
            self._unknown(step)
        self.refusal, self.report = None, None
        try:
            self.report = self.world.service.get_agreement_figures(
                self.scene.coordinator, self.scene.scope, {self.scene.field}, _RANKS[asked["rank"]]
            )
        except InvalidInputError as refusal:
            self.refusal = refusal

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        self._wait_unless_mine(step)
        if step.text == "PACHA names the two ranks the list holds":
            ranks = self.world.service.list_species_list_ranks(self.scene.coordinator)
            return self.refusal is not None and ranks == [TaxonRank.SPECIES, TaxonRank.GENUS]
        if step.text == "PACHA measures the species answers at the genus":
            return (
                self.refusal is None
                and self.report is not None
                and [each.field for each in self.report.fields] == [self.scene.field]
            )
        return self._unknown(step)

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        kept = (database_digest(self.world.own.connection), len(self.world.outbox.appended))
        return hashlib.sha256(repr(kept).encode()).digest()

    @staticmethod
    def _wait_unless_mine(step: Step) -> None:
        if step.flow != "E2":
            pytest.skip(f"{PENDING} UC-09 flow {step.flow} waits for {_WAITS}")

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-09 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)


open_world = AgreementWorld.open
__all__ = ["AgreementWorld", "open_world"]
