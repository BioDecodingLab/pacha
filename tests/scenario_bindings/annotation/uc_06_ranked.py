"""The steps of V3 of UC-06: a released prioritised set, cut into batches in rank order.

An expert releases the set through the command of UC-20, so Annotation keeps each rank as it
does on a computer. The expert ranks the sequences against the camera's order, so that a cut by
rank differs from a cut by card or by time.
"""

import re
import uuid
from typing import TYPE_CHECKING, Final

from pacha.shared_kernel.enumerations import BatchKind, Role
from pacha.shared_kernel.identifiers import ModelId, PersonId, PrioritisedSetId, SequenceId
from tests.acceptance.steps.scenario import Keyword, Step
from tests.scenario_bindings.annotation.uc_06_shared import land_written, run_step
from tests.support.annotation_founding import founding_record
from tests.support.partition_data import deployment, request_of

if TYPE_CHECKING:
    from collections.abc import Callable

    from tests.scenario_bindings.annotation.uc_06 import PartitionScenario

_SIZE: Final = 100


class RankedSteps:
    """Performs the steps of V3 over the world of one scenario."""

    def __init__(self, scenario: "PartitionScenario") -> None:
        """Keep the scenario whose world the steps arrange.

        Args:
            scenario: The coordinator's session of partitioning.
        """
        self._s = scenario
        self._ranked: list[SequenceId] = []
        self._steps: list[tuple[Keyword, re.Pattern[str], Callable[[re.Match[str]], None]]] = [
            (keyword, re.compile(pattern), method)
            for keyword, pattern, method in (
                (Keyword.GIVEN, r"the experts released a prioritised set of 500 .*", self._release),
                (Keyword.WHEN, r"Alma asks for a partition of the set into .*", self._ask),
                (Keyword.WHEN, r"Alma accepts the partition", self._accept),
                (Keyword.THEN, r"PACHA locks the whole set for Alma", self._whole_set),
                (
                    Keyword.THEN,
                    r"the first batch holds the sequences ranked 1 to 100.*",
                    self._first,
                ),
                (Keyword.THEN, r"the fifth batch holds those ranked 401 to 500.*", self._fifth),
                (Keyword.THEN, r"PACHA recommends the first batch to the .*", self._recommended),
            )
        ]

    def run(self, keyword: Keyword, step: Step) -> bool:
        """Perform a step of V3, if it is one of them.

        Args:
            keyword: Whether the step arranges, acts or reads.
            step: The step.

        Returns:
            True when this class performed it, False for a step of the background.
        """
        return run_step(self._steps, keyword, step)

    # --- Given

    def _release(self, found: re.Match[str]) -> None:
        del found
        world = self._s.world
        world.arrive(founding_record(world.clock))
        made = self._s.card("KUY01_R1", "KUY01", 500, per_day=20)
        world.reads.codes[deployment("KUY01A")] = "KUY01A"
        self._ranked = [*made[1::2], *made[0::2]]
        self.release(self._ranked)

    def release(self, ranked: list[SequenceId]) -> None:
        """Let an expert release a set of sequences, best first (UC-20 main.3).

        Args:
            ranked: The sequences in the order of their ranks.
        """
        world = self._s.world
        expert = PersonId(uuid.uuid4())
        world.people.give(expert, Role.EXPERT)
        world.service.release_prioritised_set(expert, ranked, ModelId(uuid.uuid4()))
        # Only the set's own record lands, so another coordinator's waiting lock stays waiting.
        world.arrive(*world.outbox.appended[-1])
        ((identifier,),) = world.rows("SELECT id FROM prioritised_set")
        self._s.set_id = PrioritisedSetId(uuid.UUID(str(identifier)))
        world.reads.by_set[self._s.set_id] = set(ranked)

    # --- When

    def _ask(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        s.scope = s.set_scope(s.set_id)
        service = s.world.service
        service.get_last_batch_size(s.alma, BatchKind.ANNOTATION)
        service.list_askable_fields(s.alma, s.scope)
        service.list_scope_locks(s.alma, s.scope)
        s.lock = s.new_lock()
        service.lock_partition(s.alma, s.lock, s.scope)
        s.proposal = service.get_partition_proposal(
            s.alma, s.lock, request_of(s.scope, s.species(), size=_SIZE)
        )

    def _accept(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        s.world.service.accept_partition(s.alma, s.lock, list(s.proposal.batches), _SIZE)
        land_written(self._s.world)

    # --- Then

    def _whole_set(self, found: re.Match[str]) -> None:
        del found
        s = self._s
        (conflict,) = s.world.service.list_scope_locks(s.bruna, s.scope)
        assert conflict.holder == s.alma
        assert conflict.asked_for == s.scope

    def _first(self, found: re.Match[str]) -> None:
        del found
        first = self._s.proposal.batches[0]
        assert set(first.sequences) == set(self._ranked[:100])
        assert first.priority == 1

    def _fifth(self, found: re.Match[str]) -> None:
        del found
        batches = self._s.proposal.batches
        assert len(batches) == 5
        assert set(batches[4].sequences) == set(self._ranked[400:])
        assert batches[4].priority == 401

    def _recommended(self, found: re.Match[str]) -> None:
        # An annotator who joins after the partition is recommended the batch of the best ranks.
        del found
        s = self._s
        world = s.world
        annotator = PersonId(uuid.uuid4())
        world.people.give(annotator, Role.ANNOTATOR)
        start = world.service.get_what_to_start(annotator)
        assert start.batches_on_offer == 5
        ((best,),) = world.rows(
            "SELECT m.batch FROM batch_membership m WHERE m.sequence = ?", str(self._ranked[0])
        )
        assert str(start.recommended) == str(best)
        kept = world.rows("SELECT priority FROM annotation_batch ORDER BY priority")
        assert [priority for (priority,) in kept] == [1, 101, 201, 301, 401]
