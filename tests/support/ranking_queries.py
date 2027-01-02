"""The contract bindings of the four queries that an expert reads while she prioritises (UC-20).

The world is an expert, three sequences of a scope (two unannotated, one Final), the stored results
of the current species model for the two, a batch that holds two other sequences and a set that the
expert released. The fakes stand in for the Media and Models views (C12 of D-1066); a binding reads
each result against the rows and fakes it arranged (tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Every contract binding keeps the protocol's docstrings.

import datetime as dt
import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Self

from pacha.shared_kernel.dtos import ExclusionCount, PrioritisationScope, RankedSequence
from pacha.shared_kernel.enumerations import RankingExclusionReason, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import DeploymentId, ModelId, PersonId, SequenceId
from pacha.shared_kernel.model_results import DEFAULT_DETECTION_THRESHOLD
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.annotation_models import a_model
from tests.support.answers import insert_row
from tests.support.take import Scene

RELEASED: Final = dt.datetime(2030, 1, 8, 10, 0, tzinfo=dt.UTC)
"""The instant at which the expert released her set."""


@dataclass
class RankingScene:  # pylint: disable=too-many-instance-attributes  # One scene of the use case.
    """An expert, a scope of three sequences and what the models stored for them.

    Attributes:
        world: The wired module.
        scene: The scene that made the people and the batch.
        expert: The expert who ranks.
        first: The first unannotated sequence, which the model ranks first.
        second: The second unannotated sequence.
        final: The sequence whose only field is Final.
        model: The current species model.
        scope: The scope of the ranking.
        batch_sequences: The two sequences of the open annotation batch.
    """

    world: PartitionWorld
    scene: Scene
    expert: PersonId
    first: SequenceId
    second: SequenceId
    final: SequenceId
    model: ModelId
    scope: PrioritisationScope
    batch_sequences: tuple[SequenceId, ...]
    set_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    @classmethod
    def open(  # pylint: disable=too-many-locals  # One scene of the use case.
        cls, world: PartitionWorld
    ) -> Self:
        """Arrange the scope, the models' results, the batch and the released set.

        Args:
            world: A fresh world.

        Returns:
            The scene.
        """
        scene = Scene(world)
        expert = scene.person("expert", Role.EXPERT)
        world.people.names[expert] = "Selma"
        first, second, final = (SequenceId(uuid.uuid4()) for _ in range(3))
        offer = scene.annotation_batch(sequences=2)
        world.arrive(*scene.written())
        scope = PrioritisationScope(
            survey=None,
            stations=frozenset(),
            deployments=frozenset({DeploymentId(uuid.uuid4())}),
            period=None,
        )
        world.reads.prioritised[scope] = frozenset({first, second, final})
        field_id = offer.fields[0]
        for sequence, state in ((first, "Unannotated"), (second, "Unannotated"), (final, "Final")):
            insert_row(world, sequence, field_id, None, state=state)
        model = ModelId(uuid.uuid4())
        full, short = a_model(model, "Andean species 1", untested=True)
        world.models.current = full
        world.models.summaries[model] = short
        for rank, sequence in enumerate((first, second), start=1):
            world.models.results[sequence] = RankedSequence(
                sequence=sequence,
                rank=rank,
                confidence=0.9 - rank / 10,
                disagrees_with_comparison_model=False,
                proposals=(),
            )
        made = cls(world, scene, expert, first, second, final, model, scope, offer.sequences)
        made.release_a_set()
        return made

    def release_a_set(self) -> None:
        """Keep the set that the expert released, which holds the first sequence and one more."""
        sequences = [str(self.first), str(uuid.uuid4())]
        with self.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO prioritised_set (id, released_at, size, sequences, ranked_by,"
                " released_by) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    self.set_id,
                    RELEASED.isoformat(timespec="microseconds"),
                    len(sequences),
                    json.dumps(sequences),
                    str(self.model),
                    str(self.expert),
                ),
            )


@dataclass
class RankingQueryBinding:
    """The contract binding of the four ranking queries.

    Attributes:
        operation: The query under test.
        ranking: The expert's scene.
    """

    operation: str
    ranking: RankingScene

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for one query.

        Args:
            operation: The query's name.

        Returns:
            The binding's open_world.
        """

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                yield cls(operation, RankingScene.open(world))

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.ranking.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the state that the clause needs, and give the call.

        Args:
            clause: The clause: X1 sets no current model, X2 empties the scope and X3 takes the
                stored result of one sequence away.

        Returns:
            The service and the query's arguments.
        """
        ranking = self.ranking
        if clause.identifier == "X1":
            self.world.models.current = None
        elif clause.identifier == "X2":
            self.world.reads.prioritised[ranking.scope] = frozenset()
        elif clause.identifier == "X3":
            del self.world.models.results[ranking.second]
        self.world.media.left_out = {
            RankingExclusionReason.WITHDRAWN_FROM_ANNOTATION: {ranking.first, ranking.second},
            RankingExclusionReason.EVERY_MEDIUM_ERASED: set(),
        }
        arguments: dict[str, dict[str, object]] = {
            "get_sequence_ranking": {
                "expert": ranking.expert,
                "scope": ranking.scope,
                "size": 1,
                "criterion": None,
                "with_proposals_only": False,
            },
            "list_excluded_sequence_counts": {"expert": ranking.expert, "scope": ranking.scope},
            "list_held_sequences": {
                "expert": ranking.expert,
                "sequences": {ranking.first, ranking.final, *ranking.batch_sequences},
            },
            "get_latest_prioritised_set": {"expert": ranking.expert},
        }
        return Call(self.world.service, arguments[self.operation])

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        if precondition.param == "expert":
            return call.arguments["expert"] in self.world.people.readings
        if precondition.param == "size":
            return int(str(call.arguments["size"])) >= 1
        if precondition.identifier == "P2" and self.operation == "get_latest_prioritised_set":
            return bool(self.world.rows("SELECT 1 FROM prioritised_set"))
        return True

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against what the arrangement made.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result says what the world holds.
        """
        del clause, call
        ranking = self.ranking
        checks: dict[str, Callable[[object], bool]] = {
            "get_sequence_ranking": lambda r: (
                [each.sequence for each in getattr(r, "ranked", ())]
                == [ranking.first, ranking.second]
                and getattr(r, "proposed_set", None) == (ranking.first,)
                and getattr(getattr(r, "model", None), "untested", None) is True
                and getattr(r, "comparison_model", 0) is None
                and getattr(r, "detection_threshold", None) == DEFAULT_DETECTION_THRESHOLD
            ),
            "list_excluded_sequence_counts": lambda r: (
                r
                == [
                    ExclusionCount(reason=RankingExclusionReason.WITHDRAWN_FROM_ANNOTATION, count=2)
                ]
            ),
            "list_held_sequences": lambda r: (
                isinstance(r, list)
                and {each.sequence for each in r} == {ranking.first, *ranking.batch_sequences}
            ),
            "get_latest_prioritised_set": lambda r: (
                getattr(r, "count", None) == 2
                and getattr(r, "released_by", None) == "Selma"
                and getattr(r, "released_on", None) == RELEASED.date()
                and str(getattr(r, "set", "")) == ranking.set_id
            ),
        }
        return checks[self.operation](result)

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(str(len(self.world.outbox.appended)).encode())
        return digest.digest()
