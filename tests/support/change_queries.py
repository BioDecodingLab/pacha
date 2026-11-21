"""The shared contract world of the queries that report later changes to imported media (UC-14).

A card of four photos, 10, 50 and 10 seconds apart, makes two sequences at 30 seconds. Each
operation arranges what its result reads:

- a repeated import that adds one photo to the second sequence and one that opens a third;
- an answer on the first sequence and an open batch on the second;
- a move of the whole card to another deployment, whose station is protected;
- an archive of two cards at one station, imported once.

Each binding of tests/contract_bindings/media/ opens this world with its operation's name.
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.media.domain import Card
from pacha.media.tables import MediaRow
from pacha.shared_kernel.dtos import (
    ArchiveImportResult,
    ArchiveProposal,
    MediaMoveResult,
    MediaMoveWarning,
    TimeCorrectionResult,
)
from pacha.shared_kernel.enumerations import CopyProblem
from pacha.shared_kernel.identifiers import (
    BatchCode,
    BatchId,
    DeploymentId,
    MediaId,
    SequenceId,
    VisitId,
)
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_archive import SOURCE, arrange_archive, confirmation
from tests.support.media_world import (
    DEPLOYMENT,
    FIRST_PHOTO,
    RETRIEVAL,
    MediaWorld,
    burst,
    deployment_view,
    jpeg,
)

CARD: Final = "/cards/CAM03_R4"
LABEL: Final = "CAM03_R4"
TARGET: Final = DeploymentId(uuid.UUID(int=32))
TARGET_VISIT: Final = VisitId(uuid.UUID(int=52))
BATCH: Final = BatchId(uuid.UUID(int=61))
CODE: Final = BatchCode("B-0007")
ADDED: Final = "DCIM/100MEDIA/IMG_0005.JPG"
APART: Final = "DCIM/100MEDIA/IMG_0006.JPG"
FAILED: Final = "DCIM/100MEDIA/IMG_0002.JPG"


def four_photos() -> dict[str, bytes]:
    """Make the card's four photos: two sequences of two at 30 seconds."""
    return burst(FIRST_PHOTO, [10, 50, 10])


def six_photos() -> dict[str, bytes]:
    """Add a photo 10 seconds after the fourth, and one 20 minutes later, to the four."""
    return {
        **four_photos(),
        ADDED: jpeg(FIRST_PHOTO + dt.timedelta(seconds=80)),
        APART: jpeg(FIRST_PHOTO + dt.timedelta(minutes=20)),
    }


class ChangeQueryWorld:
    """The world of one query's contract test: the imported card and what changed it."""

    def __init__(self, world: MediaWorld, operation: str) -> None:
        """Keep the world and the operation whose clauses the world arranges.

        Args:
            world: The Media world of the test.
            operation: The operation's name in the catalog.
        """
        self.world = world
        self.operation = operation
        self.sequences: list[SequenceId] = []
        # A photo's bytes differ at each make, so the folder keeps one copy of each file and a
        # repeated import meets the same fingerprints (D-584).
        self.files = six_photos()

    def arrange(self, clause: Clause) -> Call:
        """Import the card and arrange the change that the operation reports, then call.

        Args:
            clause: The clause under test; every clause shares one state.

        Returns:
            The call of the operation.
        """
        del clause
        world = self.world
        if self.operation.startswith("get_archive"):
            arrange_archive(world)
            if self.operation == "get_archive_import_result":
                world.service.import_archive(world.coordinator, confirmation())
            return Call(world.service, {"coordinator": world.coordinator, "source": SOURCE})
        first = {path: self.files[path] for path in sorted(self.files)[:4]}
        world.source.add_card(CARD, first)
        world.import_card(CARD)
        # The coordinator acts after the import, so each later act carries a later time (MI19).
        world.shell.later()
        self.sequences = sorted(
            (SequenceId(uuid.UUID(row.id)) for row in world.sequences()), key=str
        )
        arrange = self._arrangements().get(self.operation)
        if arrange is not None:
            arrange()
        return Call(world.service, {"coordinator": world.coordinator, **self._arguments()})

    def _arrangements(self) -> dict[str, Callable[[], object]]:
        """Give the change that each operation's result reads."""
        return {
            "list_files_to_copy_again": self._copy_failed,
            "count_files_already_imported": self._copy_failed,
            "list_changed_sequences": self._import_again,
            "list_sequences_blocking_regroup": self._hold,
            "get_media_move_warning": self._hold,
            "get_media_move_result": self._move,
        }

    def _copy_failed(self) -> None:
        """Mark the second photo's copy unverified and add two files the import never copied."""
        world = self.world
        with world.own.bound():
            row = MediaRow.get(MediaRow.id == self._medium(FAILED))
            MediaRow.update(file_state="unverified").where(MediaRow.id == row.id).execute()
        world.source.add_card(CARD, self.files)

    def _import_again(self) -> None:
        """Import the card again with its two new photos, after an answer on the second sequence."""
        world = self.world
        second = self._sequence_of("DCIM/100MEDIA/IMG_0003.JPG")
        world.hold("Answer", second)
        world.change_views().authors[second] = frozenset({world.coordinator})
        world.source.add_card(CARD, self.files)
        world.import_card(CARD)

    def _hold(self) -> None:
        """Hold the first sequence by an answer and the second by an open batch."""
        world = self.world
        world.hold("Answer", self.sequences[0])
        world.hold("BatchMembership", self.sequences[1], batch=str(BATCH))
        world.change_views().codes[BATCH] = CODE

    def _move(self) -> None:
        """Move the whole card to another deployment, whose station is protected."""
        world = self.world
        world.reads.deployments[TARGET] = deployment_view().model_copy(update={"code": "CAM06"})
        world.reads.taking[TARGET, Card.id_of(LABEL)] = TARGET_VISIT
        world.change_views().protected.add(TARGET)
        world.service.move_media(world.coordinator, self._all_media(), TARGET)

    def _arguments(self) -> dict[str, object]:
        """Give the arguments of the operation, besides the coordinator."""
        card = Card.id_of(LABEL)
        by_operation: dict[str, dict[str, object]] = {
            "list_files_to_copy_again": {"card_folder": CARD},
            "count_files_already_imported": {"card_folder": CARD},
            "list_changed_sequences": {"card_label": CARD, "visit": RETRIEVAL},
            "get_media_move_warning": {"media": self._all_media(), "deployment": TARGET},
            "get_media_move_result": {"media": self._all_media(), "deployment": TARGET},
        }
        return by_operation.get(self.operation, {"card": card})

    def _medium(self, path: str) -> str:
        """Give the identifier of the medium of one file of the card."""
        rows = [row for row in self.world.card_media() if row.store_path.endswith(path)]
        return str(rows[0].id)

    def _sequence_of(self, path: str) -> SequenceId:
        """Give the sequence that holds one file of the card."""
        rows = [row for row in self.world.card_media() if row.store_path.endswith(path)]
        return SequenceId(uuid.UUID(rows[0].sequence))

    def _all_media(self) -> set[MediaId]:
        """Give every medium of the card."""
        return {MediaId(uuid.UUID(row.id)) for row in self.world.card_media()}

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read the preconditions: the coordinator, and the card or archive that the world made."""
        if precondition.identifier == "P1":
            return call.arguments["coordinator"] == self.world.coordinator
        if self.operation.startswith("get_archive"):
            return True
        return bool(self.world.cards())

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Check the result against what the arranged change gives."""
        del clause, call
        checks: dict[str, Callable[[], bool]] = {
            "list_files_to_copy_again": lambda: (
                isinstance(result, list)
                and [(item.file.file, item.problem) for item in result]
                == [
                    (FAILED, CopyProblem.FAILED_CHECK),
                    (ADDED, CopyProblem.NEVER_COPIED),
                    (APART, CopyProblem.NEVER_COPIED),
                ]
            ),
            "count_files_already_imported": lambda: result == len(four_photos()),
            "list_card_sequences": lambda: (
                isinstance(result, list)
                and [(item.media_count, item.end - item.start) for item in result]
                == [(2, dt.timedelta(seconds=10)), (2, dt.timedelta(seconds=10))]
            ),
            "list_changed_sequences": lambda: self._changed(result),
            "list_sequences_blocking_regroup": lambda: (
                isinstance(result, list)
                and [(i.sequence, i.carries_answers, i.open_batch) for i in result]
                == [(self.sequences[0], True, None), (self.sequences[1], False, CODE)]
            ),
            "get_media_move_warning": lambda: (
                result == MediaMoveWarning(sequences_with_answers=1, sequences_in_open_batches=1)
            ),
            "get_media_move_result": lambda: self._moved(result),
            "get_time_correction_result": lambda: (
                isinstance(result, TimeCorrectionResult)
                and result.media_redated == 0
                and result.card_visit.visit == RETRIEVAL
                and not result.visit_changed
                and result.files_outside_period == 0
            ),
            "get_archive_proposal": lambda: (
                isinstance(result, ArchiveProposal)
                and [card.card_label for p in result.registered_deployments for card in p.cards]
                == ["CAM03_R4"]
                and result.unmatched_folders == ("ODD_7",)
                and result.estimate.minimum_days == 1
            ),
            "get_archive_import_result": lambda: (
                isinstance(result, ArchiveImportResult)
                and [card.card for card in result.imported_cards]
                == [Card.id_of("CAM03_R4"), Card.id_of("ODD_7")]
                and result.discarded_card is None
                and result.removed_files == 0
            ),
        }
        return checks[self.operation]()

    def _changed(self, result: object) -> bool:
        """Check that the repeated import changed the answered sequence and made a new one."""
        second = self._sequence_of("DCIM/100MEDIA/IMG_0003.JPG")
        return isinstance(result, list) and [
            (item.sequence == second, item.is_new, item.carries_answers, item.authors)
            for item in result
        ] == [
            (True, False, True, frozenset({self.world.coordinator})),
            (False, True, False, frozenset()),
        ]

    def _moved(self, result: object) -> bool:
        """Check the figures of both deployments and the card's new visit after the move."""
        return (
            isinstance(result, MediaMoveResult)
            and result.moved_media == len(four_photos())
            and (result.source.deployment, result.source.media_count) == (DEPLOYMENT, 0)
            and (result.target.media_count, result.target.sequence_count) == (4, 2)
            and result.card_moved_to == TARGET_VISIT
            and result.target_station_protected
        )

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the copies and the shell's list."""
        return self.world.snapshot()


@contextmanager
def change_query_world(folder: Path, operation: str) -> Iterator[ChangeQueryWorld]:
    """Open a world for one query's contract test in a folder of its own.

    Args:
        folder: A folder of the test's own.
        operation: The operation's name in the catalog.

    Yields:
        The world.
    """
    with MediaWorld.open(folder) as world:
        yield ChangeQueryWorld(world, operation)
