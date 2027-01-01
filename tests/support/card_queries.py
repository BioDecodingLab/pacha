"""The shared contract world of the import screen's queries, over one invented card.

The card holds seven files, each chosen for one list of UC-14:

- ``100MEDIA/IMG_0001.JPG`` and ``IMG_0002.JPG``, ten seconds apart, the first with GPS;
- ``100MEDIA/IMG_0003.JPG``, two minutes later, from another camera (E7);
- ``100MEDIA/IMG_0004.JPG``, without a readable time (E5);
- ``100MEDIA/IMG_0005.JPG``, dated before the deployment's start (E2);
- ``101MEDIA/IMG_0001.JPG``, which shares a name with the first file (E10);
- ``101MEDIA/IMG_0006.JPG``, the retrieval's control photo, two minutes after the visit.

The retrieval carries no answer on the clock, so its arrival photo, ``101MEDIA/IMG_0001.JPG``,
lies a day and five hours from the visit's time, beyond the tolerance (E19). Each binding of
tests/contract_bindings/media/ opens this world with its operation's name. For the files that
another computer recorded, the coordinator's laptop records the first two files before this
computer imports the card, so the answer must hold the laptop's two files and none of this
computer's four (E16.1).
"""

# pylint: disable=duplicate-code  # Every binding reads its clauses in the same shape.

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Final

from pacha.media.card_files import CameraTags
from pacha.media.rules import MINIMUM_FREE_BYTES
from pacha.shared_kernel.dtos import (
    ArchiveSource,
    CardImportPreview,
    CardImportRequest,
    CardImportResult,
    ClockCheck,
    FilePlacement,
)
from pacha.shared_kernel.enumerations import (
    ArrivalClockSource,
    CardProblem,
    FileProblem,
    FilesWithoutTimeChoice,
    StorageProblem,
    VisitAction,
)
from pacha.shared_kernel.identifiers import DeploymentId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import Visit
from tests.contracts.operations.contract import Call, Clause
from tests.support.media_exchange import LAPTOP_KEY, TwoComputers
from tests.support.media_samples import MAKE, MODEL, SERIAL_NUMBER
from tests.support.media_world import (
    DEPLOYMENT,
    FIRST_PHOTO,
    PERIOD,
    RETRIEVAL,
    RETRIEVED_AT,
    MediaWorld,
    deployment_view,
    jpeg,
    local,
)

CARD: Final = "/cards/CAM03_R4"
OTHER_CARD: Final = "/cards/CAM04_R1"
LOST_CARD: Final = "/cards/CAM05_R2"
OTHER_DEPLOYMENT: Final = DeploymentId(uuid.UUID(int=32))
ARCHIVE: Final = ArchiveSource(location="a shared drive", top_folder="Survey 2024")
EARLY: Final = "DCIM/100MEDIA/IMG_0005.JPG"
FOREIGN: Final = "DCIM/100MEDIA/IMG_0003.JPG"
UNDATED: Final = "DCIM/100MEDIA/IMG_0004.JPG"
SECOND: Final = "DCIM/100MEDIA/IMG_0002.JPG"
ARRIVAL: Final = "DCIM/101MEDIA/IMG_0001.JPG"
CONTROL: Final = "DCIM/101MEDIA/IMG_0006.JPG"
FILE_COUNT: Final = 7
"""The number of files of the arranged card."""
RECORDED_ON_LAPTOP: Final = ("DCIM/100MEDIA/IMG_0001.JPG", SECOND)
"""The files that the coordinator's laptop records before this computer imports the card."""


def card() -> dict[str, bytes]:
    """Make the seven files of the card, by their paths in the card folder."""
    return {
        "DCIM/100MEDIA/IMG_0001.JPG": jpeg(FIRST_PHOTO, gps=True),
        SECOND: jpeg(FIRST_PHOTO + dt.timedelta(seconds=10)),
        FOREIGN: jpeg(FIRST_PHOTO + dt.timedelta(seconds=130), serial="SN0099"),
        UNDATED: jpeg(FIRST_PHOTO).replace(b"2025:11:02", b"????:??:??"),
        EARLY: jpeg(local(2025, 9, 20, 8, 0)),
        ARRIVAL: jpeg(FIRST_PHOTO + dt.timedelta(minutes=10)),
        CONTROL: jpeg(local(2025, 11, 3, 15, 2)),
    }


def plain_request(card_folder: str = CARD, **changes: object) -> CardImportRequest:
    """Make what a coordinator gives for a card before she answers anything: 30 seconds.

    Args:
        card_folder: The card folder's path.
        **changes: Fields to set in place of the plain ones.

    Returns:
        The request.
    """
    request = CardImportRequest(
        card_folder=card_folder,
        grouping_interval=dt.timedelta(seconds=30),
        time_lapse=False,
        folder_station=None,
        deployment=None,
        excluded_files=frozenset(),
        file_placements=(),
        control_photo_times=(),
        arrival_photo_answers=(),
    )
    return request.model_copy(update=changes)


def retrieval_visit(**changes: object) -> Visit:
    """Make the retrieval as the Field register keeps it, with no answer on the clock.

    Args:
        **changes: Fields to set, such as the clock's error on arrival.

    Returns:
        The visit.
    """
    visit = Visit(
        moment=RETRIEVED_AT,
        action=VisitAction.RETRIEVAL,
        camera_found=True,
        camera_on=True,
        photo_dates=None,
        clock_found_wrong=None,
        camera_time_before_correction=None,
        added_by_hand=False,
        clock_disagrees=False,
        clock_offset_on_arrival=None,
        card_taken_out=None,
        card_put_in=None,
    )
    return visit.model_copy(update=changes)


def arrange_card(world: MediaWorld) -> dict[str, bytes]:
    """Arrange the card, its camera record, its retrieval and a period that holds every visit.

    Args:
        world: The world to arrange.

    Returns:
        The bytes of the card's files, by their paths, which the test may give a second folder.
    """
    files = card()
    world.source.add_card(CARD, files)
    world.reads.deployment = deployment_view(
        Interval(PERIOD.start, RETRIEVED_AT + dt.timedelta(hours=1))
    )
    world.reads.cameras[DEPLOYMENT] = CameraTags(make=MAKE, serial_number=SERIAL_NUMBER)
    world.reads.visits[RETRIEVAL] = retrieval_visit()
    return files


def import_arranged(world: MediaWorld, **changes: object) -> None:
    """Import the card, leaving out its file without a time (UC-14 E5.2).

    Args:
        world: The world whose card to import.
        **changes: Fields of the confirmation to set, such as her answers on the clock.
    """
    world.import_card(CARD, files_without_time=FilesWithoutTimeChoice.LEAVE_OUT, **changes)


def _preview_holds(result: object) -> bool:
    """Check the preview of the arranged card against the counts that its files give."""
    assert isinstance(result, CardImportPreview)
    errors = {error.visit: error for error in result.clock_errors_on_arrival}
    chart = {count.grouping_interval: count.sequence_count for count in result.interval_chart}
    return (
        result.visit.visit == RETRIEVAL
        and result.file_count == FILE_COUNT
        and result.carries_gps
        and result.files_outside_period == 1
        and result.files_already_imported == 0
        # Five bursts of photos with times, and the file without one alone (MI15).
        and result.sequence_count == 6
        # The chart groups the files as the count does, so both give 6 at 30 seconds.
        and chart[dt.timedelta(seconds=30)] == 6
        and result.grouping_interval == dt.timedelta(seconds=30)
        and result.camera_proposal is not None
        and result.camera_proposal.model == MODEL
        and errors[RETRIEVAL].source is ArrivalClockSource.ARRIVAL_PHOTO
        and errors[RETRIEVAL].error is None
    )


def _result_holds(result: object) -> bool:
    """Check the result of the arranged import: six media in five sequences, one left out."""
    assert isinstance(result, CardImportResult)
    return (
        result.visit.visit == RETRIEVAL
        and result.media_recorded == FILE_COUNT - 1
        and result.media_copied == FILE_COUNT - 1
        and result.sequence_count == 5
        and [file.file for file in result.files_left_out] == [UNDATED]
        and not result.missing_files
        and not result.unverified_files
    )


def _clock_holds(result: object) -> bool:
    """Check that the clock check finds the one step back, to the photo before the period."""
    assert isinstance(result, ClockCheck)
    return [(j.file_count, j.leaves_period) for j in result.jumps] == [(1, True)] and [
        e.source for e in result.clock_errors_on_arrival
    ] == [ArrivalClockSource.ARRIVAL_PHOTO]


class CardQueryWorld:
    """The world of one query's contract test: the arranged card, its import when needed."""

    def __init__(self, world: MediaWorld, operation: str, stack: ExitStack) -> None:
        """Keep the world and the operation whose clauses the world arranges.

        Args:
            world: The Media world of the test.
            operation: The operation's name in the catalog.
            stack: Closes the laptop's world, which only the files recorded elsewhere need.
        """
        self.world = world
        self.operation = operation
        self.files: dict[str, bytes] = {}
        self._stack = stack
        self._laptop: MediaWorld | None = None

    def arrange(self, clause: Clause) -> Call:
        """Arrange the card, import it for the queries that read imported media, and call.

        Args:
            clause: The clause under test; X1 of the result deletes the deployment after the
                import.

        Returns:
            The call of the operation.
        """
        world = self.world
        self.files = arrange_card(world)
        if self.operation == "list_files_recorded_by_other_import":
            self._import_on_laptop()
        if self.operation in {"get_card_import_result", "list_files_recorded_by_other_import"}:
            import_arranged(world)
        if self.operation == "list_files_in_other_deployment":
            self._import_other_card()
        if clause.identifier == "X1":
            world.reads.deployment = deployment_view(deleted_at=RETRIEVED_AT)
        world.source.problems[LOST_CARD] = CardProblem.LOST
        world.source.storage_problems[ARCHIVE] = StorageProblem.FOLDERS_NOT_SHARED
        arguments = self._arguments()
        return Call(world.service, {"coordinator": world.coordinator, **arguments})

    def _arguments(self) -> dict[str, object]:
        """Give the arguments of the operation, besides the coordinator."""
        by_operation: dict[str, dict[str, object]] = {
            "get_card_import_preview": {"request": plain_request()},
            "get_arrival_photo_question": {"request": plain_request()},
            "get_card_import_result": {"card_label": CARD, "visit": RETRIEVAL},
            "get_clock_check": {"card": CARD},
            "get_grouping_interval_check": {"grouping_interval": dt.timedelta(seconds=30)},
            "get_card_reading_problem": {"card_folder": LOST_CARD},
            "get_storage_problem": {"source": ARCHIVE},
            "list_files_outside_period": {"card_folder": CARD, "deployment": DEPLOYMENT},
            "list_files_of_other_camera": {"card_folder": CARD, "deployment": DEPLOYMENT},
            "list_files_recorded_by_other_import": {"card_label": CARD},
        }
        return by_operation.get(self.operation, {"card_folder": CARD})

    def _import_on_laptop(self) -> None:
        """Record the card's first two files on the coordinator's laptop, and send its records.

        The laptop's records reach this computer before its own import, which therefore skips
        the laptop's two files and records the four others (UC-14 E16.1).
        """
        laptop = self._stack.enter_context(
            MediaWorld.open(self.world.folder / "laptop", key=LAPTOP_KEY)
        )
        arrange_card(laptop)
        laptop.source.add_card(CARD, {path: self.files[path] for path in RECORDED_ON_LAPTOP})
        # The laptop's import starts a minute before this computer's, so its time differs.
        self.world.shell.clock.advance(dt.timedelta(minutes=1))
        laptop.import_card(CARD)
        TwoComputers(laptop, self.world).synchronise(laptop)
        self._laptop = laptop

    def _recorded_on_laptop(self, result: object) -> bool:
        """Check that the answer holds the laptop's two files, as the laptop imported them."""
        laptop = self._laptop
        assert laptop is not None, "the arrange imports the card on the laptop first"
        times = {
            str(row.fingerprint): dt.datetime.fromisoformat(str(row.imported_at))
            for row in laptop.media()
        }
        prints = {f.file: str(f.fingerprint) for f in laptop.source.files(CARD).files}
        return isinstance(result, list) and sorted(
            (item.file, item.imported_by, item.imported_at) for item in result
        ) == [(path, laptop.coordinator, times[prints[path]]) for path in RECORDED_ON_LAPTOP]

    def _import_other_card(self) -> None:
        """Import a card that holds the arranged card's second file under another deployment."""
        world = self.world
        world.source.add_card(OTHER_CARD, {SECOND: self.files[SECOND]})
        world.reads.deployments[OTHER_DEPLOYMENT] = deployment_view().model_copy(
            update={"code": "CAM04"}
        )
        world.reads.surveys[OTHER_DEPLOYMENT] = "Survey 2026"
        placement = FilePlacement(file=SECOND, deployment=OTHER_DEPLOYMENT)
        world.import_card(OTHER_CARD, file_placements=(placement,))

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Read the preconditions: the coordinator, and the state that the world arranged."""
        arguments = call.arguments
        if precondition.identifier == "P1":
            return arguments["coordinator"] == self.world.coordinator
        if self.operation == "get_card_import_result" and precondition.identifier == "P3":
            return any(
                str(row.label) == "CAM03_R4" and str(row.taken_out_at) == str(RETRIEVAL)
                for row in self.world.cards()
            )
        request = arguments.get("request")
        if isinstance(request, CardImportRequest) and precondition.identifier == "P3":
            interval = request.grouping_interval
            return self.operation != "get_card_import_preview" or (
                interval is None or interval > dt.timedelta(0)
            )
        return True

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Check the result against what the arranged card gives."""
        del clause, call
        checks: dict[str, Callable[[], bool]] = {
            "get_card_import_preview": lambda: _preview_holds(result),
            "get_card_import_result": lambda: _result_holds(result),
            "get_clock_check": lambda: _clock_holds(result),
            "get_arrival_photo_question": lambda: (
                getattr(result, "arrival_photo", None) == ARRIVAL
                and getattr(result, "visit_time", None) == RETRIEVED_AT
            ),
            "get_grouping_interval_check": lambda: (
                getattr(result, "valid", False)
                and getattr(result, "minimum_exclusive", None) == dt.timedelta(0)
            ),
            "get_free_space_check": lambda: (
                getattr(result, "card_size", None)
                == sum(len(content) for content in self.files.values())
                and getattr(result, "free_space", None) == self.world.store.free_bytes
                and getattr(result, "minimum_free", None) == MINIMUM_FREE_BYTES
            ),
            "get_card_reading_problem": lambda: getattr(result, "reason", None) is CardProblem.LOST,
            "get_storage_problem": lambda: result is StorageProblem.FOLDERS_NOT_SHARED,
            "list_files_outside_period": lambda: _listed(
                result, [EARLY], FileProblem.OUTSIDE_DEPLOYMENT_PERIOD
            ),
            "list_files_of_other_camera": lambda: _listed(
                result, [FOREIGN], FileProblem.FROM_ANOTHER_CAMERA
            ),
            "list_files_without_time": lambda: _listed(
                result, [UNDATED], FileProblem.NO_READABLE_TIME
            ),
            "list_files_in_other_deployment": lambda: _in_other_deployment(result),
            "list_files_recorded_by_other_import": lambda: self._recorded_on_laptop(result),
            "list_same_name_files": lambda: (
                isinstance(result, list)
                and [(group.file_name, len(group.files)) for group in result]
                == [("IMG_0001.JPG", 2)]
            ),
        }
        return checks[self.operation]()

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records, the copies and the shell's list."""
        return self.world.snapshot()


def _listed(result: object, paths: list[str], problem: FileProblem) -> bool:
    """Check that a list names exactly the files given, each with the reason given."""
    return (
        isinstance(result, list)
        and [item.file for item in result] == paths
        and all(item.problem is problem for item in result)
    )


def _in_other_deployment(result: object) -> bool:
    """Check that the second file shows the other deployment, its code and its survey."""
    return isinstance(result, list) and [
        (item.file.file, item.deployment, item.code, item.survey_name) for item in result
    ] == [(SECOND, OTHER_DEPLOYMENT, "CAM04", "Survey 2026")]


@contextmanager
def card_query_world(folder: Path, operation: str) -> Iterator[CardQueryWorld]:
    """Open a world for one query's contract test in a folder of its own.

    Args:
        folder: A folder of the test's own.
        operation: The operation's name in the catalog.

    Yields:
        The world.
    """
    with MediaWorld.open(folder) as world, ExitStack() as stack:
        yield CardQueryWorld(world, operation, stack)
