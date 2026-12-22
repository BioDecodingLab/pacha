"""The scenario binding of UC-20, Prioritise sequences for annotation.

E6 runs: the expert asks for a ranking of a station, the media view leaves six sequences out and
counts them by reason, and the ranking takes the sequences back as a repair and a restore make
them rankable. E3 asks Models and datasets how many sequences lack a stored result and asks the
ranking for the sequences with proposals, so its world holds a second module, the Models and
datasets of the same computer, beside the fakes. The world plays Media and Models and datasets
through the fakes behind their ports (C12 of D-1066). The views themselves are read in
test_ranking_views.py.

The other flows report pending, each with what it waits for:

- main, V1 and E4 wait for ``set_current_model`` of Models and datasets, a skeleton, which their
  steps call to make a model current, and for task #666, which stores the probability that a run
  gave each sequence, so ``ModelsView.ranking_scores`` answers no sequence of a real file.
- V2, E1, E2, E5, E7 and E8 have no world yet.
"""

import hashlib
import json
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, NoReturn

import pytest

from pacha.annotation.errors import SequencesLackResults
from pacha.models.ports import SequenceFacts
from pacha.shared_kernel.dtos import (
    ExclusionCount,
    PrioritisationScope,
    ProposalView,
    RankedSequence,
    SequencesWithoutResult,
)
from pacha.shared_kernel.enumerations import RankingExclusionReason, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import (
    CardId,
    DeploymentId,
    InferenceRunId,
    ModelId,
    PersonId,
    SequenceId,
)
from tests.acceptance.steps.scenario import PENDING, Step
from tests.support.annotation import PartitionWorld
from tests.support.annotation_models import a_model
from tests.support.answers import insert_row
from tests.support.models import ModelsWorld
from tests.support.result_scene import NOBODY
from tests.support.take import Scene

_WAITING: Final = {
    "main": "set_current_model of Models and datasets, a skeleton, and task #666",
    "V1": "set_current_model of Models and datasets, a skeleton, and task #666",
    "E4": "set_current_model of Models and datasets, a skeleton, and task #666",
}
_NOT_WRITTEN: Final = "its world is not written"
_ORDINARY: Final = 4
"""The sequences of the station that nothing leaves out."""
_UNVERIFIED: Final = RankingExclusionReason.MEDIUM_UNVERIFIED_OR_UNREADABLE
_WITHDRAWN: Final = RankingExclusionReason.WITHDRAWN_FROM_ANNOTATION
_BIN: Final = RankingExclusionReason.EVERY_MEDIUM_IN_PAPELERA
_AWAITING: Final = 210
"""The sequences of the card whose run still classifies it, which hold no stored result."""
_FOUND_NOTHING: Final = 40
"""The sequences of the older card in which the detector found no box, which hold a result."""
_WRITTEN_FLOWS: Final = frozenset({"E3", "E6"})
_NEW_CARD: Final = CardId(uuid.UUID(int=910))
_OLD_CARD: Final = CardId(uuid.UUID(int=911))
_RUNNING: Final = InferenceRunId(uuid.UUID(int=920))
_FINISHED: Final = InferenceRunId(uuid.UUID(int=921))
_COUNTS: Final = re.compile(
    r"PACHA counts them by reason: (?P<unverified>\d+) unverified, (?P<withdrawn>\d+) withdrawn"
    r" and (?P<bin>\d+) in the bin"
)


@dataclass
class PrioritiseWorld:  # pylint: disable=too-many-instance-attributes  # One scene of E6 and E3.
    """A world with an expert, a station whose sequences carry the current model's results.

    Attributes:
        world: The wired module, with the fakes of Media and of Models and datasets.
        stack: What closes the Models and datasets of E3 with the world.
        folder: The folder of the world, which holds a folder for the Models and datasets of E3.
        expert: The expert who asks for the ranking.
        scope: The station that she asks about.
        left_out: The sequences that Media leaves out now, by the reason.
        made: The sequences that each reason ever left out.
        ordinary: The sequences that nothing leaves out.
        ranked: The sequences that the last ranking holds.
        counts: The counts by reason that the last asking returned.
        models: The Models and datasets of the same computer, once E3 needs it.
        awaiting: The sequences of the card that a run still classifies, with no stored result.
        found_nothing: The sequences of the older card in which the detector drew no box.
    """

    world: PartitionWorld
    stack: ExitStack
    folder: Path
    expert: PersonId = field(init=False)
    scope: PrioritisationScope = field(init=False)
    left_out: dict[RankingExclusionReason, list[SequenceId]] = field(default_factory=dict)
    made: dict[RankingExclusionReason, list[SequenceId]] = field(default_factory=dict)
    ordinary: list[SequenceId] = field(default_factory=list)
    ranked: set[SequenceId] = field(default_factory=set)
    counts: list[ExclusionCount] = field(default_factory=list)
    models: ModelsWorld | None = None
    awaiting: list[SequenceId] = field(default_factory=list)
    found_nothing: list[SequenceId] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Make the expert and the station, and let the current model store a result for each."""
        scene = Scene(self.world)
        self.expert = scene.person("Greta", Role.EXPERT)
        self.scope = PrioritisationScope(
            survey=None,
            stations=frozenset(),
            deployments=frozenset({DeploymentId(uuid.uuid4())}),
            period=None,
        )
        model = ModelId(uuid.uuid4())
        full, short = a_model(model, "Andean species 1")
        self.world.models.current = full
        self.world.models.summaries[model] = short
        self.ordinary = self._sequences(_ORDINARY)

    def _sequences(
        self, count: int, *, stored: bool = True, proposals: tuple[ProposalView, ...] = ()
    ) -> list[SequenceId]:
        # Each sequence is unannotated, and the current model stored its result unless a run
        # still classifies the sequence's card (D-868, D-833).
        made = [SequenceId(uuid.uuid4()) for _ in range(count)]
        observation_field = Scene(self.world).annotation_batch(sequences=1).fields[0]
        for sequence in made:
            insert_row(self.world, sequence, observation_field, None, state="Unannotated")
            if stored:
                rank = len(self.world.models.results) + 1
                self.world.models.results[sequence] = RankedSequence(
                    sequence=sequence,
                    rank=rank,
                    confidence=0.9 - rank / 100,
                    disagrees_with_comparison_model=False,
                    proposals=proposals,
                )
        covered = self.world.reads.prioritised.get(self.scope, frozenset())
        self.world.reads.prioritised[self.scope] = covered | frozenset(made)
        return made

    def _models_side(self) -> ModelsWorld:
        """Open the Models and datasets of the same computer, with a current detector."""
        if self.models is None:
            self.models = self.stack.enter_context(ModelsWorld.open(self.folder / "models"))
            self.models.choose_current(self.models.detector())
        return self.models

    def _classify(self) -> None:
        """Write the run that still classifies the new card, which covers nothing yet."""
        self._models_side().write(
            "inference_run",
            id=str(_RUNNING),
            state="Running",
            cards=json.dumps([str(_NEW_CARD)]),
            covered_sequences=json.dumps([]),
        )

    def _await_results(self) -> None:
        self.awaiting = self._sequences(_AWAITING, stored=False)

    def _find_nothing(self) -> None:
        # The fake of the models view keeps a sequence in a ranking over proposals alone only when
        # its result holds a proposal, so each of the sequences holds one (UC-20 E3.2).
        model = self.world.models.current
        assert model is not None
        proposal = ProposalView(
            model=model.model,
            value="animal",
            probability=0.4,
            detection_threshold=0.2,
            untested=False,
        )
        self.found_nothing = self._sequences(_FOUND_NOTHING, proposals=(proposal,))

    def _count_what_lacks_a_result(self) -> None:
        """Tell Models and datasets which sequences exist and which run covered them, then ask."""
        models = self._models_side()
        (deployment,) = self.scope.deployments
        covered = [*self.ordinary, *self.found_nothing]
        models.sequence_views.sequences = [
            SequenceFacts(sequence, deployment, _NEW_CARD) for sequence in self.awaiting
        ] + [SequenceFacts(sequence, deployment, _OLD_CARD) for sequence in covered]
        models.write(
            "inference_run",
            id=str(_FINISHED),
            state="Finished",
            uses_usual_settings=1,
            cards=json.dumps([str(_OLD_CARD)]),
            covered_sequences=json.dumps([str(sequence) for sequence in covered]),
        )
        (detector,) = models.rows("SELECT id FROM detector")
        models.write(
            "model_use", id="use-1", role="current", inference_run=str(_FINISHED), model=detector[0]
        )
        self._lacking()

    def _lacking(self) -> SequencesWithoutResult:
        """Ask Models and datasets which sequences of the scope lack a stored result."""
        return self._models_side().service.get_sequences_without_result(self.expert, NOBODY)

    def _nadia(self) -> None:
        Scene(self.world).person("Nadia", Role.COORDINATOR)

    def _leave_out(self, reason: RankingExclusionReason, count: int) -> None:
        self.made[reason] = self.left_out[reason] = self._sequences(count)
        self._tell_media()

    def _tell_media(self) -> None:
        """Tell the fake media view what it leaves out and counts, as Media's own file would."""
        out = {each for each_reason in self.left_out.values() for each in each_reason}
        self.world.media.unrankable = out
        self.world.media.left_out = {
            reason: set(each) for reason, each in self.left_out.items() if each
        }

    def given(self, step: Step) -> None:
        """Build the state that a Given step states.

        Args:
            step: The step to arrange.
        """
        self._pending_unless_written(step)
        text = step.text
        arranged: dict[str, Callable[[], None]] = {
            '"Nadia" is a coordinator': self._nadia,
            'three sequences of the card "ST09_R1" have a photo whose check failed on import': (
                lambda: self._leave_out(_UNVERIFIED, 3)
            ),
            'one sequence of "ST09" was withdrawn from annotation after its only photo was lost': (
                lambda: self._leave_out(_WITHDRAWN, 1)
            ),
            'two sequences of "ST09" hold only photos that "Nadia" sent to the bin': (
                lambda: self._leave_out(_BIN, 2)
            ),
            (
                'the run that PACHA started after the import of the card "ST09_R3" is still '
                "classifying it"
            ): self._classify,
            (
                'the 210 sequences of "ST09_R3" carry no stored result of "PACHA-Valle v3" yet, '
                "and no batch holds them"
            ): self._await_results,
            (
                'in 40 sequences of the card "ST09_R2" the detector "MegaDetector v6" found '
                "nothing at 0.2"
            ): self._find_nothing,
        }
        if text in arranged:
            arranged[text]()
        else:
            self._unknown(step)

    def when(self, step: Step) -> None:
        """Carry out the act that a When step states, through the service layer.

        Args:
            step: The step to perform.
        """
        self._pending_unless_written(step)
        text = step.text
        if text == 'the expert "Greta" asks for a set from the station "ST09"':
            self.counts = self.world.service.list_excluded_sequence_counts(self.expert, self.scope)
        elif text == '"Nadia" has the three repaired through Import media':
            # The repair imports the photos again, so Media no longer leaves them out.
            self.left_out[_UNVERIFIED] = []
            self._tell_media()
        elif text == '"Nadia" restores the photos of the two sequences from the bin':
            self.left_out[_BIN] = []
            self._tell_media()
        elif text == '"Greta" asks for the next ranking':
            self.ranked = self._ranking()
        elif text == 'the expert "Greta" asks for a set from "Monitoring 2025"':
            self._count_what_lacks_a_result()
        elif text == '"Greta" asks for the ranking over the sequences with proposals':
            self.ranked = self._ranking(proposals_only=True)
        else:
            self._unknown(step)

    def then(self, step: Step) -> bool:
        """Tell whether what a Then step states holds, reading the state through rows only.

        Args:
            step: The step to read.

        Returns:
            True when it holds.
        """
        self._pending_unless_written(step)
        text = step.text
        if text == "PACHA leaves the six sequences out of the ranking":
            counts = self.world.service.list_excluded_sequence_counts(self.expert, self.scope)
            return sum(each.count for each in counts) == 6 and not (
                self._ranking() & {each for group in self.left_out.values() for each in group}
            )
        if (shown := _COUNTS.fullmatch(text)) is not None:
            counted = {
                each.reason: each.count
                for each in self.world.service.list_excluded_sequence_counts(
                    self.expert, self.scope
                )
            }
            return counted == {
                _UNVERIFIED: int(shown["unverified"]),
                _WITHDRAWN: int(shown["withdrawn"]),
                _BIN: int(shown["bin"]),
            }
        if text == "the three repaired sequences enter the ranking":
            return set(self.made[_UNVERIFIED]).issubset(self._ranking())
        if text == "the two sequences in the bin stay out of it":
            return not set(self.made[_BIN]) & self._ranking()
        if text == "the two restored sequences enter the ranking":
            return set(self.made[_BIN]).issubset(self._ranking())
        return self._then_e3(step)

    def _then_e3(self, step: Step) -> bool:
        """Tell whether what a Then step of E3 states holds."""
        held: dict[str, Callable[[], bool]] = {
            (
                "PACHA says that 210 sequences carry no stored result and names their deployment, "
                'at the station "ST09", and the card "ST09_R3"'
            ): self._says_what_lacks_a_result,
            'PACHA does not count the 40 sequences of "ST09_R2" among them': (
                self._counts_no_found_nothing
            ),
            'PACHA shows that ranking without the 210 sequences of "ST09_R3"': (
                self._ranks_without_the_awaiting
            ),
            'PACHA ranks the 40 sequences of "ST09_R2" with the others': (
                lambda: set(self.found_nothing) <= self._ranking(proposals_only=True)
            ),
        }
        if step.text not in held:
            return self._unknown(step)
        return held[step.text]()

    def _ranks_without_the_awaiting(self) -> bool:
        """Read that the ranking over proposals holds sequences, and none of the awaiting ones."""
        ranked = self._ranking(proposals_only=True)
        return bool(ranked) and not set(self.awaiting) & ranked

    def _counts_no_found_nothing(self) -> bool:
        """Read that the count leaves out the sequences in which the detector drew no box."""
        found = self._lacking()
        return _OLD_CARD not in found.cards and found.count == _AWAITING

    def _says_what_lacks_a_result(self) -> bool:
        """Read that Models names the new card and its deployment, and that the ranking refuses."""
        found = self._lacking()
        (deployment,) = self.scope.deployments
        with pytest.raises(SequencesLackResults, match=f"{_AWAITING} of"):
            self._ranking()
        return (
            found.count == _AWAITING
            and found.cards == frozenset({_NEW_CARD})
            and found.deployments == frozenset({deployment})
            and not found.batches
        )

    def _ranking(self, *, proposals_only: bool = False) -> set[SequenceId]:
        result = self.world.service.get_sequence_ranking(
            self.expert, self.scope, 100, None, with_proposals_only=proposals_only
        )
        return {each.sequence for each in result.ranked}

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        kept = (database_digest(self.world.own.connection), len(self.world.outbox.appended))
        return hashlib.sha256(repr(kept).encode()).digest()

    def _pending_unless_written(self, step: Step) -> None:
        if step.flow in _WAITING:
            pytest.skip(f"{PENDING} UC-20 flow {step.flow} waits for {_WAITING[step.flow]}")
        if step.flow not in _WRITTEN_FLOWS:
            pytest.skip(f"{PENDING} UC-20 flow {step.flow}: {_NOT_WRITTEN}")

    def _unknown(self, step: Step) -> NoReturn:
        message = f"the binding of UC-20 has no {step.keyword.value} step «{step.text}»"
        raise AssertionError(message)


@contextmanager
def open_world(folder: Path) -> Iterator[PrioritiseWorld]:
    """Open the module of one invented computer in the folder."""
    with PartitionWorld.open(folder) as world, ExitStack() as stack:
        yield PrioritiseWorld(world, stack, folder)
