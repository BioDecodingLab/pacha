"""The world of the query that counts a scope's sequences at each evidence level (UC-21 E1).

The scene is the annotator's taken batch of tests/support/answers.py: its one sequence holds an
annotator's answer, which no rule has made Final and no expert reviewed. The contract binding
reads the counts back (tests/contracts/operations/contract.py).
"""

# pylint: disable=duplicate-code  # Related bindings share the shape that the contracts call.

import datetime as dt
import hashlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pacha.shared_kernel.dtos import AgreementScope, AnalysisFilters, EvidenceLevelCount
from pacha.shared_kernel.enumerations import EvidenceLevel, Role
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import PersonId, SurveyId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.answers import AnswerScene

INTERVAL = dt.timedelta(minutes=30)
"""The independence interval of the filters, which must be more than nothing (UC-21 E3)."""


def filters_of(
    survey: SurveyId, level: EvidenceLevel = EvidenceLevel.FINAL_FIELDS
) -> AnalysisFilters:
    """Give the filters of an analysis of one survey with no other narrowing.

    Args:
        survey: The survey.
        level: The evidence level of the analysis.

    Returns:
        The filters.
    """
    return AnalysisFilters(
        survey=survey,
        deployment_groups=frozenset(),
        cameras=frozenset(),
        period=None,
        taxa=frozenset(),
        observation_types=frozenset(),
        evidence_level=level,
        independence_interval=INTERVAL,
        sex=None,
        life_stage=None,
        individual=None,
        minimum_effort=0,
        cards=frozenset(),
        included_deployments=frozenset(),
    )


def scope_of(survey: SurveyId) -> AgreementScope:
    """Give the scope that the service asks Media for when the filters name one survey.

    Args:
        survey: The survey.

    Returns:
        The scope, with no deployment, batch, person or period.
    """
    return AgreementScope(
        surveys=frozenset({survey}),
        deployments=frozenset(),
        batches=frozenset(),
        people=frozenset(),
        period_start=None,
        period_end=None,
    )


@dataclass
class LevelBinding:
    """The contract binding of list_sequence_counts_by_level.

    Attributes:
        scene: The annotator's taken batch, with her answer recorded.
        expert: The expert who asks.
        survey: The survey of the filters.
    """

    scene: AnswerScene
    expert: PersonId
    survey: SurveyId

    @classmethod
    def opening(cls, operation: str) -> Callable[[Path], AbstractContextManager[Self]]:
        """Give the function that opens a fresh world for the query.

        Args:
            operation: The query's name, which this binding serves alone.

        Returns:
            The binding's open_world.
        """
        assert operation == "list_sequence_counts_by_level"

        @contextmanager
        def open_world(folder: Path) -> Iterator[Self]:
            with PartitionWorld.open(folder) as world:
                scene = AnswerScene.take(world)
                yield cls(
                    scene,
                    world.people.give(PersonId(uuid.uuid4()), Role.EXPERT),
                    SurveyId(uuid.uuid4()),
                )

        return open_world

    def arrange(self, clause: Clause) -> Call:
        """Let the annotator answer the sequence and let Media name it as the survey's.

        Args:
            clause: The clause; every clause shares the same state.

        Returns:
            The service and the query's arguments.
        """
        del clause
        scene = self.scene
        scene.record()
        scene.world.reads.agreed[scope_of(self.survey)] = frozenset({scene.sequence})
        return Call(
            scene.world.service, {"expert": self.expert, "filters": filters_of(self.survey)}
        )

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        if precondition.param == "expert":
            return self.expert in self.scene.world.people.readings
        filters = call.arguments["filters"]
        return isinstance(
            filters, AnalysisFilters
        ) and filters.independence_interval > dt.timedelta(0)

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the counts against what the arrangement made.

        Args:
            clause: The result clause.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when only the level of every human answer takes the sequence.
        """
        del clause, call
        return result == {
            EvidenceLevelCount(level=EvidenceLevel.FINAL_FIELDS, sequences=0),
            EvidenceLevelCount(level=EvidenceLevel.FINAL_FIELDS_AND_EXPERT_ANSWERS, sequences=0),
            EvidenceLevelCount(level=EvidenceLevel.EVERY_HUMAN_ANSWER, sequences=1),
            EvidenceLevelCount(level=EvidenceLevel.MODELS_ONLY, sequences=0),
        }

    def snapshot(self) -> bytes:
        """Digest the module's file and the records that the outbox received."""
        world = self.scene.world
        digest = hashlib.sha256(str(database_digest(world.own.connection)).encode())
        digest.update(str(len(world.outbox.appended)).encode())
        return digest.digest()
