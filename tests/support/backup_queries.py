"""The scene that the contract bindings of the backup screens' queries share (UC-15).

A coordinator imports one invented card of three photos, the last with GPS, and backs it up onto
two disks: on «Disco A» the copy of IMG_0001 fails its check, and «Disco B» verifies all three.
A day later the coordinator erases IMG_0002, which both disks still hold. Each query reads this
one state, with the few changes that its contract's preconditions ask for, so every result has
a figure to check.
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Final, cast

import peewee

from pacha.media.tables import BackupPlaceRow, CardMediumRow, CardRow, MediaRow, VerifiedCopyRow
from pacha.shared_kernel.dtos import (
    BackupPasswordStatus,
    BackupPlaceView,
    BackupPlan,
    BackupProgress,
    BackupRemovals,
    BackupResult,
    BackupStatus,
    DeploymentBackupResult,
    DeploymentCopyPlan,
    DestinationProblem,
    ErasedHeldItem,
    FailedFile,
    FileTotals,
    FileWithoutCopy,
    LostPlaceEffect,
    NewBackupPlace,
    NotYetCleanedPlace,
    VerifiedCopyView,
)
from pacha.shared_kernel.enumerations import (
    BackupMode,
    BackupPlaceKind,
    BackupPlaceProblemReason,
    DeploymentState,
    DestinationProblemKind,
    ErasedItemKind,
    FileState,
    PasswordReason,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import BackupPlaceId, CardId, DeploymentId, MediaId
from tests.contract_bindings.media.backups import NAME, BackupScene, scene_in
from tests.contracts.operations.contract import Call, Clause
from tests.support.backup_places import PLENTY
from tests.support.media_world import MediaWorld, deployment_view

FAILED: Final = "IMG_0001.JPG"
"""The photo whose copy fails its check on «Disco A», so only «Disco B» holds it."""

ERASED: Final = "IMG_0002.JPG"
"""The photo that the coordinator erases after both backups, which both disks still hold."""

KEPT: Final = "IMG_0003.JPG"
"""The photo with GPS, verified on both disks."""

OTHER: Final = "Disco B"
"""The second disk, which verifies all three photos."""

LOCAL_STORE_FOLDER: Final = "/invented/pacha/respaldos"
"""A folder on the disk of the local store, which no place may use (UC-15 E4.1)."""


@dataclasses.dataclass
class BackupQueryWorld:
    """The shared state of the backup queries, read by one operation's contract binding.

    Attributes:
        scene: The imported card, its two places and the coordinators' password.
        operation: The operation whose binding opened the world.
        places: The two disks, «Disco A» first.
    """

    scene: BackupScene
    operation: str
    places: tuple[BackupPlaceId, BackupPlaceId] = (
        BackupPlaceId(uuid.UUID(int=0)),
        BackupPlaceId(uuid.UUID(int=0)),
    )

    def arrange(self, clause: Clause) -> Call:
        """Arrange the shared state, with the changes of the operation's preconditions.

        Args:
            clause: The clause under test; every clause of a query reads the same state.

        Returns:
            The call of the operation.
        """
        del clause
        scene = self.scene
        world = scene.world
        scene.import_card()
        first = scene.place()
        if self.operation == "get_backup_password_reason":
            # P2 holds before the organisation's first password, and no run wrote to the place.
            self.places = (first, first)
            return Call(world.service, {"coordinator": world.coordinator})
        scene.password()
        world.destination.failing.add(self._medium(FAILED))
        world.service.back_up_media(world.coordinator, scene.request(first))
        world.destination.failing.clear()
        world.service.create_backup_place(
            world.coordinator,
            NewBackupPlace(
                name=OTHER,
                kind=BackupPlaceKind.DISK,
                location="/backups/disk-b",
                keeper=world.coordinator,
            ),
        )
        with world.own.bound():
            second = BackupPlaceId(uuid.UUID(BackupPlaceRow.get(BackupPlaceRow.name == OTHER).id))
        world.service.back_up_media(world.coordinator, scene.request(second))
        self.places = (first, second)
        world.shell.clock.advance(dt.timedelta(days=1))
        with world.own.transaction():
            # pylint: disable-next=no-value-for-parameter  # Peewee's update reads as a function.
            MediaRow.update(
                file_state=FileState.ERASED.value,
                file_state_since=to_column(world.ports.clock.now()),
            ).where(MediaRow.id == str(self._medium(ERASED))).execute()
        return Call(world.service, self._arguments())

    def _arguments(self) -> dict[str, object]:
        """Give the operation's arguments in the arranged state."""
        world = self.scene.world
        first, second = self.places
        arguments: dict[str, object] = {"coordinator": world.coordinator}
        match self.operation:
            case "get_backup_place_problem":
                world.destination.problems[LOCAL_STORE_FOLDER] = (
                    BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE
                )
                arguments["location"] = LOCAL_STORE_FOLDER
            case "get_backup_status":
                arguments["deployment"] = self._deployment()
            case "list_files_without_verified_copy":
                # With «Disco B» lost, IMG_0001 keeps no counting copy anywhere (D-913).
                world.service.record_backup_place_lost(world.coordinator, second)
                arguments["deployment"] = self._deployment()
            case "get_lost_place_effect":
                world.reads.deployments[self._deployment()] = deployment_view().model_copy(
                    update={"state": DeploymentState.ARCHIVED}
                )
                arguments["backup_place"] = second
            case "get_destination_problem":
                # P3 holds: «Disco A» is not plugged in (UC-15 E1).
                world.destination.unplugged.add(first)
                arguments["request"] = self.scene.request(first)
            case "get_backup_password_status" | "get_cloud_connection":
                pass
            case _:
                arguments["request"] = self.scene.request(first)
        return arguments

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read P1 to P3 in the arranged state.

        Args:
            precondition: The precondition.
            call: The arranged call.

        Returns:
            Whether the precondition holds.
        """
        world = self.scene.world
        destination = world.destination
        first = self.places[0]
        arguments = call.arguments
        if precondition.identifier == "P1":
            return arguments["coordinator"] == world.coordinator
        readings: dict[tuple[str, str], Callable[[], bool]] = {
            ("P2", "get_backup_password_reason"): lambda: not destination.passwords,
            ("P2", "get_lost_place_effect"): lambda: (
                arguments["backup_place"] in destination.locations
            ),
            ("P2", "get_backup_status"): lambda: arguments["deployment"] == self._deployment(),
            ("P2", "list_files_without_verified_copy"): lambda: (
                arguments["deployment"] == self._deployment()
            ),
            ("P3", "get_backup_plan"): lambda: (
                destination.problem(destination.locations[first]) is None
            ),
            ("P3", "get_destination_problem"): lambda: not destination.connected(first),
        }
        reading = readings.get((precondition.identifier, self.operation))
        if reading is not None:
            return reading()
        return (precondition.identifier == "P2") and (
            first in destination.locations and self._card() in self._request_cards(call)
        )

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Read the result against the figures of the arranged state.

        Args:
            clause: The result clause.
            call: The arranged call.
            result: The query's result.

        Returns:
            Whether the result follows the contract's definition in this state.
        """
        del clause, call
        return result == self._expected()

    def _expected(self) -> object:
        """Give each query's result in the arranged state, from the scene's own figures."""
        first, second = self.places
        deployment = self._deployment()
        card = self._card()
        day = self.scene.world.ports.clock.now().date() - dt.timedelta(days=1)
        erased = NotYetCleanedPlace(
            place=second,
            lost=False,
            still_holds=(ErasedHeldItem(kind=ErasedItemKind.ERASED_FILE, label=ERASED),),
        )
        results: dict[str, Callable[[], object]] = {
            "get_backup_plan": lambda: BackupPlan(
                deployments=(
                    DeploymentCopyPlan(
                        deployment=deployment,
                        code="CAM03",
                        file_count=1,
                        total_size=self._size(FAILED),
                    ),
                ),
                record_files=FileTotals(file_count=0, total_size=0),
                place=BackupPlaceView(
                    place=first,
                    name=NAME,
                    kind=BackupPlaceKind.DISK,
                    keeper=self.scene.world.coordinator,
                    free_space=PLENTY,
                    connected=True,
                    lost=False,
                ),
                mode=BackupMode.COPY_MEDIA,
            ),
            "get_backup_removals": lambda: BackupRemovals(
                erased_files=(ERASED,),
                erased_message_texts=0,
                erased_person_files=0,
                blanked_record_files=0,
                places_not_yet_cleaned=(erased,),
            ),
            "get_backup_result": lambda: BackupResult(
                deployments=(
                    DeploymentBackupResult(
                        deployment=deployment,
                        files_verified=1,
                        backup_place=first,
                        verified_on=day,
                        state=DeploymentState.ACTIVE,
                    ),
                ),
                cards_that_may_be_erased=frozenset({card}),
                estimated_time=None,
                record_files_verified=0,
                place_left_not_yet_cleaned_list=False,
            ),
            "get_backup_progress": lambda: BackupProgress(
                files_verified=1, files_missing=1, cards_that_may_be_erased=frozenset()
            ),
            "get_backup_status": lambda: BackupStatus(
                deployment=deployment,
                copies=(
                    VerifiedCopyView(
                        place=first, place_name=NAME, verified_on=day, files_verified=1
                    ),
                    VerifiedCopyView(
                        place=second, place_name=OTHER, verified_on=day, files_verified=2
                    ),
                ),
            ),
            "get_lost_place_effect": lambda: LostPlaceEffect(
                deployments_back_to_ingested=("CAM03",),
                cards_no_longer_backed_up=frozenset({card}),
                not_yet_cleaned=erased.model_copy(update={"lost": True}),
            ),
            "list_failed_files": lambda: [FailedFile(file_name=FAILED, card=self._label())],
            "list_files_without_verified_copy": lambda: [
                FileWithoutCopy(file_name=FAILED, card=self._label(), deployment=deployment)
            ],
            "get_destination_problem": lambda: DestinationProblem(
                problem=DestinationProblemKind.NOT_CONNECTED,
                needed=self._size(FAILED),
                free=0,
            ),
            "get_backup_place_problem": lambda: BackupPlaceProblemReason.SAME_DISK_AS_LOCAL_STORE,
            "get_backup_password_reason": lambda: PasswordReason.FIRST_BACKUP_OF_ORGANISATION,
            "get_backup_password_status": lambda: BackupPasswordStatus(accepted=True, given_on=day),
            "get_cloud_connection": lambda: True,
        }
        return results[self.operation]()

    def _medium(self, name: str) -> MediaId:
        return MediaId(uuid.UUID(self.scene.world.media_by_name()[name].id))

    def _size(self, name: str) -> int:
        return int(self.scene.world.media_by_name()[name].size_bytes)

    def _card(self) -> CardId:
        return self.scene.card()

    def _label(self) -> str:
        return str(self.scene.world.cards()[0].label)

    def _deployment(self) -> DeploymentId:
        return DeploymentId(uuid.UUID(self.scene.world.card_media()[0].deployment))

    def _request_cards(self, call: Call) -> frozenset[CardId]:
        request = call.arguments["request"]
        cards: object = getattr(request, "cards", frozenset())
        assert isinstance(cards, frozenset)  # The request that arrange built.
        return cards

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the list and the places."""
        return self.scene.snapshot()


def _first_row(model: type[peewee.Model]) -> dict[str, object]:
    """Read a table's first row as its columns, to clone it."""
    # Peewee's stubs type a query of dictionaries as a query of rows.
    row: Mapping[str, object] = cast("Mapping[str, object]", model.select().dicts().get())
    return dict(row)


def arrange_season(  # noqa: PLR0913  # pylint: disable=too-many-arguments  # One per fact.
    world: MediaWorld,
    place: BackupPlaceId | None,
    *,
    photos: int,
    size: int,
    label: str,
    deployment: DeploymentId | None = None,
) -> DeploymentId:
    """Arrange the photos of one card of a new deployment, each verified on the place.

    The rows are clones of the first imported card's rows, written in chunks of 1,000, since a
    season holds tens of thousands of photos and SQLite binds at most 32,766 values at once.

    Args:
        world: Media, with one card imported.
        place: The place that verified each photo, or None when no place verified any.
        photos: How many photos the card holds, such as 16,412 (UC-15 V2).
        size: Each photo's size in bytes.
        label: The card's label.
        deployment: The deployment that holds the card, such as one of the Field register's; a new
            identifier when None.

    Returns:
        The deployment.
    """
    deployment = deployment or DeploymentId(uuid.uuid4())
    card = str(uuid.uuid4())
    now = to_column(world.ports.clock.now())
    with world.own.bound():
        card_row, medium_row, media_row = (
            _first_row(model) for model in (CardRow, CardMediumRow, MediaRow)
        )
    identifiers = [str(uuid.uuid4()) for _ in range(photos)]
    with world.own.transaction():
        card_row.update(
            id=card, label=label, deployment=str(deployment), backed_up=place is not None
        )
        # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's insert as a function.
        CardRow.insert(card_row).execute()
        for start in range(0, photos, 1_000):
            chunk = identifiers[start : start + 1_000]
            # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's insert as a function.
            MediaRow.insert_many(
                [{**media_row, "id": i, "size_bytes": size} for i in chunk]
            ).execute()
            # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's insert as a function.
            CardMediumRow.insert_many(
                [
                    {
                        **medium_row,
                        "id": i,
                        "card": card,
                        "deployment": str(deployment),
                        "carries_gps": False,
                        "shared_copy_fingerprint": None,
                        "file_name": f"{label}_{n:05}.JPG",
                    }
                    for n, i in enumerate(chunk, start=start)
                ]
            ).execute()
            if place is None:
                continue
            # pylint: disable-next=no-value-for-parameter  # Pylint reads Peewee's insert as a function.
            VerifiedCopyRow.insert_many(
                [
                    {
                        "id": str(uuid.uuid4()),
                        "verified_at": now,
                        "counts_as_verified": True,
                        "media": i,
                        "backup_place": str(place),
                    }
                    for i in chunk
                ]
            ).execute()
    return deployment


@contextmanager
def backup_query_world(folder: Path, operation: str) -> Iterator[BackupQueryWorld]:
    """Open the shared world of the backup queries for one operation.

    Args:
        folder: A folder of the test's own.
        operation: The operation whose binding opens it.

    Yields:
        The world.
    """
    with scene_in(folder) as scene:
        yield BackupQueryWorld(scene, operation)
