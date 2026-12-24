"""The steps of UC-10 E29, in which an uploaded photo and a weekly bundle fail their checks.

Greta founds the organisation from the running core's exchange, which uploads her card and packs
her weeks. The fake storage reports a wrong hash for the path that a step names, and the shell
lists the notices for Greta and for Lena, a second coordinator (the people are invented). The
handlers serve ``Uc10World`` of ``uc_10``.
"""

import datetime as dt
import json
import uuid
import weakref
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.enumerations import NoticeKind, SynchronisationScope
from pacha.shared_kernel.enumerations import SynchronisationTrigger as Trigger
from pacha.shared_kernel.identifiers import CardId, PersonId
from pacha.shared_kernel.views import MediumFile
from pacha.synchronisation.bundles import bundle_path
from pacha.synchronisation.domain import SHARED_FOLDER, Week
from pacha.synchronisation.exchange_sources import this_computer
from pacha.synchronisation.exchange_store import ExchangeStore
from tests.acceptance.steps.scenario import Step
from tests.support.bundles import ReadingStore
from tests.support.desktop_shell import ShellSetup, shell_in
from tests.support.exchange_world import SHARED
from tests.support.founded_upload import ROOT, FoundedUploader, founded_uploader
from tests.support.media_upload import FakeMediaFiles, InlineApart, medium_file
from tests.support.membership import person_of
from tests.support.notice_audience import FakeAudience

if TYPE_CHECKING:
    from tests.scenario_bindings.synchronisation.uc_10 import Uc10World

type Handler = Callable[["Uc10World", Step], bool]

FAILURE_FLOWS: Final = frozenset({"E29"})
_TRIES: Final = 3  # UC-10 E29 stops a file after three failures.
_LENA: Final = person_of("lena")


@dataclass
class _Episode:
    """Greta's computer, her card's two photos, and the shell that lists the notices."""

    greta: FoundedUploader[ReadingStore]
    media: FakeMediaFiles
    shell: ShellSetup
    founded_in: Week

    @property
    def failing(self) -> MediumFile:
        """The photo whose hash the storage reports wrong."""
        return self.media.files[0]

    @property
    def bundle(self) -> str:
        """The path of the bundle of the week in which Greta founded the organisation."""
        computer = this_computer(self.greta.own, self.greta.secrets)
        assert computer is not None, "the founding registers the computer's key"
        return bundle_path(SHARED.folder, self.founded_in, computer.key)


_EPISODES: "weakref.WeakKeyDictionary[Uc10World, _Episode]" = weakref.WeakKeyDictionary()


def _stored(medium: MediumFile) -> str:
    return f"{ROOT}/{SHARED_FOLDER}/media/{medium.store_path}"


def _exchange(episode: _Episode, times: int = 1) -> None:
    for _ in range(times):
        episode.greta.world.advance(20)
        episode.greta.service.synchronise(
            episode.greta.person(), Trigger.REQUEST, SynchronisationScope.RECORDS_AND_MEDIA
        )


def _told(episode: _Episode, person: PersonId) -> list[dict[str, object]]:
    """Read what the person's notices of failed uploads name, through the shell's list."""
    notices = episode.shell.service.list_notices(person, None)
    return [json.loads(n.text or "{}") for n in notices if n.kind is NoticeKind.UPLOAD_FAILED]


def _greta_imports_a_card(world: "Uc10World", _step: Step) -> bool:
    media = FakeMediaFiles()
    card = CardId(uuid.uuid4())
    for number in (1, 2):
        content = f"photo {number} of CAM03_R1".encode()
        media.add(medium_file(card, f"CAM03_R1/DCIM/0516{number:04}.JPG", content), content)
    greta = world.keep_open(
        founded_uploader(world.folder_for("greta"), media, InlineApart(), ReadingStore())
    )
    shell = world.keep_open(shell_in(world.folder_for("greta-shell")))
    audience = FakeAudience(coordinator_set=frozenset({greta.person(), _LENA}))
    greta.bus.subscribe(DesktopShellSubscriber(shell.own, audience).subscriber)
    week = Week.of(greta.clock.now().astimezone(dt.UTC).date())
    _EPISODES[world] = _Episode(greta, media, shell, founded_in=week)
    return True


def _one_photo_does_not_match(world: "Uc10World", _step: Step) -> bool:
    # The connection drops at the second check, so the photo fails twice more only at a later
    # exchange, which goes on from the first failure.
    episode = _EPISODES[world]
    episode.greta.hashes.wrong.add(_stored(episode.failing))
    episode.greta.hashes.checks_before_cut = 1
    _exchange(episode)
    return True


def _it_goes_up_again_and_is_checked_again(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    path = _stored(episode.failing)
    checked = episode.greta.hashes.checked.count(path)
    sent = episode.greta.store.writes.count(path)
    return (checked, sent) == (2, 2) and not _told(episode, episode.greta.person())


def _it_fails_twice_more(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    episode.greta.hashes.checks_before_cut = None
    _exchange(episode, times=3)
    return True


def _pacha_stops_and_keeps_the_copy(world: "Uc10World", _step: Step) -> bool:
    # The lost connection hid the result of one check, which counts as no failure.
    episode = _EPISODES[world]
    sent = episode.greta.store.writes.count(_stored(episode.failing))
    return sent == _TRIES + 1 and episode.failing.medium in episode.media.contents


def _greta_and_lena_hear_which_photo(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    named = {"medium": str(episode.failing.medium), "path": episode.failing.store_path}
    return all(_told(episode, person) == [named] for person in (episode.greta.person(), _LENA))


def _the_other_photo_is_up(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    return _stored(episode.media.files[1]) in episode.greta.store.files


def _a_bundle_fails_three_times(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    episode.greta.hashes.wrong.add(episode.bundle)
    episode.greta.world.advance(7 * 24 * 60)
    _exchange(episode, times=3)
    return True


def _greta_stops_the_bundle_and_keeps_its_files(world: "Uc10World", _step: Step) -> bool:
    # The same files pack the same bundle, so keeping them keeps it (D-596).
    episode = _EPISODES[world]
    store = ExchangeStore(episode.greta.own)
    kept = [store.held.content_of(held.fingerprint) for held in store.held_files()]
    sent = episode.greta.store.writes.count(episode.bundle)
    return sent == _TRIES and bool(kept) and None not in kept


def _every_coordinator_hears_of_the_bundle(world: "Uc10World", _step: Step) -> bool:
    episode = _EPISODES[world]
    named = {"medium": None, "path": episode.bundle}
    return all(named in _told(episode, person) for person in (episode.greta.person(), _LENA))


GIVEN: Final[Mapping[str, Handler]] = {
    "Greta, a coordinator, imports card CAM03_R1, and her computer uploads its photos to the "
    "cloud store": _greta_imports_a_card,
}
WHEN: Final[Mapping[str, Handler]] = {
    "the fingerprint the storage gives for one photo does not match the one PACHA computed": (
        _one_photo_does_not_match
    ),
    "the photo fails twice more": _it_fails_twice_more,
    "Greta's computer uploads a weekly bundle that fails its fingerprint check three times": (
        _a_bundle_fails_three_times
    ),
}
THEN: Final[Mapping[str, Handler]] = {
    "PACHA uploads that photo again from Greta's copy and checks it again": (
        _it_goes_up_again_and_is_checked_again
    ),
    "PACHA stops sending that photo and keeps Greta's copy": _pacha_stops_and_keeps_the_copy,
    "PACHA tells Greta and the other coordinators which photo failed": (
        _greta_and_lena_hear_which_photo
    ),
    "the card's other photos are in the cloud store": _the_other_photo_is_up,
    "Greta's computer stops uploading that bundle and keeps it": (
        _greta_stops_the_bundle_and_keeps_its_files
    ),
    "PACHA tells every coordinator": _every_coordinator_hears_of_the_bundle,
}
