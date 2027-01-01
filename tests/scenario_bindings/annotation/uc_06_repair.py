"""The steps of UC-06's flow E5: sequences with a failed photo stay out until repaired.

Media's world, with an imported and backed-up card, lies beside Annotation's partition (the same
cross of modules as tests/support/media_beside.py). The repairs go through Media's operations, and
after each one the facts that the partition reads take the state of the media from Media's file, as
the views would give them (D-1038, D-1057). Every station, card and figure is invented (D-1082).
"""

import datetime as dt
import uuid
from contextlib import ExitStack
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Final

from pacha.annotation.domain import MediumFacts, SequenceFacts
from pacha.media import media_rows
from pacha.media.tables import MediaRow
from pacha.shared_kernel.enumerations import FileState, LostMediumSequenceDecision
from pacha.shared_kernel.identifiers import CameraId, CardId, SequenceId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.support.annotation import station_scope
from tests.support.media_beside import MediaBeside
from tests.support.media_world import burst, local
from tests.support.partition_data import SURVEY, deployment, station

if TYPE_CHECKING:
    from tests.scenario_bindings.annotation.uc_06 import PartitionScenario

_CARD: Final = "KUY04_R2"
_STATION: Final = "KUY04"
# The first two sequences hold one photo, and the third holds three, by gaps of an hour and five
# seconds (D-260).
_GAPS: Final = [3600, 3600, 5, 5]
_FAILED: Final = ("IMG_0001.JPG", "IMG_0002.JPG", "IMG_0003.JPG")
_NO_COPY: Final = "IMG_0003.JPG"


class RepairSteps:
    """Performs the steps of E5 over the scenario's world and a world of Media beside it."""

    def __init__(self, scenario: "PartitionScenario", folder: Path, stack: ExitStack) -> None:
        """Keep the scenario whose partition reads the repaired media.

        Args:
            scenario: The scenario of the use case.
            folder: The scenario's folder, which holds Media's computer too.
            stack: Closes Media's world at the scenario's end.
        """
        self._scenario = scenario
        self._folder = folder
        self._stack = stack
        self._beside: MediaBeside | None = None
        self._sequences: tuple[SequenceId, ...] = ()

    @property
    def beside(self) -> MediaBeside:
        """Media's world, once the first step built it."""
        assert self._beside is not None
        return self._beside

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Carry out one step of E5; a Then step that does not hold raises.

        Args:
            keyword: The kind of step.
            step: The step.

        Returns:
            True, since this flow binds every one of its steps.
        """
        text = step.text
        if keyword is Keyword.GIVEN:
            # The background's steps arrange nothing that this flow reads.
            if text.startswith("three sequences of card"):
                self._import_with_failed_photos()
        elif keyword is Keyword.THEN and text.startswith("PACHA lists the three sequences"):
            assert self._listed() == set(self._sequences)
            assert not self._proposed() & set(self._sequences)
        elif keyword is Keyword.THEN:
            assert self._proposed() >= set(self._sequences)
        elif text.startswith("Alma asks for batches"):
            self._ask_for_batches()
        elif text.startswith("Alma has two of them repaired"):
            self._restore()
        elif text.startswith("Alma marks lost"):
            self._mark_lost()
        else:
            # mark_medium_lost took her decision to annotate from the other two photos, so the
            # step that states it acts no further.
            assert self._listed() == set()
        return True

    def _import_with_failed_photos(self) -> None:
        files = burst(local(2025, 11, 2, 10, 0), _GAPS)
        self._beside = MediaBeside.open(
            self._scenario.world, self._folder, self._stack, files=files
        )
        self.beside.scene.back_up()
        # The third photo has no copy left anywhere, the backup's included.
        self.beside.scene.damage_copy(_NO_COPY)
        self.beside.media.shell.later()
        media = self.beside.media
        failed = [str(self.beside.medium_of(name)) for name in _FAILED]
        with media.own.bound():
            unreadable = FileState.UNREADABLE.value
            MediaRow.update(file_state=unreadable).where(MediaRow.id.in_(failed)).execute()
        self._sequences = tuple(
            dict.fromkeys(
                self.beside.sequence_of(PurePosixPath(name).name) for name in sorted(files)
            )
        )
        media.queries.partition = set(self._sequences)
        # The station's other card has sound photos, so that a partition has batches to make.
        self._scenario.card("KUY04_R1", _STATION, 12, per_day=12)
        self._read_media()

    def _read_media(self) -> None:
        with self.beside.media.own.bound():
            grouped = media_rows.media_of_sequences(set(self._sequences))
        reads = self._scenario.world.reads
        for number, sequence in enumerate(self._sequences):
            reads.facts[sequence] = SequenceFacts(
                sequence=sequence,
                survey=SURVEY,
                station=station(_STATION),
                station_code=_STATION,
                deployment=deployment(f"{_STATION}B"),
                camera=CameraId(uuid.uuid5(uuid.NAMESPACE_URL, _CARD)),
                card=_CARD,
                card_id=CardId(uuid.uuid5(uuid.NAMESPACE_URL, _CARD)),
                captured_at=dt.datetime(2026, 1, 1, 10, number, tzinfo=dt.UTC),
                media=tuple(MediumFacts(each.state, is_night=False) for each in grouped[sequence]),
                withdrawn=False,
                confidence=None,
            )
        reads.by_station.setdefault(station(_STATION), set()).update(self._sequences)
        reads.by_deployment.setdefault(deployment(f"{_STATION}B"), set()).update(self._sequences)

    def _ask_for_batches(self) -> None:
        self._scenario.scope = station_scope(station(_STATION))
        self._scenario.ask_for_batches()

    def _listed(self) -> set[SequenceId]:
        listed = self.beside.media.service.list_unverified_sequences(
            self.beside.media.coordinator, self._scenario.request()
        )
        return {each.sequence for each in listed}

    def _proposed(self) -> set[SequenceId]:
        proposal = self._scenario.proposal
        return {sequence for batch in proposal.batches for sequence in batch.sequences}

    def _restore(self) -> None:
        self.beside.restore()
        self._read_media()

    def _mark_lost(self) -> None:
        self.beside.media.service.mark_medium_lost(
            self.beside.media.coordinator,
            self.beside.medium_of(_NO_COPY),
            "no copy is left anywhere",
            LostMediumSequenceDecision.ANNOTATE_FROM_REMAINING_MEDIA,
        )
        self.beside.carry()
        self._read_media()
        self._scenario.ask_for_batches()
