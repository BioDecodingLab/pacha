"""The steps of UC-10 V7 that take photos out of use, up to the blanking of the 120 answers.

Greta's computer and the laptops of Nadia, Iker and Bruno each run a real Media over an invented
card of three photos from CAM09 and three other photos, whose files lie in a fake of the cloud
store. Each «When» runs what the core runs behind an exchange: the act arrives, each computer
drops its copies, and the computer that signed the act removes the files from the store (UC-10
V7.1, V7.2; D-956, D-968). Every step's text is the feature file's. The steps run once
get_file_state_warning, which V7.1 names too, has a body (task P-FILES-R).
"""

import datetime as dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Final

import pytest

from pacha.media.erased_files import ErasedFiles
from pacha.media.recycle_bin import RecycleBin
from pacha.shared_kernel.dtos import MediaSelection
from pacha.shared_kernel.enumerations import FileState
from pacha.shared_kernel.identifiers import ComputerKeyId
from tests.acceptance.steps.scenario import Step
from tests.scenario_bindings.synchronisation.uc_10_store import (
    ERASED_PHOTOS,
    OTHER_PHOTOS,
    StoreEpisode,
    open_store,
)
from tests.support.bus import arrival
from tests.support.media_upload import InlineApart
from tests.support.media_world import MediaWorld

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

ERASURE_FLOWS: Final = frozenset({"V7"})
"""The flow of UC-10 whose first steps this module performs."""

_ANNOTATORS: Final = ("Nadia", "Iker", "Bruno")
_BLANKING_WAITS: Final = (
    "a scene that blanks 120 answers of a restricted field in a dataset version and packs their"
    " bundle again, which no binding builds yet"
)

type Handler = Callable[["Uc10World", Step], bool]


@dataclass
class ErasureEpisode:
    """Greta's computer and the three laptops, whose copies come from her import.

    Attributes:
        store: Greta's Media, its two cards and the fake cloud store.
        laptops: The Media of each annotator's laptop.
        at_the_end_of_day_30: The state of each photo in «Papelera» one second before its days
            passed, once a step let them pass.
        erased_by_the_bin: How many photos the emptying of «Papelera» erased.
    """

    store: StoreEpisode
    laptops: tuple[MediaWorld, ...]
    at_the_end_of_day_30: list[FileState] = field(default_factory=list)
    erased_by_the_bin: int = 0

    @property
    def greta(self) -> MediaWorld:
        """Give the Media of Greta's computer."""
        return self.store.scene.world

    def exchange(self) -> None:
        """Bring what Greta signed to every computer, and run what the core runs behind it."""
        self.store.scene.arrive_waiting()
        self._remove(self.greta)
        for laptop in self.laptops:
            history = laptop.outbox.waiting.history
            landed = {arrived.record.identifier for arrived in history.arrivals.values()}
            for record in self.greta.outbox.appended:
                if record.identifier not in landed:
                    history.land(arrival(record, len(history.arrivals) + 1))
            laptop.outbox.bus.catch_up()
            self._remove(laptop)

    def _remove(self, computer: MediaWorld) -> None:
        cloud = self.greta.cloud
        ErasedFiles(computer.own, computer.ports).start(InlineApart(), lambda: cloud)

    def put(self, names: tuple[str, ...], state: FileState, reason: str) -> None:
        """Make Greta give photos a state, and advance her clock."""
        media = frozenset(self.store.scene.medium(name) for name in names)
        selection = MediaSelection(media=media, card=None, deployment=None)
        self.greta.service.change_file_state(self.greta.coordinator, selection, state, reason)
        self.greta.shell.later()

    def states_of(self, names: tuple[str, ...]) -> list[set[FileState]]:
        """Read the states that some photos show on Greta's computer and on each laptop."""
        return [
            {FileState(computer.media_by_name()[name].file_state) for name in names}
            for computer in (self.greta, *self.laptops)
        ]

    def in_the_store(self, names: tuple[str, ...]) -> bool:
        """Tell whether the cloud store still holds a file of some photos."""
        media = {self.store.scene.medium(name) for name in names}
        return any(medium in media for medium, _ in self.greta.cloud.restored)


def _of(world: "Uc10World") -> ErasureEpisode:
    assert world.erasure is not None  # nosec B101 # The first Given opens it.
    return world.erasure


def _a_person_asks_for_the_erasure(world: "Uc10World", _step: Step) -> bool:
    store = open_store(world)
    store.scene.record_whole()
    world.erasure = ErasureEpisode(store, ())
    return True


def _three_laptops_hold_copies(world: "Uc10World", _step: Step) -> bool:
    episode, laptops = _of(world), []
    for number, name in enumerate(_ANNOTATORS, start=1):
        key = ComputerKeyId(f"{number}" * 64)
        laptop = world.keep_open(MediaWorld.open(world.folder_for(name), key=key))
        laptop.store.copies.update(episode.greta.store.copies)
        laptops.append(laptop)
    episode.laptops = tuple(laptops)
    episode.exchange()
    media = {episode.store.scene.medium(name) for name in ERASED_PHOTOS}
    return all(laptop.ports.store.held_among(media) == media for laptop in laptops)


def _waits_with_the_blanking(_world: "Uc10World", _step: Step) -> bool:
    """Leave out a state that only the steps from the blanking on read, where the flow pends."""
    return True


def _greta_erases_the_photos(world: "Uc10World", _step: Step) -> bool:
    episode = _of(world)
    reason = "solicitud de la persona fotografiada"
    episode.put(ERASED_PHOTOS, FileState.ERASED, reason)
    episode.exchange()
    return episode.store.scene.run() is not None


def _the_photos_skip_papelera(world: "Uc10World", _step: Step) -> bool:
    # No day passed since the act, and the reason of the legal request stands beside the state.
    scene = _of(world).store.scene
    shown = {(scene.state(name), scene.reason(name)) for name in ERASED_PHOTOS}
    return shown == {(FileState.ERASED, "solicitud de la persona fotografiada")}


def _the_files_left_drive(world: "Uc10World", _step: Step) -> bool:
    episode = _of(world)
    return not episode.in_the_store(ERASED_PHOTOS) and episode.in_the_store(OTHER_PHOTOS)


def _the_laptops_deleted_their_copies(world: "Uc10World", _step: Step) -> bool:
    episode = _of(world)
    erased = {episode.store.scene.medium(name) for name in ERASED_PHOTOS}
    kept = {episode.store.scene.medium(name) for name in OTHER_PHOTOS}
    return all(
        laptop.ports.store.held_among(erased | kept) == kept
        for laptop in (episode.greta, *episode.laptops)
    )


def _the_records_stay_marked(world: "Uc10World", _step: Step) -> bool:
    return _of(world).states_of(ERASED_PHOTOS) == [{FileState.ERASED}] * 4


def _nobody_reports_or_restores_them(world: "Uc10World", _step: Step) -> bool:
    episode = _of(world)
    plan = episode.greta.service.get_restore_plan(
        episode.greta.coordinator, episode.store.restore.request(whole=True)
    )
    reported = episode.store.scene.findings() or episode.store.scene.notices.told
    offered = sum(deployment.file_count for deployment in plan.deployments)
    return not reported and offered == len(OTHER_PHOTOS)


def _greta_sends_three_others_to_papelera(world: "Uc10World", _step: Step) -> bool:
    episode = _of(world)
    episode.put(OTHER_PHOTOS, FileState.IN_THE_RECYCLE_BIN, "medios antiguos que nadie necesita")
    episode.exchange()
    greta = episode.greta
    entered = dt.datetime.fromisoformat(
        str(greta.media_by_name()[OTHER_PHOTOS[0]].file_state_since)
    )
    bin_of_greta = RecycleBin(greta.own, greta.ports, greta.service.change_file_state)
    clock = greta.shell.clock
    clock.advance(entered + dt.timedelta(days=30, seconds=-1) - clock.now())
    early = bin_of_greta.erase_due()
    assert early == 0, "a photo left «Papelera» before its 30 days had passed"
    episode.at_the_end_of_day_30 = [
        episode.store.scene.state(name) for name in OTHER_PHOTOS if episode.in_the_store((name,))
    ]
    clock.advance(dt.timedelta(seconds=1))
    episode.erased_by_the_bin = bin_of_greta.erase_due()
    episode.exchange()
    return True


def _the_photos_stayed_restorable(world: "Uc10World", _step: Step) -> bool:
    return _of(world).at_the_end_of_day_30 == [FileState.IN_THE_RECYCLE_BIN] * 3


def _the_first_computer_erased_them(world: "Uc10World", _step: Step) -> bool:
    episode = _of(world)
    assert episode.erased_by_the_bin == len(OTHER_PHOTOS)
    return episode.states_of(OTHER_PHOTOS) == [{FileState.ERASED}] * 4 and not episode.in_the_store(
        OTHER_PHOTOS
    )


def _the_blanking_waits(_world: "Uc10World", step: Step) -> bool:
    pytest.skip(f"pending: UC-10 flow V7 stops at «{step.text}», which waits for {_BLANKING_WAITS}")


GIVEN: Final[Mapping[str, Handler]] = {
    "a person photographed at CAM09 asks the organisation on 1 March to erase the 3 photos of "
    "her": _a_person_asks_for_the_erasure,
    "the laptops of Nadia, Iker and Bruno, the annotators who took that batch, hold copies of the "
    "photos": _three_laptops_hold_copies,
    "Greta, a coordinator, restricted the field «Madriguera» to coordinators after 120 answers "
    "were given": _waits_with_the_blanking,
    "40 of those answers lie in the week of 6 October, already bundled": _waits_with_the_blanking,
    "dataset version season-2026-v1 carries the field «Madriguera»": _waits_with_the_blanking,
}
WHEN: Final[Mapping[str, Handler]] = {
    "Greta erases the 3 photos with «Borrar el archivo» and the reason «solicitud de la persona "
    "fotografiada»": _greta_erases_the_photos,
    "Greta instead sends 3 other photos to «Papelera» as old media that nobody needs": (
        _greta_sends_three_others_to_papelera
    ),
    "the same day Greta blanks the 120 answers to «Madriguera»": _the_blanking_waits,
}
THEN: Final[Mapping[str, Handler]] = {
    "the photos skip the 30 days of «Papelera», as a legal request": _the_photos_skip_papelera,
    "Greta's computer removes the 3 files from Drive": _the_files_left_drive,
    "at their next synchronisation, the laptops of Nadia, Iker and Bruno delete their copies": (
        _the_laptops_deleted_their_copies
    ),
    "the 3 photos' records stay, marked «borrado»": _the_records_stay_marked,
    "no computer reports them missing or offers to restore them": (
        _nobody_reports_or_restores_them
    ),
    "the 3 photos stay restorable for 30 days": _the_photos_stayed_restorable,
    "on the 31st day, the first coordinator's computer to synchronise signs their erasure and "
    "removes them from Drive": _the_first_computer_erased_them,
}
