"""The scenario binding of UC-14, Import media, for the import screen's flows.

Each scenario runs in a world of its own, with a card of invented photos behind the fake card
folder. A flow arranges its card in its Given steps, acts in its When steps and reads through the
queries in its Then steps. A step without a pattern fails loudly, so no scenario passes by
skipping its steps. A step that needs work no merged task does reports pending with the work it
waits for.
"""

# pylint: disable=duplicate-code  # Every binding reads its steps in the same shape.
# pylint: disable=too-many-lines  # The runner finds one binding per use case, and UC-14 has 34 flows.

import datetime as dt
import re
import uuid
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path, PurePosixPath
from typing import Final

import pytest

from pacha.media.card_files import CameraTags
from pacha.media.night import is_night_at
from pacha.media.tables import CardMediumRow
from pacha.shared_kernel.dtos import (
    ArrivalPhotoAnswer,
    CardImportPreview,
    CardImportRequest,
    CardImportResult,
    ClockCheck,
    ControlPhotoOffer,
    ControlPhotoTime,
    FilePlacement,
    TimeCorrectionResult,
)
from pacha.shared_kernel.enumerations import (
    ArrivalClockSource,
    CardProblem,
    ControlPhotoSource,
    DeploymentState,
    FileState,
    FilesWithoutTimeChoice,
    TaskKind,
    TaskState,
    UnreadableReason,
    VisitAction,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import CardId, ComputerKeyId, MediaId, VisitId
from pacha.shared_kernel.values import Interval
from tests.acceptance.steps.scenario import PENDING, Step
from tests.scenario_bindings.media.copy_again import CopyAgain
from tests.scenario_bindings.media.deleted_meanwhile import DeletedMeanwhile
from tests.scenario_bindings.media.import_main import CAM03_PLACE, MainImport
from tests.scenario_bindings.media.register_from_entries import RegisterFromEntries
from tests.scenario_bindings.media.register_visits import (
    RegisterVisits,
)
from tests.scenario_bindings.media.regroup_and_correct import RegroupAndCorrect
from tests.scenario_bindings.media.restore_flows import FLOWS as RESTORE_FLOWS
from tests.scenario_bindings.media.restore_flows import RestoreFlows
from tests.scenario_bindings.media.second_computer import (
    camera_time,
    imported_on_a_second_computer,
    moved_by,
)
from tests.scenario_bindings.media.shared_import import SharedClaims
from tests.support.card_queries import OTHER_DEPLOYMENT, plain_request
from tests.support.clock_cards import (
    OFFSET,
    PLACEMENT,
    REVISION,
    ClockCard,
    card_visit,
    every,
    field_visit,
)
from tests.support.media_exchange import LAPTOP_KEY, TwoComputers
from tests.support.media_samples import MAKE, MODEL, SERIAL_NUMBER, indexed_first_mp4, video_packets
from tests.support.media_world import (
    DEPLOYMENT,
    FIRST_PHOTO,
    KEY,
    RETRIEVAL,
    RETRIEVED_AT,
    MediaWorld,
    burst,
    deployment_view,
    jpeg,
    local,
)

_SECOND_SERIAL: Final = "SN0099"
_GB: Final = 10**9
_CLOCK_CARD: Final = "CAM07_R3"
_EXPERTS_LOOK: Final = (
    "the experts' look at changed sequences that carry answers, the notice to their authors and "
    "the models' new run are reactions of Annotation (UC-33, D-836) and of Models and datasets "
    "(D-833) to the import, which no merged task builds"
)
_PROTECTION: Final = (
    "the move's later steps need the Field register's stations (D-949) and the models' new run "
    "beside Media, a world that this binding does not open"
)
_MOVE_RESULT: Final = (
    "the later steps need the station that the Field register protects (D-949) and the dataset "
    "version that Models and datasets marks (D-681), two modules that this binding does not open "
    "beside Media; the journey through the local API binds the flow (issue 106)"
)
_CARD_RESULT: Final = (
    "the first Then step needs the run of a species model at the end of an import (D-833) beside "
    "Media, a world that this binding does not open; the estimate of its time on this computer "
    "waits for the adapter of HardwareFit (MD-HARDWARE); the evidence level «Solo modelos» of "
    "Analyse observations needs the files of Publication beside them; get_card_model_result "
    "itself has its body and its contract binding (issue 213)"
)
_PROVIDER_COPY: Final = (
    "the copy inside the storage provider and Drive's daily limit wait for a later task "
    "(MI29 in docs/design/media.md)"
)
_SHARING: Final = (
    "a storage provider's refusal needs its client, which no task has built yet (MR6 in "
    "docs/design/media.md)"
)
_HOUR: Final = dt.timedelta(hours=1)


def _count(text: str) -> int:
    """Read a number that a step writes with commas, such as 2,050."""
    return int(text.replace(",", ""))


def _card_name(step: Step) -> str:
    """Read the card's name from the first word of the step that looks like CAM04_R5."""
    found = re.search(r"\b[A-Z]{3}\d{2}_R\d\b", step.text)
    assert found is not None, f"«{step.text}» names no card"
    return found[0]


def _undated(taken: dt.datetime) -> bytes:
    """Make a photo whose metadata holds no readable time, as a camera that lost its date."""
    return jpeg(taken).replace(taken.strftime("%Y:%m:%d").encode(), b"????:??:??")


def _pending(work: str) -> None:
    """Report the scenario pending, naming the work that no merged task does yet.

    Raises:
        pytest.skip.Exception: Always.
    """
    pytest.skip(f"{PENDING} {work}")


def _bursts(first: dt.datetime, sizes: list[int], gap: int, *, gps: bool) -> dict[str, bytes]:
    """Make bursts of photos ten seconds apart inside a burst, and a gap between bursts."""
    gaps: list[int] = []
    for size in sizes:
        gaps.extend([10] * (size - 1) + [gap])
    return burst(first, gaps[: sum(sizes) - 1], gps=gps)


# pylint: disable-next=too-many-instance-attributes  # One field per thing a step keeps.
class ImportScenarioWorld:
    """The world of one scenario of UC-14, which its steps arrange, act on and read."""

    def __init__(self, world: MediaWorld, stack: ExitStack | None = None) -> None:
        """Keep the world and the deployment that no import may change.

        Args:
            world: The office computer's world.
            stack: Closes the laptop's world that UC-14 E16 opens, at the scenario's end.
        """
        self.world = world
        self._stack = stack or ExitStack()
        self.pair: TwoComputers | None = None
        self.files: dict[str, bytes] = {}
        self.laptop_preview: CardImportPreview | None = None
        self.deployment = world.reads.deployment
        self.visit = world.reads.visit
        self.preview: CardImportPreview | None = None
        self.card: str | None = None
        self.request: CardImportRequest | None = None
        self.checks: list[bool] = []
        self.reading: list[CardProblem] = []
        self.clock_card = ClockCard()
        self.since: dt.datetime | None = None
        self.before = b""
        self.second: tuple[CardImportRequest, list[CardMediumRow]] | None = None
        world.reads.cameras[DEPLOYMENT] = CameraTags(MAKE, MODEL, SERIAL_NUMBER)
        self.visits = RegisterVisits(world, self._stack)
        self.deleted = DeletedMeanwhile(world, self._stack)
        self.again = CopyAgain(world)
        self.later = RegroupAndCorrect(world, stack=self._stack)
        self.restores = RestoreFlows(world)
        self.main = MainImport(world, self._stack)
        self.from_entries = RegisterFromEntries(world, self.visits)
        # The station of the deployment stands on the equator, at the middle of its band (D-874).
        world.reads.night_places[DEPLOYMENT] = CAM03_PLACE

    @property
    def folder(self) -> str:
        """The folder of the card that the scenario's Given arranged."""
        assert self.card is not None, "a Given arranges the card first"
        return f"/cards/{self.card}"

    def _add(self, step: Step, files: dict[str, bytes]) -> None:
        """Arrange the card that the step names with its files."""
        self.card = _card_name(step)
        self.files = files
        self.world.source.add_card(self.folder, files)

    def _computer(self, name: str, key: ComputerKeyId = KEY) -> MediaWorld:
        """Open another computer of the same coordinator, with its own data folder (UC-14 E16).

        Args:
            name: The computer's data folder, inside the scenario's own folder.
            key: The computer's key; the laptop needs its own, since the band of E16.1 lists
                only the files that another computer recorded.

        Returns:
            The computer's world, which holds the scenario's card.
        """
        world = self._stack.enter_context(MediaWorld.open(self.world.folder / name, key=key))
        world.reads.cameras[DEPLOYMENT] = CameraTags(MAKE, MODEL, SERIAL_NUMBER)
        world.source.add_card(self.folder, self.files)
        return world

    def _laptop_gives(self) -> None:
        """Give the card on the laptop, before any record of the office reaches it (E16)."""
        self.pair = TwoComputers(self.world, self._computer("laptop", LAPTOP_KEY))
        laptop = self.pair.laptop
        self.laptop_preview = laptop.service.get_card_import_preview(
            laptop.coordinator, plain_request(self.folder)
        )

    def _fresh_pair(self) -> None:
        """Start the card again on two fresh computers, for the cancel that E16.1 supposes."""
        self.pair = TwoComputers(self._computer("office-2"), self._computer("laptop-2", LAPTOP_KEY))

    def _both(self) -> TwoComputers:
        """The two computers of the flow E16."""
        assert self.pair is not None, "a step of E16 gives the card on the laptop first"
        return self.pair

    def given(self, step: Step) -> None:
        """Arrange the card, the deployment and the visits that the step describes."""
        if step.flow in RESTORE_FLOWS:
            self.restores.given(step)
            return
        text = step.text
        for pattern, arrange in self._givens():
            found = re.search(pattern, text)
            if found is not None:
                arrange(step, found)
                return
        message = f"the binding of UC-14 has no Given for «{text}»"
        raise AssertionError(message)

    def _givens(self) -> list[tuple[str, Callable[[Step, re.Match[str]], object]]]:
        """Give each pattern of a Given step with what it arranges."""
        world, v = self.world, self.visits
        return [
            (r"the 2,106 files of card CAM03_R3 are recorded", self._recorded_card),
            (r"from the models alone$", lambda _s, _m: _pending(_CARD_RESULT)),
            (
                r"^(\d+) sequences of card CAM13_R4 carry answers$",
                # Some sequences carry no answer, so the list must tell the two kinds apart.
                lambda _s, m: self.later.import_held(
                    "CAM13_R4", int(m[1]) + 40, answered=int(m[1])
                ),
            ),
            # The next step gives the sequences of this card, so that step imports it.
            (r"card CAM06_R5 was imported into CAM04's", _none),
            (
                r"of its (\d+) sequences, (\d+) carry answers",
                lambda _s, m: self.later.import_held("CAM06_R5", int(m[1]), answered=int(m[2])),
            ),
            (
                r"another (\d+) sequences sit in the open batch of Bruno",
                lambda _s, m: self.later.hold_in_batch(int(m[1])),
            ),
            # The scenario waits at the move's result before any step reads the dataset marks.
            (r"a dataset version already holds some of the card's sequences", _none),
            (r"are not shared with Greta's account", lambda _s, _m: _pending(_SHARING)),
            (r"left 37 files that failed their check", lambda _s, _m: self._cut_short()),
            (
                r"sequences that will change carry answers by",
                lambda _s, _m: self.again.answer_three(),
            ),
            (
                r"imported card CAM06_R5 into CAM04's deployment",
                lambda _s, _m: _pending(_PROTECTION),
            ),
            (r"has just imported card CAM06_R5", lambda _s, _m: self.later.import_split_visits()),
            (r"^the card holds no time-lapse photos$", _none),
            (
                r"nobody has answered its (\d+) sequences",
                lambda _s, m: self.later.no_answers(int(m[1])),
            ),
            (
                r"models' run on the card is at sequence (\d+)",
                lambda _s, m: self.later.run_in_progress(int(m[1])),
            ),
            (r"shared Drive holds the folder", lambda _s, _m: _pending(_PROVIDER_COPY)),
            (r"is importing the 40 cards", lambda _s, _m: _pending(_PROVIDER_COPY)),
            (
                r"imported on 3 November 2025 with 2,412 files in 702 sequences, many already",
                lambda _s, _m: self.later.import_answered(351),
            ),
            (
                r"control photos of the card read 15:12",
                lambda _s, _m: self.later.clock_an_hour_fast(),
            ),
            (r"^Greta is a coordinator$|matches station CAM03", _none),
            (
                r"is the last card of station CAM03",
                lambda _s, _m: setattr(self, "card", "CAM03_R4"),
            ),
            (r"holds 2,412 files that carry GPS", lambda _s, _m: self._last_card()),
            (r"one photo every 30 minutes", self._time_lapse),
            (r"deployment starts on 12 January 2026", lambda _s, _m: self._january()),
            (r"set the camera up on 10 January|restarted its file numbering", _none),
            (r"begins with 38 photos", self._early_photos),
            (r"^card (\w+) holds ([\d,]+) files$", self._plain_card),
            (r"six files of card", self._six_undated),
            (r"one video of card", self._cut_video),
            (r"has two cameras side by side", lambda _s, _m: self._two_cameras()),
            (r"212 files of card", self._foreign_files),
            (r"holds 58.4 GB", self._large_card),
            (
                r"has 21.7 GB free",
                lambda _s, _m: setattr(world.store, "free_bytes", int(21.7 * _GB)),
            ),
            (r"two files named 06120001.JPG", self._same_names),
            (r"120 files of card", self._other_deployment),
            (r"the SD card of CAM21 cracked", lambda _s, _m: setattr(self, "card", "CAM21_R1")),
            (r"deployment has no other card", _none),
            (r"gives the card on the office computer at 10:00$", lambda _s, _m: self._preview()),
            (
                r"on the office computer at 10:00 and on her field laptop at 10:01",
                lambda _s, _m: self._fresh_pair(),
            ),
            (r"^both computers copy the card at once$", _none),
            (r"[\d,]+ files\b|still copying card", self._half_card),
            (r"holds 3,150 photos of the deployment", lambda _s, _m: self._stopped_clock()),
            (r"wrote 214 photos at 1 January 2019", lambda _s, _m: self._same_time(214)),
            (r"revision of 15 July the technician changed", lambda _s, _m: self._revision()),
            (r"arrival photo reads 29 October 2025 at 10:58", lambda _s, _m: self._retrieval()),
            (r"carries no answer on the clock$", _none),
            (r"visit's form asked the two questions", lambda _s, _m: None),
            (
                r"visit says that the clock was wrong and showed 05:00",
                lambda _s, _m: self._clock_wrong_in_the_visit(),
            ),
            (r"camera UNIT 205 stands at station CAM07", lambda _s, _m: self._placed()),
            (r"clock restarts 5 hours behind", lambda _s, _m: self._clock_behind()),
            (r"camera writes 05:00 on its photo of them", lambda _s, _m: self._team_arrives()),
            (r"camera writes 10:03, the time typed", lambda _s, _m: self._control_photo()),
            (r"tolerance is (\d+) minutes", self._tolerance),
            (r"read as 12 May at 03:10 follows one read as 12 May at 07:55", self._jump_arranged),
            (r"swapped the card of UNIT 201", lambda _s, _m: self._card_in("CAM03_R5", v.swapped)),
            (r"^the camera keeps recording$|no card of the deployment's retrieval", _none),
            (r"an archive imported CAM03_R6", lambda _s, _m: v.retrieval_card_first()),
            (r"no visit of 2025 of camera UNIT 22", lambda _s, _m: v.no_visits()),
            (
                r"photos of card UNIT22_R1 end on",
                lambda _s, _m: self._card_in("UNIT22_R1", v.unit_22),
            ),
            (r"Epicollect holds four entries of the station", lambda _s, _m: v.entries()),
            (
                r"turned on a model for a field other than the species",
                lambda _s, _m: self.main.turn_on_the_species_model(),
            ),
            (r"card UNIT22_R2 sits in the same folder", lambda _s, _m: v.second_card()),
            (
                r"camera UNIT 216 was set up at the new station",
                lambda _s, _m: self.from_entries.unit_216(),
            ),
            (r"is importing card CAM12_R2", lambda _s, _m: self.deleted.given_importing()),
        ]

    def _recorded_card(self, step: Step, found: re.Match[str]) -> None:
        """Import CAM03_R3's 2,106 photos once, so that every file is recorded (UC-14 V2)."""
        del found
        self._add(step, _bursts(local(2025, 10, 20, 8, 0), [3] * 702, 400, gps=False))
        self.since = self.world.shell.clock.now()
        self.world.import_card(self.folder)
        self.world.shell.later()

    def _last_card(self) -> None:
        """Arrange 2,412 photos with GPS: 702 bursts, 400 seconds apart (UC-14 main)."""
        sizes = [4] * 306 + [3] * 396
        self.world.source.add_card(
            self.folder, _bursts(local(2025, 10, 20, 8, 0), sizes, 400, gps=True)
        )

    def _time_lapse(self, step: Step, found: re.Match[str]) -> None:
        """Arrange 2,016 photos, one every 30 minutes, in a period wide enough to hold them."""
        del found
        self.world.reads.deployment = deployment_view(
            Interval(dt.datetime(2025, 9, 1, tzinfo=dt.UTC), RETRIEVED_AT)
        )
        self._add(step, burst(local(2025, 9, 20, 8, 0), [1800] * 2015))

    def _january(self) -> None:
        """Start the deployment on 12 January 2026, with a retrieval in March."""
        start = dt.datetime(2026, 1, 12, 5, 0, tzinfo=dt.UTC)
        self.world.reads.deployment = deployment_view(Interval(start, None))
        self.world.reads.visit = self.world.reads.visit.model_copy(
            update={"moment": dt.datetime(2026, 3, 2, 15, 0, tzinfo=dt.UTC)}
        )

    def _early_photos(self, step: Step, found: re.Match[str]) -> None:
        """Arrange 38 photos on 10 and 11 January, one an hour, then 20 photos in February."""
        del found
        early = burst(local(2026, 1, 10, 9, 0), [3600] * 37)
        later = burst(local(2026, 2, 1, 9, 0), [600] * 19)
        self._add(step, early | {k.replace("100MEDIA", "101MEDIA"): v for k, v in later.items()})

    def _plain_card(self, step: Step, found: re.Match[str]) -> None:
        """Arrange a card of photos ten seconds apart."""
        self._add(step, burst(FIRST_PHOTO, [10] * (_count(found[2]) - 1)))

    def _half_card(self, step: Step, found: re.Match[str]) -> None:
        """Arrange half a card, or the card being copied, for the cancel flows (V6, V15)."""
        del found
        files = re.search(r"([\d,]+) files", step.text)
        count = _count(files[1]) if files is not None else 10
        self._add(step, burst(FIRST_PHOTO, [10] * (count - 1)))

    def _six_undated(self, step: Step, found: re.Match[str]) -> None:
        """Arrange 20 dated photos and six whose metadata holds no time (UC-14 E5)."""
        del found
        files = burst(FIRST_PHOTO, [60] * 19)
        for number in range(6):
            files[f"DCIM/101MEDIA/IMG_{number + 1:04d}.JPG"] = _undated(FIRST_PHOTO)
        self._add(step, files)

    def _cut_video(self, step: Step, found: re.Match[str]) -> None:
        """Arrange three photos and a clip cut between two packets (UC-14 E6)."""
        del found
        content = indexed_first_mp4(self.world.folder / "clip.mp4")
        position, _ = video_packets(content)[15]
        files = burst(FIRST_PHOTO, [60, 60])
        files["DCIM/100MEDIA/MOV_0004.MP4"] = content[:position]
        self._add(step, files)

    def _two_cameras(self) -> None:
        """Give the station a second camera, with a deployment of its own (UC-14 E7)."""
        reads = self.world.reads
        reads.deployments[OTHER_DEPLOYMENT] = deployment_view()
        reads.cameras[OTHER_DEPLOYMENT] = CameraTags(MAKE, MODEL, _SECOND_SERIAL)

    def _foreign_files(self, step: Step, found: re.Match[str]) -> None:
        """Arrange 20 photos of the deployment's camera and 212 of the second camera."""
        del found
        files = burst(FIRST_PHOTO, [60] * 19)
        for number in range(212):
            taken = FIRST_PHOTO + dt.timedelta(hours=2, seconds=60 * number)
            files[f"DCIM/101MEDIA/IMG_{number + 1:04d}.JPG"] = jpeg(taken, serial=_SECOND_SERIAL)
        self._add(step, files)

    def _large_card(self, step: Step, found: re.Match[str]) -> None:
        """Arrange four photos that weigh 58.4 GB together, as the fake's sizes say."""
        del found
        self._add(step, burst(FIRST_PHOTO, [60] * 3))
        self.world.source.file_sizes[self.folder] = int(58.4 * _GB) // 4

    def _same_names(self, step: Step, found: re.Match[str]) -> None:
        """Arrange two files named 06120001.JPG, a day apart, in two folders (UC-14 E10)."""
        del found
        self._add(
            step,
            {
                "DCIM/100MEDIA/06120001.JPG": jpeg(FIRST_PHOTO - dt.timedelta(days=1)),
                "DCIM/101MEDIA/06120001.JPG": jpeg(FIRST_PHOTO),
            },
        )

    def _other_deployment(self, step: Step, found: re.Match[str]) -> None:
        """Import 120 files of the card under CAM04's deployment from an earlier card (E11)."""
        del found
        reads = self.world.reads
        reads.deployments[OTHER_DEPLOYMENT] = deployment_view().model_copy(update={"code": "CAM04"})
        reads.surveys[OTHER_DEPLOYMENT] = "Survey 2026"
        shared = burst(FIRST_PHOTO, [60] * 119)
        self.world.source.add_card("/cards/CAM04_R3", shared)
        self.world.import_card(
            "/cards/CAM04_R3",
            file_placements=tuple(
                FilePlacement(file=f, deployment=OTHER_DEPLOYMENT) for f in shared
            ),
        )
        own = burst(FIRST_PHOTO + dt.timedelta(hours=3), [60] * 29)
        self._add(step, shared | {k.replace("100MEDIA", "101MEDIA"): v for k, v in own.items()})

    def _visit(self, visit: VisitId, action: VisitAction, typed: dt.datetime) -> None:
        """Keep a visit in the Field register at the local time typed in it."""
        self.world.reads.visits[visit] = field_visit(action, typed)
        # The import asks for the visit of an answered arrival photo by its identifier.
        self.world.reads.identified[visit] = card_visit(visit, self.world.reads.visits[visit])

    def _takes_card_out(self, visit: VisitId) -> None:
        """Make a visit the one that took the card out (UC-14 main.2)."""
        self.world.reads.visit = card_visit(visit, self.world.reads.visits[visit])

    def _entry_photo(self, visit: VisitId, shown: dt.datetime, number: int) -> None:
        """Attach a control photo to a visit's entry, as the field form does (D-363)."""
        offer = ControlPhotoOffer(
            control_photo=MediaId(uuid.UUID(int=60 + number)),
            source=ControlPhotoSource.VISIT_ENTRY,
            visit=visit,
            time_shown=shown.replace(tzinfo=OFFSET),
        )
        self.world.reads.entry_photos.append(offer)

    def _add_photos(self, *times: dt.datetime) -> None:
        """Add photos to the card of the clock's flows and give the card folder its files."""
        self.card = _CLOCK_CARD
        self.clock_card.add(*times)
        self.world.source.add_card(self.folder, self.clock_card.files)

    def _stopped_clock(self) -> None:
        """Start the card of E4: the placement's photo and 1,615 photos an hour apart to May."""
        self.world.reads.deployment = deployment_view(
            Interval(
                local(2025, 3, 4, 9, 0).replace(tzinfo=OFFSET),
                local(2025, 10, 29, 12, 0).replace(tzinfo=OFFSET),
            )
        )
        self._visit(PLACEMENT, VisitAction.PLACEMENT, local(2025, 3, 4, 9, 15))
        self._entry_photo(PLACEMENT, local(2025, 3, 4, 9, 15), 1)
        self._add_photos(local(2025, 3, 4, 9, 15), *every(local(2025, 3, 4, 10, 0), _HOUR, 1615))

    def _same_time(self, count: int) -> None:
        """Add photos that a stopped clock dated at 1 January 2019, 00:00 (UC-14 E4)."""
        self._add_photos(*[local(2019, 1, 1)] * count)

    def _revision(self) -> None:
        """Add the revision of 15 July with its control photo and 1,317 photos after it."""
        self._visit(REVISION, VisitAction.REVISION, local(2025, 7, 15, 10, 0))
        self._entry_photo(REVISION, local(2025, 7, 15, 10, 2), 2)
        later = every(local(2025, 7, 15, 12, 0), dt.timedelta(minutes=100), 1317)
        self._add_photos(local(2025, 7, 15, 10, 2), *later)

    def _retrieval(self) -> None:
        """Add the retrieval of 29 October, its arrival photo at 10:58 and its control photo."""
        self._visit(RETRIEVAL, VisitAction.RETRIEVAL, local(2025, 10, 29, 11, 0))
        self._takes_card_out(RETRIEVAL)
        self._add_photos(local(2025, 10, 29, 10, 58), local(2025, 10, 29, 11, 2))

    def _placed(self) -> None:
        """Start the card of E19: a deployment from 4 March 2025 and its placement's photo."""
        start = local(2025, 3, 4, 9, 0).replace(tzinfo=OFFSET)
        self.world.reads.deployment = deployment_view(Interval(start, None))
        self._visit(PLACEMENT, VisitAction.PLACEMENT, local(2025, 3, 4, 9, 15))
        # The placement's entry holds its control photo, which shows no error (D-363).
        self._entry_photo(PLACEMENT, local(2025, 3, 4, 9, 15), 1)
        self._add_photos(local(2025, 3, 4, 9, 15))

    def _clock_behind(self) -> None:
        """Add photos six hours apart: right up to 12 May 07:55, then 5 hours behind from 03:10."""
        step = 6 * _HOUR
        right = every(local(2025, 5, 12, 7, 55) - step * 270, step, 271)
        self._add_photos(*right, *every(local(2025, 5, 12, 3, 10), step, 257))

    def _team_arrives(self) -> None:
        """Add the revision of 15 July at 10:00, the card's visit, and its photo read as 05:00."""
        self._visit(REVISION, VisitAction.REVISION, local(2025, 7, 15, 10, 0))
        self._takes_card_out(REVISION)
        self._add_photos(local(2025, 7, 15, 5, 0))

    def _control_photo(self) -> None:
        """Add the control photo, which the camera dates 10:03 once the clock is set."""
        self._add_photos(local(2025, 7, 15, 10, 3))

    def _tolerance(self, step: Step, found: re.Match[str]) -> None:
        """Set the organisation's tolerance for a clock on arrival (UC-14 main.2)."""
        del step
        self.world.reads.tolerance = dt.timedelta(minutes=int(found[1]))

    def _jump_arranged(self, step: Step, found: re.Match[str]) -> None:
        """Check that the photos of the restart hold the step back that the Given names."""
        del step, found
        paths = list(self.clock_card.times)
        after = paths.index(self.clock_card.path_at(local(2025, 5, 12, 3, 10)))
        assert self.clock_card.times[paths[after - 1]] == local(2025, 5, 12, 7, 55)

    def _preview(self, request: CardImportRequest | None = None) -> CardImportPreview:
        """Read the preview of the card, with the request given or the plain one."""
        self.request = request or self.request or plain_request(self.folder)
        self.preview = self.world.service.get_card_import_preview(
            self.world.coordinator, self.request
        )
        return self.preview

    def when(self, step: Step) -> None:
        """Act as the step says: give the card, answer, import it, or cancel it."""
        if step.flow in RESTORE_FLOWS:
            self.restores.when(step)
            return
        text = step.text
        for pattern, act in self._whens():
            if re.search(pattern, text) is not None:
                act(step)
                return
        message = f"the binding of UC-14 has no When for «{text}»"
        raise AssertionError(message)

    def _whens(self) -> list[tuple[str, Callable[[Step], object]]]:
        """Give each pattern of a When step with what it does."""
        world, v = self.world, self.visits
        return [
            (r"deletes CAM12's deployment", lambda _: self.deleted.delete()),
            (r"restores the deployment$", lambda _: self.deleted.restore()),
            (r"^Greta confirms again$", lambda _: self.deleted.confirm_again()),
            (r"Greta cancels the import in Follow background work", self._cancel_at),
            (
                r"deer's visits are split into two sequences each and gives 60 seconds",
                lambda _: self.later.regroup(60),
            ),
            (
                r"opens the time correction from its control photos",
                lambda _: self.later.open_correction(),
            ),
            (
                r"gives the control photos' real time from the field form",
                lambda _: self.later.give_real_time(),
            ),
            (
                r"gives card CAM03_R4 with the grouping interval of 30 seconds",
                lambda _: self._preview(),
            ),
            (r"keeps 30 seconds and confirms the import", self._confirm),
            (r"says its files are time-lapse photos", lambda _: self._import_time_lapse()),
            (r"types 0 seconds", lambda _: self._interval(0)),
            (r"types 30 seconds", lambda _: self._interval(30)),
            (
                r"says the photos belong to this deployment and corrects its start",
                lambda _: self._start_earlier(),
            ),
            (r"the card reader comes loose after 1,206 files", lambda _: self._loose_reader()),
            (
                r"leaves the six files out",
                lambda _: world.import_card(
                    self.folder, files_without_time=FilesWithoutTimeChoice.LEAVE_OUT
                ),
            ),
            (
                r"says they belong to the second camera's deployment",
                lambda _: self._place_foreign(),
            ),
            (r"^Greta leaves them out$", lambda _: self._leave_out_held()),
            (r"inserts the card|tries another reader", lambda _: self._insert()),
            (
                r"ends UNIT 211's deployment without media",
                lambda _: self.from_entries.end_without_media(),
            ),
            (r"on her field laptop at 10:01", lambda _: self._laptop_gives()),
            (
                r"^Greta confirms on the laptop$",
                lambda _: self._both().import_at_once(self.folder, office_files=1200),
            ),
            (
                r"Greta cancels the office import",
                lambda _: self._both().cancel_office_while_laptop_copies(
                    self.folder, sent=400, cancelled_at=600, discard_reaches_laptop_at=1500
                ),
            ),
            (r"gives card CAM03_R3 again$", lambda _: self._give_recorded()),
            (r"gives card CAM05_R4 again$", lambda _: self.again.give_again()),
            (r"^Greta confirms$", self._confirm),
            (
                r"moves the card's media to CAM06's deployment",
                lambda _: self.later.select_to_move(),
            ),
            (
                r"tries to regroup card CAM13_R4 with (\d+) seconds",
                self._regroup_refused,
            ),
            (r"^Greta cancels the import$", _none_step),
            (r"Greta gives the card again$", self._give_again),
            (r"imports card CAM04_R6", lambda _: self._import_refused()),
            (r"imports card CAM20_R4|imports the card$", lambda _: self._import_dated()),
            (r"imports card (CAM13_R1|CAM07_R4|CAM06_R4)", _none_step),
            (r"imports card CAM07_R3$", lambda _: self._check_clock()),
            (r"picks on the card the team's photos", lambda _: self._pick_controls()),
            (r"gives their real times from the field form", lambda _: self._give_real_times()),
            (r"confirms the visit and the import", lambda _: self._confirm_her_answers()),
            (r"^Greta says yes$", lambda _: self._say_yes()),
            (r"sees that the folder holds only half the card and cancels", _none_step),
            (r" starts the import of ", lambda _: self._preview()),
            (r"imports card CAM03_R5$", lambda _: v.import_at_revision(self.folder)),
            (r"imports card UNIT22_R1 from her", lambda _: v.no_visit_found(self.folder)),
            (r"maps the folder once to station", lambda _: v.map_to_hollow_creek(self.folder)),
            (r"imports card CAM15_R1 of UNIT 216", lambda _: self._nothing_proposed()),
        ]

    def _nothing_proposed(self) -> None:
        """Give CAM15's card, which finds no visit, and register its deployment by hand (V11)."""
        self.visits.no_visit_found("/cards/CAM15_R1")
        self.from_entries.register_herself()

    def _media_and_sequences_shown(self) -> bool:
        """Tell whether the result shows the card's media, sequences and ended deployment."""
        world = self.world
        result = world.service.get_card_import_result(
            world.coordinator, self.folder, self._shown().visit.visit
        )
        return (result.media_recorded, result.sequence_count, result.deployment_state) == (
            2412,
            702,
            DeploymentState.INGESTED,
        )

    def _night_share_shown(self) -> bool:
        """Tell whether the result shows the share that the station's place gives the media."""
        world = self.world
        result = world.service.get_card_import_result(
            world.coordinator, self.folder, self._shown().visit.visit
        )
        marks = [
            is_night_at(dt.datetime.fromisoformat(row.timestamp), CAM03_PLACE)
            for row in world.card_media()
        ]
        # Each record carries its mark, so every role reads the same figure.
        sent = [r.body["is_night"] for r in world.outbox.waiting.made if r.type == "CardMedium"]
        return result.night_share == sum(marks) / len(marks) > 0 and len(sent) >= len(marks)

    def _corrected(self) -> TimeCorrectionResult:
        """Read what the correction of the card's clock gave (UC-14 V14.3)."""
        card = CardId(uuid.UUID(self.world.cards()[0].id))
        return self.world.service.get_time_correction_result(self.world.coordinator, card)

    def _night_measured_again(self) -> bool:
        """Tell whether each medium's mark follows its corrected time (UC-14 V14.3)."""
        rows = self.world.card_media()
        corrected = [
            is_night_at(dt.datetime.fromisoformat(row.timestamp), CAM03_PLACE) for row in rows
        ]
        camera = [
            is_night_at(dt.datetime.fromisoformat(row.camera_timestamp), CAM03_PLACE)
            for row in rows
        ]
        return (
            [bool(row.is_night) for row in rows] == corrected
            and corrected != camera
            and self._corrected().night_share == sum(corrected) / len(corrected)
        )

    def _cancel_at(self, step: Step) -> None:
        """Cancel the import at the file that the step names, then start it (UC-14 V15)."""
        found = re.search(r"at file (\d+)", step.text)
        assert found is not None
        self.world.cancel_import_at(int(found[1]))
        self.world.import_card(self.folder)

    def _give_recorded(self) -> None:
        """Give the recorded card again: the preview shows its files and records nothing (V2.1)."""
        self._preview()
        self.before = self.world.snapshot()

    def _give_again(self, step: Step) -> None:
        """Give the card again: E3 imports it with the reader back in place, V15 previews."""
        del step
        if self.card != "CAM07_R5":
            self._preview()
            return
        self.world.store.spoiled.clear()
        self.again.copied = self.world.store.copied
        self.world.import_card(self.folder)

    def _cut_short(self) -> None:
        """Import card CAM05_R4 with 37 copies spoiled and 12 photos not yet on it (UC-14 V1)."""
        self.card = "CAM05_R4"
        self.again.import_cut_short()

    def _import_time_lapse(self) -> None:
        """Preview and import the card as time-lapse photos, which take no interval (V4.1)."""
        self._preview(plain_request(self.folder, grouping_interval=None, time_lapse=True))
        self.world.import_card(self.folder, grouping_interval=None, time_lapse=True)

    def _interval(self, seconds: int) -> None:
        """Keep the check of the interval that she typed (UC-14 E9.1)."""
        check = self.world.service.get_grouping_interval_check(
            self.world.coordinator, dt.timedelta(seconds=seconds)
        )
        self.checks.append(check.valid and check.minimum_exclusive == dt.timedelta(0))

    def _start_earlier(self) -> None:
        """Move the deployment's start to the setup of 10 January, as the register's edit does."""
        start = dt.datetime(2026, 1, 10, 5, 0, tzinfo=dt.UTC)
        self.world.reads.deployment = deployment_view(Interval(start, None))

    def _loose_reader(self) -> None:
        """Import the card while 55 copies fail their check and the reader comes loose at 1,206."""
        store = self.world.store
        store.spoiled = {f"DCIM/100MEDIA/IMG_{n:04d}.JPG" for n in range(1, 1206, 22)}

        def loosen(copied: int) -> None:
            if copied == 1206:
                message = "the card reader came loose"
                raise OSError(message)

        store.after_copy = loosen
        with suppress(OSError):
            self.world.import_card(self.folder)
        store.after_copy = None

    def _place_foreign(self) -> None:
        """Place the files of the second camera in its deployment and read the card again."""
        files = self.world.service.list_files_of_other_camera(
            self.world.coordinator, self.folder, DEPLOYMENT
        )
        placements = tuple(FilePlacement(file=f.file, deployment=OTHER_DEPLOYMENT) for f in files)
        self.request = plain_request(self.folder, file_placements=placements)

    def _leave_out_held(self) -> None:
        """Leave out the files that another deployment holds (UC-14 E11.2)."""
        held = self.world.service.list_files_in_other_deployment(
            self.world.coordinator, self.folder
        )
        fingerprints = {
            str(f.fingerprint)
            for f in self.world.source.files(self.folder).files
            if f.file in {h.file.file for h in held}
        }
        self.request = plain_request(self.folder, excluded_files=frozenset(fingerprints))

    def _insert(self) -> None:
        """Read why the card cannot be read, and try the import, which fails (UC-14 E18).

        The import refuses the folder that it cannot read at its confirmation, and the shell's
        list shows the task as failed (MR13 in docs/design/media.md).
        """
        self.reading.append(
            self.world.service.get_card_reading_problem(self.world.coordinator, self.folder).reason
        )
        with suppress(InvalidInputError):
            self.world.import_card(self.folder)

    def _import_refused(self) -> None:
        """Try the import of a card too large for this computer, which refuses it (UC-14 E8)."""
        with suppress(Exception):
            self.world.import_card(self.folder)

    def _import_dated(self) -> None:
        """Import the card with its dated files (UC-14 E6, E10).

        The card of E5 waits for her answer on its files without a time, which a later step
        gives, so its first step imports nothing.
        """
        if self.card == _CLOCK_CARD:
            self._check_clock()
        elif self.card != "CAM20_R5":
            self.world.import_card(self.folder)

    def _check_clock(self) -> None:
        """Read the card as step 2 shows it, which sends a card with a clock question to E4."""
        self._preview()

    def _pick_controls(self) -> None:
        """Pick on the card the photos of the placement, the revision and the retrieval (E4.1)."""
        picked = [
            self.clock_card.path_at(local(2025, 3, 4, 9, 15)),
            self.clock_card.path_at(local(2025, 7, 15, 10, 2)),
            self.clock_card.path_at(local(2025, 10, 29, 11, 2)),
        ]
        controls = tuple(ControlPhotoTime(control_photo=path, real_time=None) for path in picked)
        self.request = plain_request(self.folder, control_photo_times=controls)

    def _say_yes(self) -> None:
        """Say that the arrival photo shows the team arriving, and read the card again (E19.2)."""
        # The control photos that she picked before stay in her request (E4.1). In E19 the
        # visits' entries offer them, and her times of the placement's and the revision's
        # control photos are what correct the files (E19.3).
        picked = self.request.control_photo_times if self.request else ()
        if self.card == _CLOCK_CARD and not picked:
            picked = self._times_of(local(2025, 3, 4, 9, 15), local(2025, 7, 15, 10, 3))
        request = plain_request(self.folder, control_photo_times=picked)
        question = self.world.service.get_arrival_photo_question(self.world.coordinator, request)
        answer = ArrivalPhotoAnswer(
            visit=question.visit, arrival_photo=question.arrival_photo, shows_team_arriving=True
        )
        self._preview(request.model_copy(update={"arrival_photo_answers": (answer,)}))

    def _confirm(self, step: Step) -> None:
        """Confirm what she was shown: the move of UC-14 V12, or else the import."""
        if step.flow == "V11":
            self.from_entries.register_proposed()
        elif step.flow == "main":
            self.world.import_card(self.folder)
            self.main.after_the_import()
            # The Field register turns an ended deployment Ingested when the card's record arrives
            # (tests/integration/field_register/test_register_from_entries.py); the fake does not.
            reads = self.world.reads
            reads.deployment = reads.deployment.model_copy(
                update={"state": DeploymentState.INGESTED}
            )
        elif step.flow == "V12":
            self.later.confirm_move()
        else:
            self.world.import_card(self.folder)

    def _regroup_refused(self, step: Step) -> None:
        """Try the regrouping that the answers block, keeping what it must leave (UC-14 E12)."""
        self.before = self.world.snapshot()
        found = re.search(r"with (\d+) seconds", step.text)
        assert found is not None, "the step names the interval"
        self.later.refuse_regroup("CAM13_R4", int(found[1]))

    def then(self, step: Step) -> bool:
        """Tell whether the step's claim holds, reading through the queries and the rows."""
        if step.flow in RESTORE_FLOWS:
            return self.restores.then(step)
        text = step.text
        for pattern, claim in self._thens():
            found = re.search(pattern, text)
            if found is not None:
                return claim(found)
        message = f"the binding of UC-14 has no Then for «{text}»"
        raise AssertionError(message)

    def _thens(self) -> list[tuple[str, Callable[[re.Match[str]], bool]]]:
        """Give each pattern of a Then step with the claim it reads."""
        world, service, me = self.world, self.world.service, self.world.coordinator
        v = self.visits
        return [
            (r"visit is that revision, which kept", lambda _: v.revision_holds_card(self.folder)),
            (r"^PACHA shows the media and their sequences$", lambda _: v.media_shown(self.folder)),
            (r"^the deployment is (Active|Ingested)\b", v.state_after),
            (
                r"matches no station by the project's pattern",
                lambda _: v.folder_unmatched(self.folder),
            ),
            (r"^PACHA keeps the mapping$", lambda _: v.mapping_kept(self.folder)),
            (
                r"proposes the whole deployment from Epicollect",
                lambda _: self.from_entries.proposed_from_entries(),
            ),
            (
                r"records the deployment with its visits",
                lambda _: self.from_entries.recorded_with_visits(),
            ),
            (
                r"goes to the revision of 28 March",
                lambda _: self.from_entries.card_goes_to(self.folder, dt.date(2025, 3, 28)),
            ),
            (
                r"finds the revision of 7 May by itself",
                lambda _: self.from_entries.second_card_goes_to(dt.date(2025, 5, 7)),
            ),
            (r"^PACHA finds nothing to propose$", lambda _: self.from_entries.nothing_to_propose()),
            (
                r"registers the card's deployment herself",
                lambda _: self.from_entries.registered_herself(),
            ),
            (r"every file is already recorded, since", lambda _: self._all_recorded()),
            *self._copy_again_thens(),
            (
                r"shows the sequences regrouped, (\d+) now",
                lambda m: self.later.regrouped(int(m[1])),
            ),
            (
                r"models' run restarts on the (\d+) new sequences",
                lambda m: self.later.run_restarted(int(m[1])),
            ),
            (
                r"moves the card's ([\d,]+) files back one hour and keeps the camera's times",
                lambda m: self.later.moved_back(_count(m[1])),
            ),
            (
                r"measures the card's share of night media again",
                lambda _: self._night_measured_again(),
            ),
            (r"nights as worked without data", lambda _: self.from_entries.worked_without_data()),
            (r"^nothing changes$", lambda _: self.world.snapshot() == self.before),
            (
                r"lists the (\d+) sequences that carry answers",
                lambda m: self.later.answered_listed("CAM13_R4", int(m[1])),
            ),
            (
                r"says that (\d+) sequences carry answers and (\d+) sit in an open batch",
                lambda m: self.later.warned(int(m[1]), int(m[2])),
            ),
            (
                r"makes station CAM06 protected before the move shows, so",
                lambda _: _pending_claim(_MOVE_RESULT),
            ),
            (
                r"^PACHA copies nothing$",
                lambda _: not world.store.copies and not world.card_media(),
            ),
            (
                r"nothing of the card reaches the cloud store",
                lambda _: not world.outbox.waiting.made,
            ),
            (
                r"deployment and visits stay as they were",
                lambda _: (
                    world.reads.deployment == self.deployment and world.reads.visit == self.visit
                ),
            ),
            (r"PACHA discards the card whole: it removes the (\d+) files", self._discarded),
            (r"^PACHA copies the card from the start$", lambda _: self._fresh_preview()),
            (
                r"shows the card's visit and the retrieval that took it out",
                lambda _: self._shown().visit.visit == RETRIEVAL,
            ),
            (
                r"holds 2,412 files that carry GPS coordinates, with the period",
                lambda _: self._shown().file_count == 2412 and self._shown().carries_gps,
            ),
            (
                r"no file falls outside the deployment's period and no file is already imported",
                lambda _: (
                    self._shown().files_outside_period == 0
                    and self._shown().files_already_imported == 0
                ),
            ),
            (
                r"^PACHA shows 702 sequences at 30 seconds$",
                lambda _: self._shown().sequence_count == 702,
            ),
            (
                r"PACHA suggests 60 seconds",
                lambda _: self._shown().suggested_interval == dt.timedelta(seconds=60),
            ),
            (
                r"copies and checks the files, recording each file as it copies it",
                lambda _: sum(r.file_state == FileState.AVAILABLE for r in world.media()) == 2412,
            ),
            (
                r"originals go only to the coordinators' folder",
                lambda _: self.main.originals_only_to_the_coordinators(),
            ),
            (
                r"receives copies without the GPS tags",
                lambda _: self.main.shared_copies_without_tags(),
            ),
            (
                r"702 sequences keep their grouping",
                lambda _: len({m.sequence for m in world.card_media()}) == 702,
            ),
            (r"checks the card again", lambda _: self._corrected().media_redated == 2412),
            (
                r"card stays at its retrieval",
                lambda _: (
                    (self._corrected().card_visit.visit, self._corrected().visit_changed)
                    == (RETRIEVAL, False)
                ),
            ),
            (
                r"^no file falls outside the deployment's period$",
                lambda _: self._corrected().files_outside_period == 0,
            ),
            (r"shows the media, their 702 sequences", lambda _: self._media_and_sequences_shown()),
            (r"measured from CAM03's generalised position", lambda _: self._night_share_shown()),
            (r"are classifying the card's 702 sequences", lambda _: self.main.classifying(702)),
            (r"no other field's model runs", lambda _: self.main.only_the_species_model()),
            (
                r"leaves the grouping interval empty",
                lambda _: (
                    self._shown().grouping_interval is None
                    and all(c.grouping_interval is None for c in world.cards())
                ),
            ),
            (
                r"makes each of the 2,016 photos a sequence of its own",
                lambda _: len(world.sequences()) == len(world.card_media()) == 2016,
            ),
            (
                r"treat each of those sequences as any sequence",
                lambda _: all(not s.withdrawn and not s.incomplete for s in world.sequences()),
            ),
            (
                r"PACHA shows the 38 photos with their times as outside",
                lambda _: len(service.list_files_outside_period(me, self.folder, DEPLOYMENT)) == 38,
            ),
            (
                r"treats their times as confirmed, since they are the card's first photos",
                lambda _: len(service.list_files_outside_period(me, self.folder, DEPLOYMENT)) == 38,
            ),
            (
                r"what it read again, with no file outside the period",
                lambda _: (
                    self._preview().files_outside_period == 0
                    and self._shown().visit.visit == RETRIEVAL
                ),
            ),
            (
                r"PACHA shows 1,150 files that passed their check",
                lambda _: self._result().media_copied == 1150,
            ),
            (
                r"56 files that arrived unchecked, marked unverified",
                lambda _: len(self._result().unverified_files) == 56,
            ),
            (
                r"PACHA shows the 930 missing files",
                lambda _: len(self._result().missing_files) == 930,
            ),
            (r"^the import fails$", lambda _: self._last_import_failed()),
            (
                r"^PACHA lists the six files$",
                lambda _: len(service.list_files_without_time(me, self.folder)) == 6,
            ),
            (
                r"leaves the six files on the card and records none of them",
                lambda _: (
                    len(world.source.files(self.folder).files) == 26
                    and len(world.card_media()) == 20
                ),
            ),
            (r"^PACHA imports the other files$", lambda _: len(world.card_media()) == 20),
            (
                r"lists the six files in the result of the import",
                lambda _: len(self._result().files_left_out) == 6,
            ),
            (
                r"result of the import with that video marked unreadable",
                lambda _: len(self._result().unreadable_videos) == 1,
            ),
            (
                r"the file ends before its last frame",
                lambda _: (
                    self._result().unreadable_videos[0].reason
                    is UnreadableReason.ENDS_BEFORE_LAST_FRAME
                ),
            ),
            (
                r"keeps the video as a medium of the deployment",
                lambda _: any(
                    r.file_name == "MOV_0004.MP4" and r.deployment == str(DEPLOYMENT)
                    for r in world.card_media()
                ),
            ),
            (
                r"enters no batch until it is repaired",
                lambda _: world.media_by_name()["MOV_0004.MP4"].file_state == FileState.UNREADABLE,
            ),
            (
                r"PACHA shows the 212 files of the second camera",
                lambda _: (
                    len(service.list_files_of_other_camera(me, self.folder, DEPLOYMENT)) == 212
                ),
            ),
            (
                r"reads the card again with the 212 files placed there",
                lambda _: (
                    self._preview().file_count == 232
                    and self.request is not None
                    and len(self.request.file_placements) == 212
                ),
            ),
            (
                r"says the card's size, 58.4 GB, and the free space, 21.7 GB",
                lambda _: self._space(),
            ),
            (r"interval must be more than 0 seconds", lambda _: self._checked(0, expected=False)),
            (r"PACHA accepts the interval", lambda _: self._checked(30, expected=True)),
            (
                r"shows both files, told apart by their times and content",
                lambda _: self._same_name_shown(),
            ),
            (r"^PACHA imports both files$", lambda _: self._result().media_recorded == 2),
            (r"shows the 120 files with CAM04's deployment", lambda _: self._held_elsewhere()),
            (
                r"what it read again, without the 120 files",
                lambda _: (
                    self._preview().file_count == 30 and self._shown().files_already_imported == 0
                ),
            ),
            (r"PACHA says the card cannot be read", lambda _: self._unreadable()),
            (r"laptop shows the deployment as it is now", lambda _: self.deleted.shows_deleted()),
            (
                r"returns to the card's visit and what it read",
                lambda _: self.deleted.returns_to_the_card(),
            ),
            (r"recorded stay with CAM12's restored", lambda _: self.deleted.recorded_stay()),
            (r"goes on with the rest of the files", lambda _: self.deleted.goes_on()),
            (r"times leave the deployment's period: the 214 photos", lambda _: self._jumped(214)),
            (r"offers the control photos of the visits' Epicollect", lambda _: self._offered()),
            # The three control photos that she picked, and the photo of the team arriving.
            (
                r"marks those photos camera setup",
                lambda _: self._marked(
                    local(2025, 3, 4, 9, 15),
                    local(2025, 7, 15, 10, 2),
                    local(2025, 10, 29, 11, 2),
                ),
            ),
            (r"marks the photo camera setup", lambda _: self._marked(local(2025, 7, 15, 5, 0))),
            *self._clock_thens(),
            *self._shared_thens(),
            (r"read as 05:00, beside the visit's 10:00", lambda _: self._asked_about_arrival()),
            (r"asks whether that photo shows the team arriving", lambda _: self._waits_for_her()),
        ]

    def _copy_again_thens(self) -> list[tuple[str, Callable[[re.Match[str]], bool]]]:
        """Give the claims of UC-14 V1 and of E3's repeated import, which copy files again."""
        again = self.again
        return [
            (
                r"lists the (\d+) files whose earlier copy failed or is missing",
                lambda m: again.listed(int(m[1])),
            ),
            (r"^PACHA copies only those (\d+) files$", lambda m: again.copied_only(int(m[1]))),
            (
                r"copies only the (\d+) unverified files and the ([\d,]+) missing files",
                lambda m: again.copied_only(int(m[1]) + _count(m[2])),
            ),
            (
                r"shows the (\d+) files replaced and the (\d+) files added",
                lambda m: again.replaced_and_added(int(m[1]), int(m[2])),
            ),
            (
                r"^(\d+) of the \d+ added files join the existing sequences",
                lambda m: again.joined(int(m[1])),
            ),
            (r"^(\d+) added file starts a sequence of its own", lambda m: again.opened(int(m[1]))),
            (r"^PACHA joins no two sequences$", lambda _: again.none_joined()),
            (
                r"names the (\d+) sequences that gained or changed photos and the new one",
                lambda m: again.named(int(m[1])),
            ),
            (
                r"carry answers go to the experts for a look",
                lambda _: _pending_claim(_EXPERTS_LOOK),
            ),
        ]

    def _all_recorded(self) -> bool:
        """Check that every file shows as recorded, since the earlier import (UC-14 V2.1)."""
        world = self.world
        count = world.service.count_files_already_imported(world.coordinator, self.folder)
        since = min(dt.datetime.fromisoformat(str(row.imported_at)) for row in world.media())
        shown = self._shown().files_already_imported
        return count == shown == len(self.files) == _count("2,106") and since == self.since

    def _shared_thens(self) -> list[tuple[str, Callable[[re.Match[str]], bool]]]:
        """Give the claims of UC-14 E16, which read both computers."""
        claims = SharedClaims(self._both, lambda: self.folder)
        return [
            (
                r"laptop shows none of the 1,980 files already imported",
                lambda _: (
                    self.laptop_preview is not None
                    and self.laptop_preview.files_already_imported == 0
                    and self.laptop_preview.file_count == 1980
                ),
            ),
            (r"each recording each file as it copies it", lambda _: claims.split(1200, 780)),
            (r"laptop meets the 1,200 files", lambda _: claims.split(1200, 780)),
            (r"shows those files by their fingerprints", lambda _: claims.shown_from_office()),
            (r"records none of them twice and goes on", lambda _: claims.split(1200, 780)),
            (r"records the card's last file", lambda _: claims.laptop_recorded_last()),
            (r"laptop alone groups the 1,980 files", lambda _: claims.laptop_alone_grouped()),
            (r"both computers show the result of the import", lambda _: claims.both_show()),
            (r"each of the 1,980 files is recorded once", lambda _: claims.recorded_once()),
            (r"office computer removes the files it copied", lambda _: claims.office_discarded()),
            (r"laptop also copies the files it had skipped", lambda _: claims.laptop_copied_all()),
        ]

    def _second_import(self) -> list[CardMediumRow]:
        """Give the media of her answers' import, made once for each set of answers."""
        assert self.request is not None
        if self.second is None or self.second[0] != self.request:
            rows = imported_on_a_second_computer(
                self.world, self.folder, self.clock_card, self.request
            )
            self.second = (self.request, rows)
        return self.second[1]

    def _marked(self, *taken: dt.datetime) -> bool:
        """Tell whether the import of her answers marks the photos camera setup (E4.1, E19.3)."""
        marked = {row.file_name for row in self._second_import() if row.marked_camera_setup}
        return {PurePosixPath(self.clock_card.path_at(each)).name for each in taken} <= marked

    def _give_real_times(self) -> None:
        """Give the times of the field form, each the time that its photo shows (UC-14 E4.1)."""
        times = (
            local(2025, 3, 4, 9, 15),
            local(2025, 7, 15, 10, 2),
            local(2025, 10, 29, 11, 2),
        )
        self._preview(plain_request(self.folder, control_photo_times=self._times_of(*times)))

    def _times_of(self, *shown: dt.datetime) -> tuple[ControlPhotoTime, ...]:
        """Give the control photos of the card at the times that they show, as real times."""
        return tuple(
            ControlPhotoTime(
                control_photo=self.clock_card.path_at(each), real_time=each.replace(tzinfo=OFFSET)
            )
            for each in shown
        )

    def _confirm_her_answers(self) -> None:
        """Confirm the import with the control photos and the answer that she gave."""
        assert self.request is not None
        self.world.import_card(
            self.folder,
            visit=self.world.reads.visit.visit,
            control_photo_times=self.request.control_photo_times,
            arrival_photo_answers=self.request.arrival_photo_answers,
        )

    def _clock_wrong_in_the_visit(self) -> None:
        """Answer the visit's two questions: the clock was wrong and showed 05:00 (D-1036)."""
        showed = local(2025, 7, 15, 5, 0).replace(tzinfo=OFFSET).astimezone(dt.UTC)
        visit = self.world.reads.visits[REVISION]
        self.world.reads.visits[REVISION] = visit.model_copy(
            update={
                "clock_found_wrong": True,
                "camera_time_before_correction": showed,
                # Media reads the error that the register keeps from those answers (D-1036).
                "clock_offset_on_arrival": showed - visit.moment,
            }
        )
        self._takes_card_out(REVISION)
        self.request = plain_request(self.folder)

    def _error_of(self, visit: VisitId) -> dt.timedelta | None:
        errors = self._shown().clock_errors_on_arrival
        return next((each.error for each in errors if each.visit == visit), None)

    def _five_hours_behind(self) -> bool:
        return self._error_of(REVISION) == dt.timedelta(hours=-5)

    def _same_error_unasked(self) -> bool:
        """Tell whether the visit's answers give the error with no question on the photo."""
        errors = {each.visit: each for each in self._shown().clock_errors_on_arrival}
        return (
            self._five_hours_behind() and errors[REVISION].source is ArrivalClockSource.VISIT_ANSWER
        )

    def _failed_between(self, first_after_jump: dt.datetime, count: int) -> bool:
        """Tell whether the clock was right at the placement and jumped before the revision."""
        jumps = self._checked_clock().jumps
        found = [
            jump.file_count
            for jump in jumps
            if jump.first_time_after_jump.replace(tzinfo=None) == first_after_jump
        ]
        return self._error_of(PLACEMENT) in (None, dt.timedelta(0)) and found == [count]

    def _name_at(self, shown: dt.datetime) -> str:
        """Give the file name of the first photo of the card that the camera dated so."""
        return PurePosixPath(self.clock_card.path_at(shown)).name

    def _moved_forward(self) -> bool:
        """Tell whether the photos from the jump to the control photo moved 5 hours forward."""
        # The files go by their numbers, because the camera's times overlap across the jump.
        first, control = (
            self._name_at(local(2025, 5, 12, 3, 10)),
            self._name_at(local(2025, 7, 15, 10, 3)),
        )
        rows = [row for row in self._second_import() if first <= row.file_name < control]
        return len(rows) == 258 and {moved_by(row) for row in rows} == {dt.timedelta(hours=5)}

    def _earlier_stay(self) -> bool:
        """Tell whether the photos before the jump, which the camera wrote later, keep theirs."""
        first = self._name_at(local(2025, 5, 12, 3, 10))
        rows = [row for row in self._second_import() if row.file_name < first]
        return len(rows) == 272 and {moved_by(row) for row in rows} == {dt.timedelta(0)}

    def _reads_again(self) -> bool:
        preview = self._preview()
        return preview.visit.visit == REVISION and preview.files_outside_period == 0

    def _asks_about_the_last_stopped(self) -> bool:
        question = self.world.service.get_arrival_photo_question(
            self.world.coordinator, plain_request(self.folder, control_photo_times=self._picked())
        )
        stopped = self.clock_card.path_at(local(2019, 1, 1))
        return question.visit == REVISION and question.arrival_photo == stopped

    def _picked(self) -> tuple[ControlPhotoTime, ...]:
        assert self.request is not None
        return self.request.control_photo_times

    def _stopped_at_arrival(self) -> bool:
        """Tell whether the question shows the clock at 1 January 2019 beside 15 July at 10:00."""
        question = self.world.service.get_arrival_photo_question(
            self.world.coordinator, plain_request(self.folder, control_photo_times=self._picked())
        )
        shown = (question.camera_time, question.visit_time)
        return [each.astimezone(OFFSET).replace(tzinfo=None) for each in shown] == [
            local(2019, 1, 1),
            local(2025, 7, 15, 10, 0),
        ]

    def _stopped_rows(self) -> list[CardMediumRow]:
        return [row for row in self._second_import() if camera_time(row) == local(2019, 1, 1)]

    def _keep_their_times(self, count: int, first: dt.datetime, last: dt.datetime) -> bool:
        rows = [row for row in self._second_import() if first <= camera_time(row) <= last]
        return len(rows) == count and {moved_by(row) for row in rows} == {dt.timedelta(0)}

    def _marked_unrecoverable(self) -> bool:
        """Tell whether the 214 photos keep the camera's time, marked (UC-14 E4).

        The arrival photo is the last of the 214. Her answer makes it a reading of the clock
        (E19.3), and a reading corrects the file that it names, so that one photo takes the
        team's arrival time while the camera's time stays beside it.
        """
        rows = self._stopped_rows()
        arrival = [row for row in rows if row.marked_camera_setup]
        return (
            len(rows) == 214
            and [moved_by(row) + local(2019, 1, 1) for row in arrival]
            == [local(2025, 7, 15, 10, 0)]
            and all(
                row.time_unrecoverable
                and not row.time_confirmed
                and moved_by(row) == dt.timedelta(0)
                for row in rows
                if not row.marked_camera_setup
            )
        )

    def _each_alone(self) -> bool:
        rows = self._stopped_rows()
        alone = {row.sequence for row in rows}
        others = {row.sequence for row in self._second_import() if row not in rows}
        return len(alone) == len(rows) == 214 and not alone & others

    def _lost_nights(self) -> bool:
        """Tell whether no file has a confirmed time from the last one of May to the revision."""
        last_of_may = max(
            camera_time(row)
            for row in self._second_import()
            if row.time_confirmed and camera_time(row) < local(2025, 7, 15, 10, 0)
        )
        return last_of_may.month == 5 and not any(
            row.time_confirmed
            for row in self._second_import()
            if last_of_may < camera_time(row) < local(2025, 7, 15, 10, 0)
        )

    def _retrieval_right(self) -> bool:
        error = self._error_of(RETRIEVAL)
        return error is not None and abs(error) <= dt.timedelta(minutes=30)

    def _clock_thens(self) -> list[tuple[str, Callable[[re.Match[str]], bool]]]:
        """Give the claims of UC-14 E4 and E19 after her answer on the arrival photo."""
        placed, revised = local(2025, 3, 4, 9, 15), local(2025, 7, 15, 10, 2)
        return [
            (r"takes the revision's arrival photo", lambda _: self._asks_about_the_last_stopped()),
            (r"clock read 1 January 2019 at 00:00", lambda _: self._stopped_at_arrival()),
            (
                r"clock failed between the installation and the revision",
                lambda _: self._failed_between(local(2019, 1, 1), 214),
            ),
            (
                r"1,616 photos from 4 March to the jump",
                lambda _: self._keep_their_times(1616, placed, local(2025, 5, 12)),
            ),
            (
                r"1,320 photos after the revision",
                lambda _: self._keep_their_times(1320, revised, local(2025, 12, 31)),
            ),
            (r"retrieval's arrival photo lies within", lambda _: self._retrieval_right()),
            (r"214 photos keep their camera time", lambda _: self._marked_unrecoverable()),
            (r"each of the 214 photos is a sequence", lambda _: self._each_alone()),
            (r"stay out of the activity patterns", lambda _: self._marked_unrecoverable()),
            (r"last photo with a confirmed time in May", lambda _: self._lost_nights()),
            (
                r"corrected period and sequences",
                lambda _: self._preview().files_outside_period == 0,
            ),
            (r"^PACHA imports the card$", lambda _: len(self.world.card_media()) == 3150),
            (
                r"measures the clock's error on arrival: 5 hours",
                lambda _: self._five_hours_behind(),
            ),
            (
                r"clock failed between the placement of 4 March",
                # The 257 photos after the jump, with the team's photo and the control photo.
                lambda _: self._failed_between(local(2025, 5, 12, 3, 10), 259),
            ),
            (r"moves the photos from the jump of 12 May", lambda _: self._moved_forward()),
            (r"leaves the earlier photos as they are", lambda _: self._earlier_stay()),
            (r"shows the card's visit and what it read again", lambda _: self._reads_again()),
            (r"measures the same error on arrival", lambda _: self._same_error_unasked()),
        ]

    def _checked_clock(self) -> ClockCheck:
        """Read the clock check of the card folder (UC-14 E4.1)."""
        return self.world.service.get_clock_check(self.world.coordinator, self.folder)

    def _jumped(self, count: int) -> bool:
        """Tell whether the clock check finds one stretch outside the period, of one time (E4.1)."""
        jumps = self._checked_clock().jumps
        return [(j.file_count, j.leaves_period) for j in jumps] == [(count, True)] and jumps[
            0
        ].first_time_after_jump.replace(tzinfo=None) == local(2019, 1, 1)

    def _offered(self) -> bool:
        """Tell whether the clock check offers every control photo of the visits' entries."""
        offers = self._checked_clock().control_photo_offers
        entries = self.world.reads.entry_photos
        return bool(entries) and all(entry in offers for entry in entries)

    def _asked_about_arrival(self) -> bool:
        """Tell whether the question shows the photo read as 05:00 beside the visit's 10:00."""
        question = self.world.service.get_arrival_photo_question(
            self.world.coordinator, plain_request(self.folder)
        )
        return (
            question.visit == REVISION
            and question.arrival_photo == self.clock_card.path_at(local(2025, 7, 15, 5, 0))
            and question.camera_time.astimezone(OFFSET).replace(tzinfo=None)
            == local(2025, 7, 15, 5, 0)
            and question.visit_time.astimezone(OFFSET).replace(tzinfo=None)
            == local(2025, 7, 15, 10, 0)
        )

    def _waits_for_her(self) -> bool:
        """Tell whether step 2 waits for her answer on the revision's photo (UC-14 E19.1)."""
        errors = {error.visit: error for error in self._shown().clock_errors_on_arrival}
        question = self.world.service.get_arrival_photo_question(
            self.world.coordinator, plain_request(self.folder)
        )
        return (
            question.visit == REVISION
            and errors[REVISION].source is ArrivalClockSource.ARRIVAL_PHOTO
            and errors[REVISION].error is None
        )

    def _shown(self) -> CardImportPreview:
        """The preview that the last When step read."""
        assert self.preview is not None, "a When step reads the preview first"
        return self.preview

    def _fresh_preview(self) -> bool:
        """Tell whether the card's preview finds nothing already imported (UC-14 V15)."""
        preview = self._shown()
        return preview.files_already_imported == 0 and preview.file_count == len(
            self.world.source.files(self.folder).files
        )

    def _discarded(self, found: re.Match[str]) -> bool:
        """Tell whether the cancel removed every copy and record of the card (UC-14 V15)."""
        world = self.world
        return (
            world.store.copied == int(found[1])
            and not world.store.copies
            and not world.card_media()
            and not world.cards()
        )

    def _result(self) -> CardImportResult:
        """Read the result of the card's import at its visit."""
        return self.world.service.get_card_import_result(
            self.world.coordinator, self.folder, self.world.reads.visit.visit
        )

    def _last_import_failed(self) -> bool:
        """Tell whether the shell lists the card's import as failed (UC-14 E3, E8, E18)."""
        imports = [task for task in self.world.tasks() if task.kind is TaskKind.IMPORT]
        return bool(imports) and imports[-1].state is TaskState.FAILED

    def _space(self) -> bool:
        """Tell whether the check gives the card's size and the free room in gigabytes."""
        check = self.world.service.get_free_space_check(self.world.coordinator, self.folder)
        return round(check.card_size / _GB, 1) == 58.4 and round(check.free_space / _GB, 1) == 21.7

    def _checked(self, seconds: int, *, expected: bool) -> bool:
        """Read the interval's check again and compare it with the one the When step kept."""
        check = self.world.service.get_grouping_interval_check(
            self.world.coordinator, dt.timedelta(seconds=seconds)
        )
        return check.valid is expected and self.checks[-1] is expected

    def _same_name_shown(self) -> bool:
        """Tell whether both files named 06120001.JPG show, with two times and two contents."""
        groups = self.world.service.list_same_name_files(self.world.coordinator, self.folder)
        files = groups[0].files if len(groups) == 1 else ()
        prints = {f.fingerprint for f in self.world.source.files(self.folder).files}
        return len(files) == 2 and files[0].time != files[1].time and len(prints) == 2

    def _held_elsewhere(self) -> bool:
        """Tell whether the 120 files show CAM04's deployment and its survey (UC-14 E11.1)."""
        held = self.world.service.list_files_in_other_deployment(
            self.world.coordinator, self.folder
        )
        return len(held) == 120 and all(
            (h.deployment, h.code, h.survey_name) == (OTHER_DEPLOYMENT, "CAM04", "Survey 2026")
            for h in held
        )

    def _unreadable(self) -> bool:
        """Tell whether the last reading of the card says it cannot be read (UC-14 E18.1)."""
        problem = self.world.service.get_card_reading_problem(self.world.coordinator, self.folder)
        return (
            problem.reason is CardProblem.UNREADABLE and self.reading[-1] is CardProblem.UNREADABLE
        )

    def _card_in(self, card: str, arrange: Callable[[str], object]) -> None:
        """Name the scenario's card and let the register's side fill its folder (V7, V11)."""
        self.card = card
        arrange(self.folder)

    def snapshot(self) -> bytes:
        """Digest the module's file, the waiting records and the copies, leaving the list apart.

        An import lists its own task even when it changes nothing else, and a refused one lists
        the task as failed, so the list is no data that a refusal must leave as it was. The
        register's digest joins when a flow opens it (UC-14 V7, V11).
        """
        computers = [] if self.pair is None else [self.pair.office, self.pair.laptop]
        digests = [w.snapshot(with_list=False) for w in [self.world, *computers]]
        return b"|".join([*digests, self.visits.snapshot()])


def _none(step: Step, found: re.Match[str]) -> None:
    """Arrange nothing: the world's invented coordinator, station and models already hold."""
    del step, found


def _none_step(step: Step) -> None:
    """Do nothing: she gives the card in a later step, or cancels before she confirms."""
    del step


def _pending_claim(work: str) -> bool:
    """Report a claim pending, naming the work that no merged task does yet."""
    _pending(work)
    return False


@contextmanager
def open_world(folder: Path) -> Iterator[ImportScenarioWorld]:
    """Open a world in the folder."""
    with ExitStack() as stack:
        world = stack.enter_context(MediaWorld.open(folder))
        yield ImportScenarioWorld(world, stack)
