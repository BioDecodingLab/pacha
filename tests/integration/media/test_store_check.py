"""The check of the media in the cloud store, on Media's real file and its fake store.

A coordinator's computer imported one invented card of three photos, the last with GPS, and its
files lie in the store as a restore would put them. Each test spoils, removes or plants a file as
someone with edit rights on the folder would, runs the check, and reads what Media shows and what
the outbox holds (UC-10 E20, E24; D-584, D-956).
"""

import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from pydantic import JsonValue

from pacha.media import records, restore_rows, store_marks
from pacha.media.store_rules import StoreProblem
from pacha.shared_kernel.enumerations import FileState, Role
from pacha.shared_kernel.identifiers import SequenceId
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_scene_in
from tests.support.store_check import COORDINATORS, SHARED, StoreScene

PLAIN = "IMG_0002.JPG"
AVAILABLE = FileState.AVAILABLE
UNVERIFIED = FileState.UNVERIFIED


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


def _records_made(scene: StoreScene) -> int:
    return len(scene.world.outbox.appended)


def test_a_store_that_holds_every_file_marks_nothing(scene: StoreScene) -> None:
    before = _records_made(scene)

    report = scene.run()

    assert report is not None
    assert report.judgement.findings == ()
    assert {scene.state(name) for name in scene.files} == {AVAILABLE}
    assert scene.findings() == []
    assert _records_made(scene) == before


def test_an_altered_file_marks_its_medium_unverified_and_no_other(scene: StoreScene) -> None:
    scene.spoil(PLAIN)

    scene.run()

    assert scene.state(PLAIN) is UNVERIFIED
    assert scene.reason(PLAIN) == StoreProblem.ALTERED.value
    assert {scene.state(name) for name in scene.files if name != PLAIN} == {AVAILABLE}
    assert scene.findings() == [("Altered", str(scene.medium(PLAIN)))]


def test_a_missing_file_marks_its_medium_unverified(scene: StoreScene) -> None:
    scene.remove(PLAIN)

    scene.run()

    assert scene.state(PLAIN) is UNVERIFIED
    assert scene.reason(PLAIN) == StoreProblem.MISSING.value
    assert scene.findings() == [("Missing", str(scene.medium(PLAIN)))]


def test_an_altered_members_copy_of_a_photo_with_gps_marks_it(scene: StoreScene) -> None:
    scene.spoil(GPS_PHOTO, SHARED)

    scene.run()

    assert scene.state(GPS_PHOTO) is UNVERIFIED


def test_a_missing_original_of_a_photo_with_gps_marks_it(scene: StoreScene) -> None:
    scene.remove(GPS_PHOTO, COORDINATORS)

    scene.run()

    assert scene.state(GPS_PHOTO) is UNVERIFIED


def test_no_batch_offers_a_marked_medium_until_it_is_verified_again(scene: StoreScene) -> None:
    assert scene.offered(PLAIN)
    scene.spoil(PLAIN)

    scene.run()

    assert not scene.offered(PLAIN)


def test_a_file_that_returns_with_its_fingerprint_is_verified_again_by_itself(
    scene: StoreScene,
) -> None:
    original = scene.world.cloud.restored[scene.medium(PLAIN), SHARED]
    scene.spoil(PLAIN)
    scene.run()
    before = _records_made(scene)

    scene.world.cloud.restored[scene.medium(PLAIN), SHARED] = original
    report = scene.run()

    assert report is not None
    assert scene.state(PLAIN) is AVAILABLE
    assert scene.reason(PLAIN) is None
    assert scene.findings() == []
    assert _records_made(scene) == before


def test_a_second_run_with_nothing_new_changes_nothing(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.plant()
    scene.run()
    before = (scene.findings(), scene.world.snapshot(with_list=False))

    scene.run()

    assert (scene.findings(), scene.world.snapshot(with_list=False)) == before


def test_no_file_is_missing_before_the_importing_computer_recorded_its_card(
    scene: StoreScene,
) -> None:
    scene.in_store.cards.clear()
    scene.remove(PLAIN)
    scene.spoil(GPS_PHOTO, SHARED)

    scene.run()

    assert {scene.state(name) for name in scene.files} == {AVAILABLE}
    assert scene.findings() == []


def test_a_file_that_no_import_names_is_planted_and_stays_where_it_is(scene: StoreScene) -> None:
    scene.plant("puma.jpg")
    before = _records_made(scene)

    report = scene.run()

    assert report is not None
    assert scene.findings() == [("Planted", "puma.jpg")]
    assert (SHARED, "puma.jpg") in scene.world.cloud.planted
    assert scene.world.cloud.deleted == []
    assert {scene.state(name) for name in scene.files} == {AVAILABLE}
    assert len(scene.world.card_media()) == 3
    assert _records_made(scene) == before


def test_a_planted_file_is_reported_even_before_its_card_is_recorded(scene: StoreScene) -> None:
    scene.in_store.cards.clear()
    scene.plant("puma.jpg", COORDINATORS)

    scene.run()

    assert scene.findings() == [("Planted", "puma.jpg")]


def test_a_planted_file_that_leaves_ends_its_finding(scene: StoreScene) -> None:
    scene.plant("puma.jpg")
    scene.run()

    del scene.world.cloud.planted[SHARED, "puma.jpg"]
    scene.run()

    assert scene.findings() == []


def test_an_erased_medium_is_not_missing_and_a_restore_skips_it(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, FileState.ERASED, "the photographed person asked for it")
    scene.remove(PLAIN)

    scene.run()

    assert scene.findings() == []
    assert scene.state(PLAIN) is FileState.ERASED


def test_a_retained_medium_in_the_coordinators_folder_is_not_missing(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, FileState.RETAINED)
    medium = scene.medium(PLAIN)
    scene.world.cloud.restored[medium, COORDINATORS] = scene.world.cloud.restored.pop(
        (medium, SHARED)
    )

    scene.run()

    assert scene.findings() == []


def test_an_erased_medium_that_returns_is_deleted_at_once_and_reported(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, FileState.ERASED, "the photographed person asked for it")
    medium = scene.medium(PLAIN)
    before = _records_made(scene)

    report = scene.run()

    assert report is not None
    assert [(f.problem, f.medium) for f in report.removed] == [(StoreProblem.ERASED_AGAIN, medium)]
    assert (medium, SHARED) not in scene.world.cloud.restored
    assert scene.world.cloud.deleted == [(SHARED, str(medium))]
    assert scene.findings() == [("ErasedAgain", str(medium))]
    assert _records_made(scene) == before


def test_the_report_of_a_deleted_file_stays_for_the_coordinators(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, FileState.ERASED)
    scene.run()

    scene.run()

    assert scene.findings() == [("ErasedAgain", str(scene.medium(PLAIN)))]


def test_a_store_that_refuses_the_deletion_keeps_the_file_for_the_next_run(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, FileState.ERASED)
    scene.world.cloud.refuses_deletes = True
    scene.run()
    assert (scene.medium(PLAIN), SHARED) in scene.world.cloud.restored

    scene.world.cloud.refuses_deletes = False
    scene.run()

    assert (scene.medium(PLAIN), SHARED) not in scene.world.cloud.restored


def test_a_store_that_does_not_answer_leaves_every_mark_as_it_was(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.run()
    marked = (scene.findings(), scene.state(PLAIN))

    scene.world.cloud.answers = False
    report = scene.run()

    assert report is None
    assert (scene.findings(), scene.state(PLAIN)) == marked


def test_a_computer_whose_person_is_no_coordinator_checks_nothing(scene: StoreScene) -> None:
    scene.hold_roles(Role.ANNOTATOR)
    scene.spoil(PLAIN)

    assert scene.run() is None
    assert scene.state(PLAIN) is AVAILABLE


def test_a_computer_whose_key_names_no_person_checks_nothing(scene: StoreScene) -> None:
    scene.forget_computer()
    scene.spoil(PLAIN)

    assert scene.run() is None


def test_a_restore_from_the_backup_makes_the_marked_photo_verified_again(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.back_up()
    scene.spoil(PLAIN)
    scene.run()
    assert scene.state(PLAIN) is UNVERIFIED

    restore.world.service.restore_from_backup(
        restore.world.coordinator, restore.request(), "a long enough backup password"
    )
    restore.world.shell.later()

    assert scene.state(PLAIN) is AVAILABLE
    assert scene.findings() == []
    assert scene.offered(PLAIN)
    scene.run()
    assert scene.state(PLAIN) is AVAILABLE


def test_a_record_that_carries_the_state_before_the_mark_leaves_the_mark(
    scene: StoreScene, restore: RestoreScene
) -> None:
    scene.spoil(PLAIN)
    scene.run()

    restore.append("CardMedium", _body_again(scene, PLAIN))

    assert scene.state(PLAIN) is UNVERIFIED
    assert scene.reason(PLAIN) == StoreProblem.ALTERED.value
    scene.world.cloud.restored[scene.medium(PLAIN), SHARED] = scene.files[PLAIN]
    scene.run()
    assert scene.state(PLAIN) is AVAILABLE
    assert scene.reason(PLAIN) == "kept by a later record"


def test_a_record_that_changes_the_state_ends_the_mark(
    scene: StoreScene, restore: RestoreScene
) -> None:
    scene.spoil(PLAIN)
    scene.run()

    restore.set_state(PLAIN, FileState.ERASED)

    assert scene.state(PLAIN) is FileState.ERASED
    assert scene.findings() == []


def test_a_grouping_record_of_a_marked_medium_carries_the_state_before_the_mark(
    scene: StoreScene,
) -> None:
    scene.spoil(PLAIN)
    scene.run()
    scene.world.cloud.restored[scene.medium(PLAIN), SHARED] = scene.files[PLAIN]

    with scene.world.own.bound():
        found = restore_rows.find_medium(scene.medium(PLAIN))
        kept = store_marks.kept_by_medium()
    assert found is not None  # nosec B101 # The scene imported the card.
    sequence = SequenceId(uuid.UUID(found[0].sequence))
    body = records.regrouped_body(*found, sequence, kept[str(scene.medium(PLAIN))])

    assert body["file_state"] == AVAILABLE.value
    assert body["file_state_reason"] is None


def test_a_medium_whose_import_left_it_unverified_is_never_reported_missing(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, UNVERIFIED)
    scene.remove(PLAIN)

    scene.run()

    assert scene.findings() == []
    assert scene.reason(PLAIN) is None


def _body_again(scene: StoreScene, name: str) -> dict[str, JsonValue]:
    """Give the body that another computer's record of the medium carries: its state as before."""
    with scene.world.own.bound():
        found = restore_rows.find_medium(scene.medium(name))
        assert found is not None  # nosec B101 # The scene imported the card.
        changes: dict[str, JsonValue] = {
            "file_state": AVAILABLE.value,
            "file_state_reason": "kept by a later record",
            "file_state_since": None,
        }
        return records.medium_body(*found, changes)
