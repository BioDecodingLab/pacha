"""The check of the media in the cloud store, on Media's real file and its fake store.

A coordinator's computer imported one invented card of three photos, the last with GPS, and its
files lie in the store as a restore would put them. Each test spoils, removes or plants a file as
someone with edit rights on the folder would, runs the check, and reads what Media shows and what
the outbox holds (UC-10 E20, E24; D-584, D-956).
"""

import datetime as dt
import logging
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing
from pathlib import Path

import pytest
from pydantic import JsonValue

from pacha.local_api.core_thread import ThreadsApart
from pacha.media import records, restore_rows, store_marks
from pacha.media.store_check import STORE_CHECK_WORK, StoreCheck
from pacha.media.store_ports import StoredFile, StoreListing
from pacha.media.store_rules import StoreProblem
from pacha.shared_kernel.enumerations import FileState, FolderKind, Role
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import SequenceId
from pacha.shared_kernel.records import Record, make_record
from pacha.shared_kernel.work import ThreadApart
from tests.support.bus import arrival
from tests.support.media_upload import DeferredApart, InlineApart
from tests.support.media_world import FakeOutbox
from tests.support.restores import GPS_PHOTO, RestoreScene, restore_keys, restore_scene_in
from tests.support.store_check import COORDINATORS, OTHER_KEY, SHARED, StoreScene, name_in_store

PLAIN = "IMG_0002.JPG"
AVAILABLE = FileState.AVAILABLE
UNVERIFIED = FileState.UNVERIFIED


@pytest.fixture
def restore(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path) as made:
        yield made


@pytest.fixture
def unrecorded(restore: RestoreScene) -> StoreScene:
    made = StoreScene.over(restore.world)
    made.upload()
    return made


@pytest.fixture
def scene(unrecorded: StoreScene) -> StoreScene:
    unrecorded.record_whole()
    return unrecorded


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
    assert scene.findings() == [("Altered", name_in_store(scene, PLAIN))]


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
    unrecorded: StoreScene,
) -> None:
    unrecorded.remove(PLAIN)
    unrecorded.spoil(GPS_PHOTO, SHARED)

    unrecorded.run()

    assert {unrecorded.state(name) for name in unrecorded.files} == {AVAILABLE}
    assert unrecorded.findings() == []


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


def test_a_brought_photo_is_neither_planted_nor_missing(unrecorded: StoreScene) -> None:
    unrecorded.bring_photo()

    report = unrecorded.run()

    assert report is not None
    assert report.judgement.findings == ()
    assert unrecorded.findings() == []


def test_a_brought_photo_whose_file_is_altered_is_marked_until_its_file_matches_again(
    scene: StoreScene,
) -> None:
    photo = b"a reference photo of a puma"
    medium = scene.bring_photo(photo)
    scene.world.cloud.restored[medium, SHARED] = b"a photo of a puma from elsewhere"
    before = _records_made(scene)

    scene.run()

    marked = scene.brought_row(medium)
    assert (marked.file_state, marked.file_state_reason) == (UNVERIFIED.value, "Altered")
    assert scene.findings() == [(StoreProblem.ALTERED.value, str(medium))]
    assert _records_made(scene) == before
    scene.world.cloud.restored[medium, SHARED] = photo
    scene.run()
    lifted = scene.brought_row(medium)
    assert (lifted.file_state, lifted.file_state_reason) == (AVAILABLE.value, None)
    assert scene.findings() == []


def test_a_brought_photo_that_the_store_lost_is_missing(scene: StoreScene) -> None:
    medium = scene.bring_photo()
    del scene.world.cloud.restored[medium, SHARED]

    scene.run()

    assert scene.findings() == [(StoreProblem.MISSING.value, str(medium))]
    assert scene.brought_row(medium).file_state == UNVERIFIED.value


def test_the_record_of_a_marked_brought_photo_handed_again_leaves_the_mark(
    scene: StoreScene,
) -> None:
    medium = scene.bring_photo()
    scene.world.cloud.restored[medium, SHARED] = b"a photo of a puma from elsewhere"
    scene.run()
    record = next(r for r in scene.world.outbox.appended if r.type == "BroughtPhoto")

    scene.world.outbox.bus.hand_on_waiting([record])

    assert scene.brought_row(medium).file_state == UNVERIFIED.value
    assert scene.findings() == [(StoreProblem.ALTERED.value, str(medium))]


def test_a_planted_file_is_reported_even_before_its_card_is_recorded(
    unrecorded: StoreScene,
) -> None:
    unrecorded.plant("puma.jpg", COORDINATORS)

    unrecorded.run()

    assert unrecorded.findings() == [("Planted", "puma.jpg")]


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


def test_an_erased_medium_that_returns_is_deleted_at_once_and_reported(scene: StoreScene) -> None:
    scene.return_erased(PLAIN)
    medium = scene.medium(PLAIN)
    before = _records_made(scene)

    report = scene.run()

    assert report is not None
    assert [(f.problem, f.medium) for f in report.removed] == [(StoreProblem.ERASED_AGAIN, medium)]
    assert (medium, SHARED) not in scene.world.cloud.restored
    assert scene.world.cloud.deleted == [(SHARED, name_in_store(scene, PLAIN))]
    assert scene.findings() == [("ErasedAgain", name_in_store(scene, PLAIN))]
    assert _records_made(scene) == before


def test_the_report_of_a_deleted_file_stays_for_the_coordinators(scene: StoreScene) -> None:
    scene.return_erased(PLAIN)
    scene.run()

    scene.run()

    assert scene.findings() == [("ErasedAgain", name_in_store(scene, PLAIN))]


def test_a_store_that_refuses_the_deletion_keeps_the_file_for_the_next_run(
    scene: StoreScene,
) -> None:
    scene.return_erased(PLAIN)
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


def test_a_store_that_does_not_answer_ends_the_check_apart_with_no_log_line_and_no_change(
    scene: StoreScene, caplog: pytest.LogCaptureFixture
) -> None:
    scene.spoil(PLAIN)
    scene.plant()
    scene.run()
    kept = (scene.findings(), scene.state(PLAIN))
    assert kept == (
        [("Altered", name_in_store(scene, PLAIN)), ("Planted", "puma.jpg")],
        UNVERIFIED,
    )
    scene.world.cloud.answers = False

    with caplog.at_level(logging.WARNING), closing(ThreadsApart()) as apart:
        started = scene.check.start(apart)
        deadline = time.monotonic() + 60
        while apart.runs(STORE_CHECK_WORK):
            apart.run_waiting()
            assert time.monotonic() < deadline, "the check did not end"
            threading.Event().wait(0.01)

    # A silent store is no failure: the next exchange asks again, and the mark and the finding of
    # the earlier run stay until a listing says otherwise (QA-9).
    assert started
    assert caplog.records == []
    assert (scene.findings(), scene.state(PLAIN)) == kept


class _HandsBack:
    """Lists the store where the check starts and keeps each step it hands back for later.

    Attributes:
        steps: The steps that the core's thread would run, in the order handed back.
    """

    stopping = False

    def __init__(self) -> None:
        self.steps: list[Callable[[], None]] = []

    def runs(self, name: str) -> bool:
        del name  # This fake lists no running work, since it runs each work where it starts.
        return False

    def run_apart(self, name: str, work: Callable[[ThreadApart], None]) -> bool:
        del name  # The same reason: the fake runs the work at once, whatever its name.
        work(self)
        return True

    def hand_back(self, step: Callable[[], None]) -> None:
        self.steps.append(step)

    def hand_back_conclusion(self, step: Callable[[], None]) -> None:
        self.steps.append(step)


def test_the_check_apart_deletes_an_erased_file_that_came_back(scene: StoreScene) -> None:
    scene.return_erased(PLAIN)

    assert scene.check.start(InlineApart())

    assert scene.world.cloud.deleted == [(SHARED, name_in_store(scene, PLAIN))]


def test_a_file_that_replaced_the_returned_one_while_the_store_was_listed_stays(
    scene: StoreScene,
) -> None:
    # A listing takes minutes, and an upload may meanwhile put the file of another photo with the
    # same path there, as a second card folder of one name brings it (SC22).
    scene.return_erased(PLAIN)
    apart = DeferredApart()
    assert scene.check.start(apart)
    scene.spoil(PLAIN)

    apart.run_waiting()

    assert scene.world.cloud.deleted == []
    assert (scene.medium(PLAIN), SHARED) in scene.world.cloud.restored


def test_the_check_apart_only_lists_the_store_and_hands_back_every_write(
    scene: StoreScene,
) -> None:
    scene.spoil(PLAIN)
    apart = _HandsBack()

    started = scene.check.start(apart)

    # Only the core's thread writes Media's file, so the thread apart changes nothing (D-1057).
    assert started
    assert scene.findings() == []
    assert scene.state(PLAIN) == AVAILABLE
    for step in apart.steps:
        step()
    assert scene.state(PLAIN) == UNVERIFIED
    assert [problem for problem, _ in scene.findings()] == ["Altered"]


def test_a_card_upload_that_arrives_while_the_store_is_listed_waits_for_the_next_run(
    unrecorded: StoreScene,
) -> None:
    medium = unrecorded.medium(PLAIN)
    original = unrecorded.world.cloud.restored[medium, SHARED]
    unrecorded.remove(PLAIN)
    apart = _HandsBack()

    # The importing computer still uploads the file when the store is listed, and its CardUpload
    # follows the upload, so the listing cannot have seen the file (UC-10 E20.1).
    assert unrecorded.check.start(apart)
    unrecorded.world.cloud.restored[medium, SHARED] = original
    unrecorded.record_whole()
    for step in apart.steps:
        step()

    assert unrecorded.findings() == []
    assert unrecorded.state(PLAIN) is AVAILABLE
    unrecorded.remove(PLAIN)
    unrecorded.run()
    assert unrecorded.findings() == [(StoreProblem.MISSING.value, str(medium))]


def test_a_brought_photo_whose_record_arrives_while_the_store_is_listed_is_not_missing(
    unrecorded: StoreScene,
) -> None:
    apart = _HandsBack()

    # An expert's photo reaches the store and its record arrives after the listing began (MA15).
    assert unrecorded.check.start(apart)
    medium = unrecorded.bring_photo()
    for step in apart.steps:
        step()

    assert unrecorded.findings() == []
    assert unrecorded.brought_row(medium).file_state == AVAILABLE.value


def test_a_computer_whose_person_is_no_coordinator_starts_no_check(scene: StoreScene) -> None:
    scene.hold_roles(Role.ANNOTATOR)
    scene.spoil(PLAIN)
    apart = _HandsBack()

    started = scene.check.start(apart)

    assert not started
    assert not apart.steps
    assert scene.state(PLAIN) is AVAILABLE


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

    restore.world.shell.later()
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
    found_at = scene.finding_of(str(scene.medium(PLAIN))).found_at
    assert scene.world.media_by_name()[PLAIN].file_state_since == found_at
    scene.world.cloud.restored[scene.medium(PLAIN), SHARED] = scene.files[PLAIN]
    scene.run()
    assert (scene.state(PLAIN), scene.reason(PLAIN)) == (AVAILABLE, None)


def test_a_record_that_changes_the_state_ends_the_mark(
    scene: StoreScene, restore: RestoreScene
) -> None:
    scene.spoil(PLAIN)
    scene.run()
    scene.world.shell.later()

    restore.set_state(PLAIN, FileState.ERASED)

    assert scene.state(PLAIN) is FileState.ERASED
    assert scene.findings() == []


def test_a_grouping_record_of_a_marked_medium_carries_the_state_before_the_mark(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, FileState.IN_THE_RECYCLE_BIN, "a coordinator binned it")
    since = restore.row(PLAIN).file_state_since
    scene.spoil(PLAIN)
    scene.run()
    scene.world.cloud.restored[scene.medium(PLAIN), SHARED] = scene.files[PLAIN]

    with scene.world.own.bound():
        found = restore_rows.find_medium(scene.medium(PLAIN))
        kept = store_marks.kept_by_medium()
    assert found is not None  # nosec B101 # The scene imported the card.
    sequence = SequenceId(uuid.UUID(found[0].sequence))
    body = records.regrouped_body(*found, sequence, kept[str(scene.medium(PLAIN))])

    assert body["file_state"] == FileState.IN_THE_RECYCLE_BIN.value
    assert body["file_state_reason"] == "a coordinator binned it"
    assert body["file_state_since"] == since


def test_a_medium_whose_import_left_it_unverified_is_never_reported_missing(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, UNVERIFIED)
    scene.remove(PLAIN)

    scene.run()

    assert scene.findings() == []
    assert scene.reason(PLAIN) is None


def test_a_coordinator_whose_access_ended_on_this_computer_checks_and_deletes_nothing(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, FileState.ERASED)
    scene.spoil(GPS_PHOTO, SHARED)
    scene.lose_access()

    report = scene.run()

    assert report is None
    assert scene.world.cloud.deleted == []
    assert scene.findings() == []
    assert scene.state(GPS_PHOTO) is AVAILABLE


class _WithoutTheCoordinatorsFolder:
    """The store as a computer sees it that does not reach the coordinators' folder (D-354)."""

    def __init__(self, listing: StoreListing) -> None:
        self._listing = listing

    def listing(self, folder: FolderKind) -> list[StoredFile]:
        if folder is COORDINATORS:
            message = "this computer does not reach the coordinators' folder"
            raise PermissionError(message)
        return self._listing.listing(folder)

    def sha256_of(self, folder: FolderKind, name: str) -> str | None:
        return self._listing.sha256_of(folder, name)

    def delete_file(self, folder: FolderKind, name: str) -> None:
        self._listing.delete_file(folder, name)

    def reachable(self) -> bool:
        return self._listing.reachable()


def test_a_coordinators_folder_that_this_computer_does_not_reach_is_left_unread(
    scene: StoreScene,
) -> None:
    scene.spoil(PLAIN)
    scene.remove(GPS_PHOTO, COORDINATORS)
    listing = _WithoutTheCoordinatorsFolder(scene.world.cloud)

    check = StoreCheck(scene.world.own, scene.world.ports, listing, scene.in_store, scene.notices)

    report = check.run()

    assert report is not None
    assert scene.state(PLAIN) is UNVERIFIED
    assert scene.state(GPS_PHOTO) is AVAILABLE
    assert scene.findings() == [("Altered", name_in_store(scene, PLAIN))]


def test_a_listing_that_fails_while_the_store_answers_marks_nothing(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.world.cloud.fails_listing = True

    report = scene.run()

    assert report is None
    assert scene.findings() == []
    assert {scene.state(name) for name in scene.files} == {AVAILABLE}


def test_the_finding_of_a_deleted_file_says_that_the_check_deleted_it(scene: StoreScene) -> None:
    scene.return_erased(PLAIN)

    scene.run()

    assert scene.finding_of(_erased_key(scene)).removed


def test_the_finding_of_a_file_that_the_store_refused_to_delete_says_that_it_stays(
    scene: StoreScene,
) -> None:
    scene.return_erased(PLAIN)
    scene.world.cloud.refuses_deletes = True

    scene.run()

    assert not scene.finding_of(_erased_key(scene)).removed


def test_the_finding_of_a_deleted_file_keeps_that_the_check_deleted_it_at_a_later_run(
    scene: StoreScene,
) -> None:
    scene.return_erased(PLAIN)
    scene.run()
    scene.put_back(PLAIN)
    scene.world.cloud.refuses_deletes = True

    scene.run()

    assert scene.finding_of(_erased_key(scene)).removed


def test_a_second_run_keeps_the_time_that_the_first_run_found_the_mark(scene: StoreScene) -> None:
    scene.spoil(PLAIN)
    scene.run()
    first = scene.finding_of(str(scene.medium(PLAIN))).found_at
    marked_at = scene.world.media_by_name()[PLAIN].file_state_since
    scene.world.shell.later(10)

    scene.run()

    second = str(to_column(scene.world.shell.clock.now()))
    assert second != first
    assert scene.finding_of(str(scene.medium(PLAIN))).found_at == first
    assert scene.finding_of(str(scene.medium(PLAIN))).last_found_at == second
    assert marked_at == first
    assert scene.world.media_by_name()[PLAIN].file_state_since == first


def test_a_restore_made_between_two_runs_leaves_the_mark_that_the_second_run_confirmed(
    scene: StoreScene, restore: RestoreScene
) -> None:
    scene.spoil(PLAIN)
    scene.run()
    scene.world.shell.later()
    restored_at = str(to_column(scene.world.shell.clock.now()))
    scene.world.shell.later()
    scene.run()

    restore.append("CardMedium", _body_with(scene, PLAIN, AVAILABLE, None, restored_at))

    assert scene.state(PLAIN) is UNVERIFIED
    assert scene.reason(PLAIN) == StoreProblem.ALTERED.value
    assert scene.finding_of(str(scene.medium(PLAIN))).kept_since == restored_at


def test_a_marked_medium_in_the_recycle_bin_gets_its_state_reason_and_time_back(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, FileState.IN_THE_RECYCLE_BIN, "a coordinator binned it")
    before = restore.row(PLAIN)
    kept = (before.file_state, before.file_state_reason, before.file_state_since)
    scene.spoil(PLAIN)
    scene.run()
    # The finding stands, and the row still says «Papelera», so no member sees the file (D-1012).
    assert scene.state(PLAIN) is FileState.IN_THE_RECYCLE_BIN
    assert scene.finding_of(str(scene.medium(PLAIN))).problem == StoreProblem.ALTERED.value
    scene.world.cloud.restored[scene.medium(PLAIN), SHARED] = scene.files[PLAIN]

    scene.run()

    after = restore.row(PLAIN)
    assert (after.file_state, after.file_state_reason, after.file_state_since) == kept
    assert after.file_state == FileState.IN_THE_RECYCLE_BIN.value
    assert scene.findings() == []


def test_a_restore_record_ends_a_mark_whose_state_never_had_a_time(
    scene: StoreScene, restore: RestoreScene
) -> None:
    scene.spoil(PLAIN)
    scene.run()
    scene.world.shell.later()
    restored_at = str(to_column(scene.world.shell.clock.now()))

    restore.append("CardMedium", _body_with(scene, PLAIN, AVAILABLE, None, restored_at))

    assert scene.state(PLAIN) is AVAILABLE
    assert scene.reason(PLAIN) is None
    assert scene.findings() == []


@pytest.mark.parametrize(
    ("minutes_after", "ends"),
    [(-1, False), (0, False), (1, True)],
    ids=["earlier", "same", "later"],
)
def test_a_record_that_gives_the_kept_state_again_ends_the_mark_only_at_a_later_time(
    scene: StoreScene, restore: RestoreScene, minutes_after: int, *, ends: bool
) -> None:
    restore.set_state(PLAIN, AVAILABLE)
    scene.spoil(PLAIN)
    scene.run()

    since = _minutes_from_found_at(scene, PLAIN, minutes_after)

    restore.append("CardMedium", _body_with(scene, PLAIN, AVAILABLE, None, since))

    assert (scene.state(PLAIN) is AVAILABLE) is ends
    assert (scene.findings() == []) is ends


@pytest.mark.parametrize(
    ("minutes_after", "ends"), [(-1, False), (1, True)], ids=["earlier", "later"]
)
def test_a_record_that_carries_another_state_ends_the_mark_only_at_a_later_time(
    scene: StoreScene, restore: RestoreScene, minutes_after: int, *, ends: bool
) -> None:
    restore.set_state(PLAIN, FileState.IN_THE_RECYCLE_BIN, "a coordinator binned it")
    scene.spoil(PLAIN)
    scene.run()
    since = _minutes_from_found_at(scene, PLAIN, minutes_after)

    restore.append("CardMedium", _body_with(scene, PLAIN, FileState.RETAINED, None, since))

    assert (scene.state(PLAIN) is FileState.RETAINED) is ends
    assert (scene.findings() == []) is ends


def test_a_record_that_leaves_the_mark_gives_the_state_that_the_lift_returns(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, FileState.IN_THE_RECYCLE_BIN, "a coordinator binned it")
    scene.spoil(PLAIN)
    scene.run()
    since = _minutes_from_kept_time(scene, PLAIN, 0)
    restore.append(
        "CardMedium", _body_with(scene, PLAIN, FileState.RETAINED, "a coordinator kept it", since)
    )
    assert scene.state(PLAIN) is UNVERIFIED
    scene.world.cloud.restored[scene.medium(PLAIN), SHARED] = scene.files[PLAIN]

    scene.run()

    after = restore.row(PLAIN)
    assert (after.file_state, after.file_state_reason, after.file_state_since) == (
        FileState.RETAINED.value,
        "a coordinator kept it",
        to_column(dt.datetime.fromisoformat(since)),
    )
    assert scene.findings() == []


def test_a_stale_record_leaves_the_kept_state_and_the_time_of_the_finding(
    scene: StoreScene, restore: RestoreScene
) -> None:
    restore.set_state(PLAIN, AVAILABLE)
    scene.spoil(PLAIN)
    scene.run()
    key = str(scene.medium(PLAIN))
    found_at, kept_since = scene.finding_of(key).found_at, scene.finding_of(key).kept_since
    stale = _minutes_from_kept_time(scene, PLAIN, -24 * 60)

    restore.append("CardMedium", _body_with(scene, PLAIN, FileState.LOST, "stale", stale))

    assert scene.finding_of(key).kept_since == kept_since
    assert scene.finding_of(key).kept_state == AVAILABLE.value
    scene.run()
    assert scene.finding_of(key).found_at == found_at
    restore.append("CardMedium", _body_with(scene, PLAIN, AVAILABLE, None, found_at))
    assert scene.state(PLAIN) is UNVERIFIED
    assert scene.finding_of(key).kept_since == found_at


def test_an_older_act_that_arrives_after_a_later_record_keeps_the_mark(
    scene: StoreScene, restore: RestoreScene
) -> None:
    # An annotator sent the sequence to repair during an outage, and her record arrives last.
    since = scene.world.shell.clock.now()
    repair = _record_with(
        scene, _body_with(scene, PLAIN, FileState.UNREADABLE, None, str(to_column(since)))
    )
    scene.world.shell.later()
    restore.append("CardMedium", _body_again(scene, PLAIN))
    scene.spoil(PLAIN)
    scene.run()

    scene.world.outbox.append(repair)

    finding = scene.finding_of(str(scene.medium(PLAIN)))
    assert (scene.state(PLAIN), scene.reason(PLAIN)) == (UNVERIFIED, StoreProblem.ALTERED.value)
    assert finding.kept_state == FileState.UNREADABLE.value


def test_an_erasure_ends_the_mark_that_a_check_set_after_the_act_and_nobody_is_told(
    scene: StoreScene,
) -> None:
    # Another computer erased the photo and removed its file, and this computer's check met the
    # missing file before the next exchange brought the act (UC-10 V7.2).
    since = str(to_column(scene.world.shell.clock.now()))
    erasure = _record_with(scene, _body_with(scene, PLAIN, FileState.ERASED, "asked for", since))
    scene.world.shell.later()
    scene.take_files(PLAIN)
    scene.run()
    marked = scene.state(PLAIN)

    scene.world.outbox.append(erasure)
    arrived = scene.state(PLAIN), scene.findings()
    scene.run()

    assert marked is UNVERIFIED
    assert arrived == (scene.state(PLAIN), scene.findings()) == (FileState.ERASED, [])
    assert scene.notices.told == []


@pytest.mark.parametrize(
    ("history", "then_a_record_without_time"),
    [
        ([], False),
        ([(AVAILABLE, None)], False),
        ([(FileState.IN_THE_RECYCLE_BIN, "a coordinator binned it")], False),
        ([(FileState.IN_THE_RECYCLE_BIN, "a coordinator binned it"), (AVAILABLE, None)], False),
        ([(AVAILABLE, None)], True),
    ],
    ids=[
        "import only",
        "restored",
        "in the recycle bin",
        "in the recycle bin and back",
        "restored, then a record of a computer that had not received it",
    ],
)
def test_a_replay_of_the_records_leaves_each_mark_as_it_found_it(
    scene: StoreScene,
    restore: RestoreScene,
    history: list[tuple[FileState, str | None]],
    *,
    then_a_record_without_time: bool,
) -> None:
    for state, reason in history:
        restore.set_state(PLAIN, state, reason)
    if then_a_record_without_time:
        # A computer that had not received the restore corrects the card's clock, and its record
        # carries the import's state with no time. Made later, it gives the rows that state.
        restore.append("CardMedium", _body_with(scene, PLAIN, AVAILABLE, None, None))
    scene.spoil(PLAIN)
    scene.run()
    marked = _marked(scene)

    _replay_every_record(scene)

    assert _marked(scene) == marked
    binned = bool(history) and history[-1][0] is FileState.IN_THE_RECYCLE_BIN
    mark = (UNVERIFIED.value, StoreProblem.ALTERED.value)
    assert marked[0] == ((history[-1][0].value, history[-1][1]) if binned else mark)


def _marked(scene: StoreScene) -> tuple[tuple[str, str | None], tuple[str | None, ...]]:
    """Give what a mark shows in the row of the plain photo, and what its finding keeps."""
    shown = (scene.state(PLAIN).value, scene.reason(PLAIN))
    finding = scene.finding_of(str(scene.medium(PLAIN)))
    return shown, (
        finding.found_at,
        finding.kept_state,
        finding.kept_reason,
        finding.kept_since,
    )


def _replay_every_record(scene: StoreScene) -> None:
    """Make the bus hand Media every record again, in arrival order, after a late one.

    A record that lands before the checkpoint makes the subscriber clear the rows that the
    handlers derived and replay every arrived record (D-597).
    """
    outbox = scene.world.outbox
    assert isinstance(outbox, FakeOutbox)  # nosec B101 # The world's fake outbox feeds the bus.
    history = outbox.waiting.history
    for minute, record in enumerate(outbox.appended, start=10):
        history.land(arrival(record, minute))
    outbox.bus.catch_up()
    history.land(arrival(outbox.appended[0], 5))
    outbox.bus.catch_up()


def _erased_key(scene: StoreScene) -> str:
    """Name the row of the finding «ErasedAgain» for the file of the plain photo."""
    return f"{SHARED.value}|{name_in_store(scene, PLAIN)}"


def _body_with(
    scene: StoreScene, name: str, state: FileState, reason: str | None, since: str | None
) -> dict[str, JsonValue]:
    """Give the body of another computer's record of the medium: a state and its time, or none.

    A state that takes the file out of «Papelera» comes from her restore, which names itself.
    """
    with scene.world.own.bound():
        found = restore_rows.find_medium(scene.medium(name))
        assert found is not None  # nosec B101 # The scene imported the card.
        changes: dict[str, JsonValue] = {
            "file_state": state.value,
            "file_state_reason": reason,
            "file_state_since": since,
        }
        if since is not None:
            changes |= restore_keys(found, state, dt.datetime.fromisoformat(since))
        return records.medium_body(*found, changes)


def _record_with(scene: StoreScene, body: dict[str, JsonValue]) -> Record:
    """Make a medium's record at the clock's present time, which reaches Media only later."""
    return make_record(
        scene.world.shell.clock,
        record_type="CardMedium",
        version=records.RECORD_VERSION,
        author=scene.world.coordinator,
        key=OTHER_KEY,
        body=body,
        superseded_record=scene.world.outbox.appended[-1].identifier,
    )


def _minutes_from_found_at(scene: StoreScene, name: str, minutes: int) -> str:
    """Give a time some minutes from the time at which the check found the mark."""
    found_at = scene.finding_of(str(scene.medium(name))).found_at
    return str(dt.datetime.fromisoformat(found_at) + dt.timedelta(minutes=minutes))


def _minutes_from_kept_time(scene: StoreScene, name: str, minutes: int) -> str:
    """Give a time some minutes from the time of the state that the mark kept."""
    kept = scene.finding_of(str(scene.medium(name))).kept_since
    assert kept is not None  # nosec B101 # The test gave the state before the mark a time.
    return str(dt.datetime.fromisoformat(kept) + dt.timedelta(minutes=minutes))


def _body_again(scene: StoreScene, name: str) -> dict[str, JsonValue]:
    """Give the body that another computer's record of the medium carries: its state as before."""
    with scene.world.own.bound():
        found = restore_rows.find_medium(scene.medium(name))
        assert found is not None  # nosec B101 # The scene imported the card.
        changes: dict[str, JsonValue] = {
            "file_state": AVAILABLE.value,
            "file_state_reason": None,
            "file_state_since": None,
        }
        return records.medium_body(*found, changes)
