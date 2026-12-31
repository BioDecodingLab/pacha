"""The shared contract world of the eight offer and assignment queries of UC-01.

Each world holds an annotator, an expert, an annotation batch and a review batch on offer, cut by a
coordinator through the commands of UC-06. A query about an assignment finds the annotator's take
of the annotation batch, landed as counted. The exception X1 of the two lists gives the person an
unfinished assignment of the list's kind (tests/contracts/operations/contract.py).

The review list asks only for the batches whose media this computer holds. Its world keeps the
review batch's media here and adds a second review batch whose media lie elsewhere, so the result
clause reads the contract's helper heldHere (D-1120).
"""

import hashlib
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Self

from pacha.annotation.domain import ROOM_FLOOR_BYTES
from pacha.shared_kernel.dtos import (
    AssignmentSummary,
    BatchOffer,
    OfferCounts,
    ReviewBatchOffer,
    RoomCheck,
)
from pacha.shared_kernel.enumerations import (
    AssignmentKind,
    AssignmentState,
    BatchFilter,
    RecommendationCriterion,
    Role,
    TakeResult,
)
from pacha.shared_kernel.files import database_digest
from pacha.shared_kernel.identifiers import AssignmentId, PersonId
from tests.contracts.operations.contract import Call, Clause
from tests.support.annotation import PartitionWorld
from tests.support.offer_scene import MEDIA_BYTES, OfferScene
from tests.support.take import Offer, Scene

_TAKES: Final = frozenset(
    {"get_open_assignment", "get_take_result", "get_assignment", "list_open_assignments"}
)
"""The queries whose world holds the annotator's counted take of the annotation batch."""


@dataclass
class OfferBinding:  # pylint: disable=too-many-instance-attributes  # One world's parts.
    """The contract binding of one query of the offer.

    Attributes:
        operation: The query under test.
        scene: The world with its people.
        annotator: The annotator who asks.
        expert: The expert who asks for review batches.
        offer: The annotation batch on offer.
        review: The review batch on offer.
        taken: The annotator's assignment of the annotation batch, for the queries about one.
    """

    operation: str
    scene: OfferScene
    annotator: PersonId
    expert: PersonId
    offer: Offer
    review: Offer
    taken: AssignmentId | None = None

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
                scene = OfferScene(Scene(world))
                annotator = scene.scene.person("annotator", Role.ANNOTATOR)
                expert = scene.expert("expert")
                offer, review = scene.batch(), scene.review()
                if operation == "list_offered_review_batches":
                    world.media.local[review.batch] = MEDIA_BYTES
                    scene.review()
                yield cls(operation, scene, annotator, expert, offer, review)

        return open_world

    @property
    def world(self) -> PartitionWorld:
        """The wired module."""
        return self.scene.scene.world

    def arrange(self, clause: Clause) -> Call:
        """Arrange the clause, and give the call of the query.

        Args:
            clause: The clause; only X1 changes the state that every other clause shares.

        Returns:
            The service and the query's arguments.
        """
        if self.operation in _TAKES:
            self.scene.take(self.annotator, self.offer)
            (row,) = self.world.rows("SELECT id FROM batch_assignment")
            self.taken = AssignmentId(uuid.UUID(str(row[0])))
        if clause.identifier == "X1":
            mine = self.review if self.operation == "list_offered_review_batches" else self.offer
            self.scene.take(self._asker(), mine)
        return Call(self.world.service, self._arguments())

    def _asker(self) -> PersonId:
        return self.expert if self.operation == "list_offered_review_batches" else self.annotator

    def _arguments(self) -> dict[str, object]:
        arguments: dict[str, dict[str, object]] = {
            "list_offered_batches": {"annotator": self.annotator, "filter": BatchFilter.ALL},
            "list_offered_review_batches": {"expert": self.expert, "local_media_only": True},
            "get_offer_counts": {"annotator": self.annotator},
            "get_room_check": {"annotator": self.annotator, "batch": self.offer.batch},
            "get_open_assignment": {"holder": self.annotator, "kind": AssignmentKind.ANNOTATION},
            "get_take_result": {"holder": self.annotator, "batch": self.offer.batch},
            "get_assignment": {"holder": self.annotator, "assignment": self.taken},
            "list_open_assignments": {"member": self.annotator, "holder": self.annotator},
        }
        return arguments[self.operation]

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call.

        Returns:
            True when it holds in the arranged state.
        """
        arguments = call.arguments
        people = self.world.people.readings
        match precondition.param:
            case "annotator" | "expert" | "holder" | "member":
                return arguments[precondition.param] in people
            case "batch":
                return bool(
                    self.world.rows("SELECT 1 FROM batch WHERE id = ?", str(self.offer.batch))
                )
            case "assignment":
                return bool(
                    self.world.rows("SELECT 1 FROM assignment WHERE id = ?", str(self.taken))
                )
            case _:
                return self._complementary(arguments)

    def _complementary(self, arguments: Mapping[str, object]) -> bool:
        match self.operation:
            case "get_open_assignment":
                # P2: the kind is that of a batch.
                return arguments["kind"] in {AssignmentKind.ANNOTATION, AssignmentKind.REVIEW}
            case "get_take_result":
                # P3: her take of the batch is on this computer.
                return bool(
                    self.world.rows(
                        "SELECT 1 FROM batch_assignment b JOIN assignment a ON a.id = b.id"
                        " WHERE a.holder = ? AND b.batch = ?",
                        str(self.annotator),
                        str(self.offer.batch),
                    )
                )
            case _:
                # P3 of list_open_assignments: the member asks about her own assignments.
                return arguments["member"] == arguments["holder"]

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the query's result against what the arrangement made.

        Args:
            clause: The result clause R.
            call: The call that was made.
            result: What the query returned.

        Returns:
            True when the result says what the world holds.
        """
        del clause, call  # Every query has the one result clause R.
        checks: dict[str, Callable[[object], bool]] = {
            "list_offered_batches": self._offered,
            "list_offered_review_batches": self._offered_review,
            "get_offer_counts": lambda r: (
                r == OfferCounts(day=1, night=0, with_proposals=0, without_proposals=1)
            ),
            "get_room_check": lambda r: (
                r
                == RoomCheck(
                    media_size=MEDIA_BYTES,
                    free_above_floor=self.world.store.free - ROOM_FLOOR_BYTES,
                    disk_name=self.world.store.name,
                    disk_size=self.world.store.size,
                    free_room=self.world.store.free,
                )
            ),
            "get_open_assignment": self._summary,
            "get_take_result": lambda r: r is TakeResult.COUNTED,
            "get_assignment": self._summary,
            "list_open_assignments": lambda r: (
                isinstance(r, list) and len(r) == 1 and self._summary(r[0])
            ),
        }
        return checks[self.operation](result)

    def _offered(self, result: object) -> bool:
        if not isinstance(result, list) or len(result) != 1:
            return False
        (shown,) = result
        return (
            isinstance(shown, BatchOffer)
            and shown.batch == self.offer.batch
            and shown.sequences_left == len(self.offer.sequences)
            and shown.recommended_by is RecommendationCriterion.SHORTEST_TIME
            and not shown.carries_proposals
        )

    def _offered_review(self, result: object) -> bool:
        if not isinstance(result, list) or len(result) != 1:
            return False
        (shown,) = result
        return (
            isinstance(shown, ReviewBatchOffer)
            and shown.batch == self.review.batch
            and shown.fields_left == len(self.review.sequences)
            and shown.holders == frozenset()
        )

    def _summary(self, result: object) -> bool:
        return (
            isinstance(result, AssignmentSummary)
            and result.assignment == self.taken
            and result.batch == self.offer.batch
            and result.state is AssignmentState.ISSUED
            and result.kind is AssignmentKind.ANNOTATION
            and result.holder == self.annotator
            and result.sequence_count == len(self.offer.sequences)
            and result.sequences_left == len(self.offer.sequences)
            and result.media_size == MEDIA_BYTES
        )

    def snapshot(self) -> bytes:
        """Digest the module's file and what the world's fakes kept."""
        digest = hashlib.sha256(str(database_digest(self.world.own.connection)).encode())
        digest.update(
            f"{len(self.world.outbox.appended)}:{len(self.world.history.arrivals)}".encode()
        )
        return digest.digest()
