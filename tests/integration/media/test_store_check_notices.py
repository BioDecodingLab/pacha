"""The check of the cloud store tells its coordinator what it found (UC-10 E20, E24).

A coordinator's computer imported one invented card of three photos, the last with GPS, and its
files lie in the store as a restore would put them. Each test makes the store lose, alter, plant
or bring back a file, runs the check, and reads the notices that reach the shell's port. A finding
is no act, so no record carries it, and a computer that is no coordinator's runs no check, so it
tells nobody (UC-10 E20.1, E24.1; D-956, D-1056).
"""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.media import store_check, store_marks
from pacha.media.store_check import StoreCheck
from pacha.media.store_rules import Finding, StoreProblem
from pacha.shared_kernel.enumerations import FileState, NoticeKind, Role
from pacha.shared_kernel.files import to_column
from tests.support.media_upload import DeferredApart
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_scene_in
from tests.support.store_check import COORDINATORS, SHARED, StoreScene, name_in_store

PLAIN = "IMG_0002.JPG"


@pytest.fixture
def restore(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path) as made:
        yield made


@pytest.fixture
def scene(restore: RestoreScene) -> StoreScene:
    made = StoreScene.over(restore.world)
    made.upload()
    made.record_whole()
    return made


def _texts(scene: StoreScene) -> list[dict[str, str]]:
    keys: list[dict[str, str]] = [json.loads(text) for _, _, text, _ in scene.notices.told]
    return keys


def _card(scene: StoreScene) -> str:
    return str(scene.world.cards()[0].label)


def _return_erased(scene: StoreScene, name: str) -> None:
    """Erase a photo, take its files out of the store, and bring each of them back."""
    files = dict(scene.world.cloud.restored)
    scene.erase(name)
    scene.world.cloud.restored.update(files)


def test_an_altered_file_tells_the_coordinator_which_photo_changed(scene: StoreScene) -> None:
    scene.spoil(PLAIN)

    scene.run()

    ((person, kind, _text, _occasion),) = scene.notices.told
    assert person == scene.world.coordinator
    assert kind is NoticeKind.MEDIUM_MISSING_OR_ALTERED
    assert _texts(scene) == [
        {
            "problem": "Altered",
            "folder": "SharedFolder",
            "name": name_in_store(scene, PLAIN),
            "file": PLAIN,
            "card": _card(scene),
        }
    ]


def test_a_missing_file_is_told_once_the_next_run_still_lacks_it(scene: StoreScene) -> None:
    # The exchange between the two runs would have brought the act that erased it (UC-10 V7.2).
    scene.remove(PLAIN)
    scene.run()
    first = list(scene.notices.told)
    scene.world.shell.later(10)

    scene.run()

    assert not first
    ((_person, kind, _text, _occasion),) = scene.notices.told
    assert kind is NoticeKind.MEDIUM_MISSING_OR_ALTERED
    assert [(told["problem"], told["file"]) for told in _texts(scene)] == [("Missing", PLAIN)]


def test_an_altered_file_that_someone_then_deletes_is_told_missing_by_the_run_after(
    scene: StoreScene,
) -> None:
    scene.spoil(PLAIN)
    scene.run()
    scene.remove(PLAIN)
    problems = []

    for _ in range(2):
        scene.world.shell.later(10)
        scene.notices.told.clear()
        scene.run()
        problems.append([told["problem"] for told in _texts(scene)])

    assert problems == [[], ["Missing"]]


def test_a_download_that_finds_the_file_missing_while_the_store_is_listed_confirms_nothing(
    scene: StoreScene,
) -> None:
    scene.remove(PLAIN)
    apart, medium = DeferredApart(), scene.medium(PLAIN)
    assert scene.check.start(apart)
    with scene.world.own.transaction():
        store_marks.write_finding(
            str(medium),
            Finding(StoreProblem.MISSING, SHARED, str(medium), medium),
            str(to_column(scene.world.shell.clock.now())),
            removed=False,
            by_download=True,
        )

    apart.run_waiting()

    assert scene.notices.told == []


def test_an_altered_original_names_the_coordinators_folder(scene: StoreScene) -> None:
    scene.spoil(GPS_PHOTO, COORDINATORS)

    scene.run()

    assert [(told["problem"], told["folder"]) for told in _texts(scene)] == [
        ("Altered", "CoordinatorsFolder")
    ]


def test_a_planted_file_tells_the_coordinator_its_folder_and_its_name(scene: StoreScene) -> None:
    scene.plant("puma.jpg", SHARED)

    scene.run()

    ((person, kind, _text, _occasion),) = scene.notices.told
    assert (person, kind) == (scene.world.coordinator, NoticeKind.UNIMPORTED_FILE)
    assert _texts(scene) == [{"problem": "Planted", "folder": "SharedFolder", "name": "puma.jpg"}]


def test_a_file_planted_in_each_folder_tells_one_notice_for_each(scene: StoreScene) -> None:
    scene.plant("puma.jpg", SHARED)
    scene.plant("puma.jpg", COORDINATORS)

    scene.run()

    assert sorted(told["folder"] for told in _texts(scene)) == [
        "CoordinatorsFolder",
        "SharedFolder",
    ]
    assert len(scene.notices.listed()) == 2


def test_a_second_run_that_finds_the_same_file_lists_no_second_notice(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.plant("puma.jpg", SHARED)
    scene.run()
    first = list(scene.notices.told)
    scene.world.shell.later(10)

    scene.run()

    assert len(scene.notices.told) == 2 * len(first)
    assert scene.notices.told[len(first) :] == first
    assert len(scene.notices.listed()) == 2


def test_a_photo_altered_again_after_it_was_verified_is_a_new_notice(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.run()
    scene.upload()
    scene.world.shell.later(10)
    scene.run()
    scene.spoil(PLAIN)
    scene.world.shell.later(10)

    scene.run()

    assert len(scene.notices.listed()) == 2


def test_an_erased_medium_that_came_back_tells_the_coordinator_that_the_file_was_deleted(
    scene: StoreScene,
) -> None:
    _return_erased(scene, PLAIN)

    scene.run()

    ((person, kind, _text, _occasion),) = scene.notices.told
    assert (person, kind) == (scene.world.coordinator, NoticeKind.COPY_REMOVED)
    assert [(told["problem"], told["file"], told["folder"]) for told in _texts(scene)] == [
        ("ErasedAgain", PLAIN, "SharedFolder")
    ]


def test_an_erased_medium_is_told_once_where_the_check_deleted_its_file(
    scene: StoreScene,
) -> None:
    _return_erased(scene, PLAIN)
    scene.run()
    scene.world.shell.later(10)

    scene.run()

    assert len(scene.notices.told) == 1


def test_an_erased_photo_that_comes_back_again_lists_a_notice_for_each_deletion(
    scene: StoreScene,
) -> None:
    _return_erased(scene, PLAIN)
    scene.run()
    scene.world.cloud.restored[scene.medium(PLAIN), SHARED] = scene.files[PLAIN]
    scene.world.shell.later(10)

    scene.run()

    assert [call[1] for call in scene.notices.listed()] == [NoticeKind.COPY_REMOVED] * 2


def test_an_erased_photo_with_two_files_in_the_store_lists_a_notice_for_each_file(
    scene: StoreScene,
) -> None:
    _return_erased(scene, GPS_PHOTO)

    scene.run()

    assert sorted(told["folder"] for told in _texts(scene)) == [
        "CoordinatorsFolder",
        "SharedFolder",
    ]
    assert len(scene.notices.listed()) == 2


def test_a_file_that_the_store_refused_to_delete_is_told_when_a_later_run_deletes_it(
    scene: StoreScene,
) -> None:
    _return_erased(scene, PLAIN)
    scene.world.cloud.refuses_deletes = True
    scene.run()
    refused = list(scene.notices.told)
    scene.world.cloud.refuses_deletes = False
    scene.world.shell.later(10)

    scene.run()

    assert (refused, len(scene.notices.told)) == ([], 1)


def test_a_photo_that_an_expert_brought_names_its_file_in_the_store_and_no_card(
    scene: StoreScene,
) -> None:
    brought = scene.bring_photo()
    scene.world.cloud.restored[brought, SHARED] = b"a puma photo from elsewhere"

    scene.run()

    assert _texts(scene) == [{"problem": "Altered", "folder": "SharedFolder", "name": str(brought)}]


def test_a_store_that_does_not_answer_tells_nobody(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.world.cloud.answers = False

    scene.run()

    assert scene.notices.told == []


def test_a_computer_whose_person_is_no_coordinator_tells_nobody(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.hold_roles(Role.ANNOTATOR)

    scene.run()

    assert scene.notices.told == []


def test_a_coordinator_who_lost_her_access_here_is_told_nothing(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.lose_access()

    scene.run()

    assert scene.notices.told == []


def test_a_computer_with_no_shell_marks_the_photo_and_tells_nobody(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    check = StoreCheck(scene.world.own, scene.world.ports, scene.world.cloud, scene.in_store, None)

    report = check.run()

    assert report is not None
    assert scene.state(PLAIN) is FileState.UNVERIFIED
    assert scene.notices.told == []


def test_a_finding_writes_no_record(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.plant("puma.jpg")
    before = len(scene.world.outbox.appended)

    scene.run()

    assert len(scene.world.outbox.appended) == before


def test_a_store_that_lost_more_photos_than_one_read_names_gives_every_notice_its_photo(
    scene: StoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(store_check, "_NAMES_PER_READ", 2)
    for name in ("IMG_0001.JPG", PLAIN):
        scene.remove(name)
    scene.remove(GPS_PHOTO, SHARED)
    scene.remove(GPS_PHOTO, COORDINATORS)

    scene.run()
    scene.run()

    assert sorted(told["file"] for told in _texts(scene)) == ["IMG_0001.JPG", PLAIN, GPS_PHOTO]
