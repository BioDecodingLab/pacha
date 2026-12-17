"""The steps of UC-10 that check the media in the cloud store: flows E20 and E24.

Greta's computer runs a real Media over an invented card of three photos and a second card of three
photos, whose files lie in a fake of the cloud store as an import's upload leaves them (D-584). The
check runs through ``StoreCheck`` over Media's own file. The Given step makes the importing
computer's CardUpload record arrive, as its next record file brings it (UC-10 V3, step 2), and
Media's subscriber derives from it which media the store must hold. The core starts the check after
each exchange (task M10-RUN); the scenario starts it by hand. Every step's text is the feature
file's.

A step whose effect another task builds reports pending where the scenario reaches it (D-1114).
Both flows reach the following one, after the check marked or reported what it found:

- The notice that tells the coordinators. The Desktop shell lists a notice only for a record, the
  check writes none (UC-10 E20.2: no record changes), and task M10-NOTICE lists a notice from the
  finding that the check keeps in Media's file.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, NoReturn

import pytest

from pacha.shared_kernel.dtos import FilePlacement
from pacha.shared_kernel.enumerations import FileState, SynchronisationTrigger
from tests.acceptance.steps.scenario import Step
from tests.support.clock import START
from tests.support.media_world import MediaWorld, burst, deployment_view, local
from tests.support.restores import SECOND_DEPLOYMENT
from tests.support.store_check import StoreScene

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

STORE_FLOWS: Final = frozenset({"E20", "E24"})
"""The flows of UC-10 whose steps this module performs."""

_CARD: Final = "/cards/CAM03_R1"
_ERASED_CARD: Final = "/cards/CAM09"
_PHOTOS: Final = ("IMG_0001.JPG", "IMG_0002.JPG", "IMG_0003.JPG")
_ERASED: Final = ("IMG_0101.JPG", "IMG_0102.JPG", "IMG_0103.JPG")
_NOTICE_TASK: Final = (
    "task M10-NOTICE, which lists a notice for the check's finding, since the Desktop shell lists "
    "a notice only for a record and the check writes none"
)

type Handler = Callable[["Uc10World", Step], bool]


@dataclass
class StoreEpisode:
    """Greta's computer with its Media, its two imported cards and the fake cloud store.

    Attributes:
        scene: The scene that uploads, spoils and checks.
        replaced: The photo of the first card that someone replaced, once a step did.
    """

    scene: StoreScene
    replaced: str | None = None

    @property
    def altered(self) -> str:
        """Give the identifier of the replaced photo's medium."""
        assert self.replaced is not None  # nosec B101 # The When step sets it first.
        return str(self.scene.medium(self.replaced))


def _open(world: "Uc10World") -> StoreEpisode:
    """Open Greta's computer with both cards imported and uploaded, once for the scenario."""
    if world.store is not None:
        return world.store
    world.open_episode(START.replace(hour=10, minute=0), "greta")
    media = world.keep_open(MediaWorld.open(world.computers["greta"].folder / "media-world"))
    _import_cards(media)
    scene = StoreScene.over(media)
    scene.upload()
    world.store = StoreEpisode(scene)
    return world.store


def _import_cards(media: MediaWorld) -> None:
    """Import the card CAM03_R1 and the card CAM09, each of three invented photos."""
    media.source.add_card(
        _CARD, {f"DCIM/100MEDIA/{name}": data for name, data in _burst(_PHOTOS, 5)}
    )
    media.import_card(_CARD)
    media.reads.deployments[SECOND_DEPLOYMENT] = deployment_view().model_copy(
        update={"code": "CAM09"}
    )
    erased = {f"DCIM/100MEDIA/{name}": data for name, data in _burst(_ERASED, 6)}
    media.source.add_card(_ERASED_CARD, erased)
    placements = tuple(FilePlacement(file=file, deployment=SECOND_DEPLOYMENT) for file in erased)
    media.import_card(_ERASED_CARD, file_placements=placements)
    media.shell.later()


def _burst(names: tuple[str, ...], day: int) -> list[tuple[str, bytes]]:
    return list(zip(names, burst(local(2025, 10, day, 9, 0), [2, 2]).values(), strict=True))


def _pending(step: Step, what: str) -> NoReturn:
    pytest.skip(f"pending: the step «{step.text}» of UC-10 {step.flow} waits for {what}")


def _the_importing_computer_recorded_the_card(world: "Uc10World", _step: Step) -> bool:
    _open(world).scene.record_whole()
    return True


def _greta_erased_three_photos(world: "Uc10World", _step: Step) -> bool:
    scene = _open(world).scene
    for name in _ERASED:
        scene.erase(name)
    return True


def _someone_replaces_the_third_photo(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world)
    episode.replaced = _PHOTOS[2]
    episode.scene.spoil(_PHOTOS[2])
    return True


def _synchronise_then_check(world: "Uc10World") -> bool:
    """Run Greta's exchange, then the check that follows it (UC-10 main.1, E20.1)."""
    episode = _open(world)
    world.computers["greta"].synchronise(SynchronisationTrigger.REQUEST)
    return episode.scene.run() is not None


def _greta_synchronises(world: "Uc10World", _step: Step) -> bool:
    return _synchronise_then_check(world)


def _the_fingerprint_no_longer_matches(world: "Uc10World", _step: Step) -> bool:
    episode = _open(world)
    return episode.scene.findings() == [("Altered", episode.altered)]


def _the_coordinators_are_told_and_the_photo_is_unverified(world: "Uc10World", step: Step) -> bool:
    episode = _open(world)
    scene = episode.scene
    marked = scene.state(_PHOTOS[2]) is FileState.UNVERIFIED and not scene.offered(_PHOTOS[2])
    assert marked, "the check did not mark the replaced photo, so no batch may offer it"
    assert scene.state(_PHOTOS[0]) is FileState.AVAILABLE
    _pending(step, _NOTICE_TASK)


def _someone_drops_a_puma_photo(world: "Uc10World", _step: Step) -> bool:
    scene = _open(world).scene
    scene.record_whole()
    scene.plant("puma.jpg")
    return _synchronise_then_check(world)


def _the_photo_is_ignored(world: "Uc10World", _step: Step) -> bool:
    scene = _open(world).scene
    return (
        scene.findings() == [("Planted", "puma.jpg")]
        and len(scene.world.card_media()) == len(_PHOTOS) + len(_ERASED)
        and {scene.state(name) for name in (*_PHOTOS, *_ERASED)} == {FileState.AVAILABLE}
    )


def _the_coordinators_are_told_where_it_is(world: "Uc10World", step: Step) -> bool:
    scene = _open(world).scene
    assert ("Planted", "puma.jpg") in scene.findings(), "the check kept no place for the photo"
    _pending(step, _NOTICE_TASK)


GIVEN: Final[Mapping[str, Handler]] = {
    "the computer that imported card CAM03_R1 has recorded that all the card's photos are in "
    "the store": _the_importing_computer_recorded_the_card,
    "Greta, a coordinator, erased 3 photos of CAM09 with «Borrar el archivo»": (
        _greta_erased_three_photos
    ),
}
WHEN: Final[Mapping[str, Handler]] = {
    "someone replaces the third photo of sequence CAM03_R1-0412 in Drive with a photo of a puma "
    "taken elsewhere": _someone_replaces_the_third_photo,
    "Greta's computer synchronises": _greta_synchronises,
    "someone drops a photo of a puma into the folder of card CAM03_R1 in Drive": (
        _someone_drops_a_puma_photo
    ),
}
THEN: Final[Mapping[str, Handler]] = {
    "Greta's computer finds that the fingerprint Drive gives for that file no longer matches the "
    "one recorded at the card's import": _the_fingerprint_no_longer_matches,
    "PACHA tells the coordinators and marks the photo unverified, so that no batch offers it": (
        _the_coordinators_are_told_and_the_photo_is_unverified
    ),
    "PACHA ignores the photo, since no import record names it": _the_photo_is_ignored,
    "PACHA tells Greta, a coordinator, where the photo is": _the_coordinators_are_told_where_it_is,
}
