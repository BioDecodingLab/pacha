"""The steps of UC-10 that check the media in the cloud store: flows E20 and E24.

Greta's computer runs a real Media over an invented card of three photos and a second card of three
photos, whose files lie in a fake of the cloud store as an import's upload leaves them (D-584), and
a backup of both cards on one disk. The check runs through ``StoreCheck`` over Media's own file. The
Given step makes the importing computer's CardUpload record arrive, as its next record file brings
it (UC-10 V3, step 2), and Media's subscriber derives from it which media the store must hold. The
core starts the check after each exchange (task M10-RUN); the scenario starts it by hand. Every
step's text is the feature file's.

PACHA tells the coordinators through the port ``FindingNotices``, which the Desktop shell serves
(task M10-NOTICE). The scenario plugs the shell's adapter into it over a shell file of its own, and
each step that names a notice reads it through the shell's ``list_notices``.
"""

import datetime as dt
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.desktop_shell.store_notices import ShellStoreNotices
from pacha.shared_kernel.dtos import FilePlacement
from pacha.shared_kernel.enumerations import FileState, NoticeKind, SynchronisationTrigger
from tests.acceptance.steps.scenario import Step
from tests.contract_bindings.media.backups import PASSWORD, BackupScene
from tests.support.clock import START
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.media_world import MediaWorld, burst, deployment_view, local
from tests.support.restores import SECOND_DEPLOYMENT, RestoreScene
from tests.support.store_check import COORDINATORS, SHARED, StoreScene, name_in_store

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

STORE_FLOWS: Final = frozenset({"E20", "E24"})
"""The flows of UC-10 whose steps this module performs."""

_CARD: Final = "/cards/CAM03_R1"
_ERASED_CARD: Final = "/cards/CAM09"
OTHER_PHOTOS: Final = ("IMG_0001.JPG", "IMG_0002.JPG", "IMG_0003.JPG")
"""The photos of the card CAM03_R1, which E20 spoils and V7 sends to «Papelera»."""
ERASED_PHOTOS: Final = ("IMG_0101.JPG", "IMG_0102.JPG", "IMG_0103.JPG")
"""The photos of the card CAM09, which Greta erases in both flows."""

type Handler = Callable[["Uc10World", Step], bool]


@dataclass
class StoreEpisode:
    """Greta's computer with its Media, its two imported cards and the fake cloud store.

    Attributes:
        scene: The scene that uploads, spoils and checks.
        restore: The scene that restores from the backup of both cards.
        shell: The Desktop shell, whose file lists the notices that the check tells.
        replaced: The photo of the first card that someone replaced, once a step did.
        records: How many records Media had written before the check ran.
    """

    scene: StoreScene
    restore: RestoreScene
    shell: ShellSetup
    replaced: str | None = None
    records: int = 0

    @property
    def altered(self) -> str:
        """Give the name of the replaced photo's file in the store, its recorded path (D-227)."""
        assert self.replaced is not None  # nosec B101 # The When step sets it first.
        return name_in_store(self.scene, self.replaced)


def open_store(world: "Uc10World") -> StoreEpisode:
    """Open Greta's computer with both cards imported and uploaded, once for the scenario.

    Args:
        world: The scenario's world, which keeps the episode.

    Returns:
        The episode, the same one at each call.
    """
    if world.store is not None:
        return world.store
    world.open_episode(START.replace(hour=10, minute=0), "greta")
    media = world.keep_open(MediaWorld.open(world.computers["greta"].folder / "media-world"))
    _import_cards(media)
    scene = StoreScene.over(media)
    scene.upload()
    restore = RestoreScene(BackupScene(media))
    restore.back_up()
    shell_folder = world.computers["greta"].folder / "shell-world"
    shell_folder.mkdir()
    shell = world.keep_open(shell_in(shell_folder))
    scene.notices.onward = ShellStoreNotices(shell.own, shell.clock)
    world.store = StoreEpisode(scene, restore, shell)
    return world.store


def _import_cards(media: MediaWorld) -> None:
    """Import the card CAM03_R1 and the card CAM09, each of three invented photos."""
    media.source.add_card(
        _CARD, {f"DCIM/100MEDIA/{name}": data for name, data in _burst(OTHER_PHOTOS, 5)}
    )
    media.import_card(_CARD)
    media.reads.deployments[SECOND_DEPLOYMENT] = deployment_view().model_copy(
        update={"code": "CAM09"}
    )
    erased = {f"DCIM/100MEDIA/{name}": data for name, data in _burst(ERASED_PHOTOS, 6)}
    media.source.add_card(_ERASED_CARD, erased)
    placements = tuple(FilePlacement(file=file, deployment=SECOND_DEPLOYMENT) for file in erased)
    media.import_card(_ERASED_CARD, file_placements=placements)
    media.shell.later()


def _burst(names: tuple[str, ...], day: int) -> list[tuple[str, bytes]]:
    return list(zip(names, burst(local(2025, 10, day, 9, 0), [2, 2]).values(), strict=True))


def _told(episode: StoreEpisode) -> set[tuple[NoticeKind, str, str]]:
    """Read Greta's notices through the shell: each one's kind, problem and photo or file."""
    notices = episode.shell.service.list_notices(episode.scene.world.coordinator, None)
    named = [(notice.kind, json.loads(notice.text or "{}")) for notice in notices]
    return {(kind, keys["problem"], keys.get("file", keys["name"])) for kind, keys in named}


def _the_importing_computer_recorded_the_card(world: "Uc10World", _step: Step) -> bool:
    open_store(world).scene.record_whole()
    return True


def _greta_erased_three_photos(world: "Uc10World", _step: Step) -> bool:
    scene = open_store(world).scene
    for name in ERASED_PHOTOS:
        scene.erase(name)
    return True


def _someone_replaces_the_third_photo(world: "Uc10World", _step: Step) -> bool:
    episode = open_store(world)
    episode.replaced = OTHER_PHOTOS[2]
    episode.scene.spoil(OTHER_PHOTOS[2])
    return True


def _synchronise_then_check(
    world: "Uc10World", trigger: SynchronisationTrigger = SynchronisationTrigger.REQUEST
) -> bool:
    """Run an exchange of Greta's computer, then the check that follows it (UC-10 E20.1)."""
    episode = open_store(world)
    world.computers["greta"].synchronise(trigger)
    checked = episode.scene.run() is not None
    episode.shell.clock.advance(dt.timedelta(minutes=5))
    return checked


def _greta_synchronises(world: "Uc10World", _step: Step) -> bool:
    # A file may be missing because its erasure is still on its way here, so PACHA tells of it
    # behind the next exchange, which its clock starts (SC23 in docs/design/media.md).
    episode = open_store(world)
    episode.records = len(episode.scene.world.outbox.appended)
    asked = _synchronise_then_check(world)
    world.world.advance(5)
    return _synchronise_then_check(world, SynchronisationTrigger.CLOCK) and asked


def _the_fingerprint_no_longer_matches(world: "Uc10World", _step: Step) -> bool:
    episode = open_store(world)
    return episode.scene.findings() == [("Altered", episode.altered)]


def _the_coordinators_are_told_and_the_photo_is_unverified(world: "Uc10World", _step: Step) -> bool:
    episode = open_store(world)
    scene = episode.scene
    marked = scene.state(OTHER_PHOTOS[2]) is FileState.UNVERIFIED and not scene.offered(
        OTHER_PHOTOS[2]
    )
    assert marked, "the check did not mark the replaced photo, so no batch may offer it"
    assert scene.state(OTHER_PHOTOS[0]) is FileState.AVAILABLE
    return _told(episode) == {(NoticeKind.MEDIUM_MISSING_OR_ALTERED, "Altered", OTHER_PHOTOS[2])}


def _no_computer_receives_the_altered_file_and_no_record_changes(
    world: "Uc10World", _step: Step
) -> bool:
    episode = open_store(world)
    scene = episode.scene
    # A computer receives only the media of a batch, and no batch offers a marked medium (UC-06 E5).
    return (
        not scene.offered(OTHER_PHOTOS[2]) and len(scene.world.outbox.appended) == episode.records
    )


def _nothing_is_reported_about_the_erased_photos(world: "Uc10World", _step: Step) -> bool:
    episode = open_store(world)
    files = {file for _, _, file in _told(episode)}
    reported = [problem for problem, _ in episode.scene.findings() if problem == "ErasedAgain"]
    return not files & set(ERASED_PHOTOS) and not reported


def _greta_restores(world: "Uc10World", _step: Step) -> bool:
    episode = open_store(world)
    media = episode.scene.world
    media.shell.later()
    media.service.restore_from_backup(
        media.coordinator, episode.restore.request(whole=True), PASSWORD
    )
    media.shell.later()
    return True


def _the_photo_is_verified_again(world: "Uc10World", _step: Step) -> bool:
    scene = open_store(world).scene
    return scene.findings() == [] and scene.offered(OTHER_PHOTOS[2])


def _the_restore_skips_the_erased_photos(world: "Uc10World", _step: Step) -> bool:
    scene = open_store(world).scene
    states = {scene.state(name) for name in ERASED_PHOTOS}
    return states == {FileState.ERASED} and not any(
        (scene.medium(name), folder) in scene.world.cloud.restored
        for name in ERASED_PHOTOS
        for folder in (SHARED, COORDINATORS)
    )


def _someone_deletes_another_photo(world: "Uc10World", _step: Step) -> bool:
    open_store(world).scene.remove(OTHER_PHOTOS[1])
    return True


def _that_photo_is_missing_and_the_coordinators_are_told(world: "Uc10World", _step: Step) -> bool:
    episode = open_store(world)
    scene = episode.scene
    missing = scene.findings() == [("Missing", str(scene.medium(OTHER_PHOTOS[1])))]
    return missing and _told(episode) == {
        (NoticeKind.MEDIUM_MISSING_OR_ALTERED, "Altered", OTHER_PHOTOS[2]),
        (NoticeKind.MEDIUM_MISSING_OR_ALTERED, "Missing", OTHER_PHOTOS[1]),
    }


def _that_photo_is_verified_again(world: "Uc10World", _step: Step) -> bool:
    scene = open_store(world).scene
    return scene.state(OTHER_PHOTOS[1]) is FileState.AVAILABLE and scene.findings() == []


def _someone_uploads_an_erased_photo_again(world: "Uc10World", _step: Step) -> bool:
    episode = open_store(world)
    scene = episode.scene
    scene.world.shell.later()
    scene.world.cloud.restored[scene.medium(ERASED_PHOTOS[0]), SHARED] = scene.files[
        ERASED_PHOTOS[0]
    ]
    return _synchronise_then_check(world)


def _greta_deletes_it_from_drive(world: "Uc10World", _step: Step) -> bool:
    scene = open_store(world).scene
    medium = scene.medium(ERASED_PHOTOS[0])
    return (medium, SHARED) not in scene.world.cloud.restored and scene.world.cloud.deleted == [
        (SHARED, name_in_store(scene, ERASED_PHOTOS[0]))
    ]


def _the_coordinators_are_told_of_the_deleted_photo(world: "Uc10World", _step: Step) -> bool:
    return (NoticeKind.COPY_REMOVED, "ErasedAgain", ERASED_PHOTOS[0]) in _told(open_store(world))


def _no_computer_receives_the_erased_photo(world: "Uc10World", _step: Step) -> bool:
    scene = open_store(world).scene
    return scene.state(ERASED_PHOTOS[0]) is FileState.ERASED and not scene.offered(ERASED_PHOTOS[0])


def _someone_drops_a_puma_photo(world: "Uc10World", _step: Step) -> bool:
    scene = open_store(world).scene
    scene.record_whole()
    scene.plant("puma.jpg")
    return _synchronise_then_check(world)


def _the_photo_is_ignored(world: "Uc10World", _step: Step) -> bool:
    scene = open_store(world).scene
    return (
        scene.findings() == [("Planted", "puma.jpg")]
        and len(scene.world.card_media()) == len(OTHER_PHOTOS) + len(ERASED_PHOTOS)
        and {scene.state(name) for name in (*OTHER_PHOTOS, *ERASED_PHOTOS)} == {FileState.AVAILABLE}
    )


def _the_coordinators_are_told_where_it_is(world: "Uc10World", _step: Step) -> bool:
    episode = open_store(world)
    assert ("Planted", "puma.jpg") in episode.scene.findings(), "the check kept no place for it"
    notices = episode.shell.service.list_notices(episode.scene.world.coordinator, None)
    return [(notice.kind, json.loads(notice.text or "{}")) for notice in notices] == [
        (
            NoticeKind.UNIMPORTED_FILE,
            {"problem": "Planted", "folder": "SharedFolder", "name": "puma.jpg"},
        )
    ]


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
    "Greta restores the original from the verified backup": _greta_restores,
    "someone deletes another photo of card CAM03_R1 from Drive": _someone_deletes_another_photo,
    "Greta restores that photo from the verified backup": _greta_restores,
    "on 20 March someone uploads one of the 3 erased photos to Drive again": (
        _someone_uploads_an_erased_photo_again
    ),
}
THEN: Final[Mapping[str, Handler]] = {
    "Greta's computer finds that the fingerprint Drive gives for that file no longer matches the "
    "one recorded at the card's import": _the_fingerprint_no_longer_matches,
    "PACHA tells the coordinators and marks the photo unverified, so that no batch offers it": (
        _the_coordinators_are_told_and_the_photo_is_unverified
    ),
    "PACHA sends the altered file to no computer, and no record changes": (
        _no_computer_receives_the_altered_file_and_no_record_changes
    ),
    "PACHA reports nothing about the 3 erased photos of CAM09": (
        _nothing_is_reported_about_the_erased_photos
    ),
    "the photo is verified again": _the_photo_is_verified_again,
    "the restore skips the 3 erased photos": _the_restore_skips_the_erased_photos,
    "Greta's computer finds that photo missing, and PACHA tells the coordinators": (
        _that_photo_is_missing_and_the_coordinators_are_told
    ),
    "that photo is verified again": _that_photo_is_verified_again,
    "Greta's computer deletes it from Drive at its next synchronisation, though its fingerprint "
    "matches its import record": _greta_deletes_it_from_drive,
    "PACHA tells the coordinators": _the_coordinators_are_told_of_the_deleted_photo,
    "no computer receives the photo": _no_computer_receives_the_erased_photo,
    "PACHA ignores the photo, since no import record names it": _the_photo_is_ignored,
    "PACHA tells Greta, a coordinator, where the photo is": _the_coordinators_are_told_where_it_is,
}
