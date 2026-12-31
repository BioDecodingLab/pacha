"""The acts that set damaged media aside, with Media's real file (UC-02 E1, E14; UC-16 E1, E10).

The card's first sequence holds IMG_0001 and IMG_0002, and its second holds IMG_0003 alone, a
photo with GPS (tests/support/restores.py). A photo fails to open when its copy in the fake store
and its copy in the fake cloud store both fail to decode.
"""

import datetime as dt
import itertools
import uuid
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

import pytest
from pydantic import JsonValue

from pacha.desktop_shell.notice_board import read_body
from pacha.desktop_shell.reactions import RepairBody
from pacha.media import records
from pacha.media.records import RowHandler
from pacha.media.tables import CardFailureRow, PhotoTransferRow
from pacha.shared_kernel.dtos import IndividualAnswer, UnsavedWork
from pacha.shared_kernel.enumerations import (
    CardProblem,
    FileState,
    IndividualAnswerKind,
    TaskKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import CardId, MediaId, SequenceId, TaskId, TrackId
from pacha.shared_kernel.records import Record
from tests.support.media import FakeLocalWork
from tests.support.restores import RestoreScene, restore_scene_in

FIRST, SECOND = "IMG_0001.JPG", "IMG_0002.JPG"
"""The two photos of the card's first sequence."""

WORK = UnsavedWork(tracks=(), track_answers=(), chosen_value="Odocoileus virginianus")
"""The work that Nora had done when the photo failed."""

TRACK = TrackId(uuid.UUID(int=77))
"""The track of the animal whose view fails, an invented one."""


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[RestoreScene]:
    with restore_scene_in(tmp_path) as made:
        yield made


def _work_of(scene: RestoreScene) -> FakeLocalWork:
    work = scene.world.ports.local_work
    assert isinstance(work, FakeLocalWork)
    return work


def _spoil(scene: RestoreScene, file_name: str) -> None:
    """Make the photo's copy on this computer fail to decode."""
    medium = scene.medium(file_name)
    with scene.world.own.bound():
        found = records.media_named([medium])[0]
    scene.world.store.copies[PurePosixPath(found.store_path)] = b"not a photo"


def _sequence(scene: RestoreScene, file_name: str) -> SequenceId:
    with scene.world.own.bound():
        return SequenceId(uuid.UUID(scene.sequence_of(file_name).id))


def _send(scene: RestoreScene, file_name: str, work: UnsavedWork | None = WORK) -> None:
    scene.world.service.send_sequence_to_repair(
        scene.world.shell.member, _sequence(scene, file_name), work
    )


def _made_since(scene: RestoreScene, before: int) -> list[Record]:
    return scene.world.outbox.appended[before:]


def test_a_photo_that_fails_to_open_makes_its_sequence_unreadable_and_keeps_the_work(
    scene: RestoreScene,
) -> None:
    _spoil(scene, SECOND)
    before = len(scene.world.outbox.appended)

    _send(scene, FIRST)

    made = _made_since(scene, before)
    assert [(r.type, r.body["id"]) for r in made] == [("CardMedium", str(scene.medium(SECOND)))]
    row = scene.row(SECOND)
    assert row.file_state == FileState.UNREADABLE.value
    assert row.file_state_since == made[0].body["since"]
    assert scene.row(FIRST).file_state == FileState.AVAILABLE.value
    assert _work_of(scene).kept == {(scene.world.shell.member, _sequence(scene, FIRST)): WORK}


def test_every_failing_photo_gets_a_record_that_shares_one_instant(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    _spoil(scene, FIRST)
    _spoil(scene, SECOND)
    clock = scene.world.shell.clock
    start, ticks = clock.now(), itertools.count()
    # The clock moves a second at each read, so a medium that read it again would differ.
    monkeypatch.setattr(clock, "now", lambda: start + dt.timedelta(seconds=next(ticks)))
    before = len(scene.world.outbox.appended)

    _send(scene, FIRST)

    made = _made_since(scene, before)
    assert len(made) == 2
    assert len({record.body["since"] for record in made}) == 1
    assert {record.body["act"] for record in made} == {"send_sequence_to_repair"}


def test_the_record_of_a_repair_names_its_command_its_medium_and_its_instant_for_the_shell(
    scene: RestoreScene,
) -> None:
    _spoil(scene, SECOND)
    before = len(scene.world.outbox.appended)

    _send(scene, FIRST)

    notice = read_body(RepairBody, _made_since(scene, before)[0])
    assert notice is not None
    assert (notice.act, notice.media, notice.sequence) == (
        "send_sequence_to_repair",
        scene.medium(SECOND),
        _sequence(scene, FIRST),
    )
    assert notice.since == scene.world.shell.clock.now()


def test_a_photo_missing_here_comes_again_from_the_cloud_store_and_then_opens(
    scene: RestoreScene,
) -> None:
    medium = scene.medium(SECOND)
    with scene.world.own.bound():
        path = PurePosixPath(records.media_named([medium])[0].store_path)
    scene.world.cloud.files[medium] = scene.world.store.copies.pop(path)

    with pytest.raises(ValueError, match="fails to open"):
        _send(scene, FIRST)

    assert scene.row(SECOND).file_state == FileState.AVAILABLE.value
    assert medium in scene.world.cloud.fetched


def test_a_photo_that_neither_this_computer_nor_the_cloud_store_holds_fails_to_open(
    scene: RestoreScene,
) -> None:
    with scene.world.own.bound():
        path = PurePosixPath(records.media_named([scene.medium(SECOND)])[0].store_path)
    del scene.world.store.copies[path]

    _send(scene, FIRST)

    assert scene.row(SECOND).file_state == FileState.UNREADABLE.value


def test_a_sequence_whose_photos_all_open_is_refused_and_keeps_no_work(
    scene: RestoreScene,
) -> None:
    before = scene.snapshot()

    with pytest.raises(ValueError, match="fails to open"):
        _send(scene, FIRST)

    assert scene.snapshot() == before
    assert not _work_of(scene).kept


def test_a_repair_names_a_photo_in_papelera_keeps_its_state_and_keeps_the_work(
    scene: RestoreScene,
) -> None:
    scene.set_state(SECOND, FileState.IN_THE_RECYCLE_BIN, "muestra una cara")
    before = len(scene.world.outbox.appended)

    _send(scene, FIRST)

    made = _made_since(scene, before)
    assert [(each.body["act"], each.body["media"], each.body["file_state"]) for each in made] == [
        ("send_sequence_to_repair", str(scene.medium(SECOND)), FileState.IN_THE_RECYCLE_BIN.value)
    ]
    assert scene.row(SECOND).file_state == FileState.IN_THE_RECYCLE_BIN.value
    assert scene.row(SECOND).file_state_reason == "muestra una cara"
    assert _work_of(scene).kept == {(scene.world.shell.member, _sequence(scene, FIRST)): WORK}


def test_a_repair_without_unsaved_work_keeps_none(scene: RestoreScene) -> None:
    _spoil(scene, SECOND)

    _send(scene, FIRST, None)

    assert not _work_of(scene).kept
    assert scene.row(SECOND).file_state == FileState.UNREADABLE.value


def test_a_cloud_store_that_does_not_answer_stops_the_repair_whole(scene: RestoreScene) -> None:
    with scene.world.own.bound():
        path = PurePosixPath(records.media_named([scene.medium(SECOND)])[0].store_path)
    del scene.world.store.copies[path]
    scene.world.cloud.answers = False
    before = scene.snapshot()

    with pytest.raises(ConnectionError):
        _send(scene, FIRST)

    assert scene.snapshot() == before
    assert not _work_of(scene).kept


def test_a_sequence_that_is_not_recorded_is_refused(scene: RestoreScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.send_sequence_to_repair(
            scene.world.shell.member, SequenceId(uuid.UUID(int=5)), WORK
        )


CHOICE = IndividualAnswer(
    kind=IndividualAnswerKind.NOT_IDENTIFIABLE, individual=None, views=frozenset()
)
"""The choice that Olga had made for the animal when its view failed."""


def _send_track(
    scene: RestoreScene, file_name: str, choice: IndividualAnswer | None = CHOICE
) -> None:
    scene.world.service.send_track_to_repair(
        scene.world.shell.member, TRACK, scene.medium(file_name), choice
    )


def test_a_view_that_fails_to_open_is_unreadable_and_its_choice_is_kept(
    scene: RestoreScene,
) -> None:
    _spoil(scene, SECOND)
    before = len(scene.world.outbox.appended)

    _send_track(scene, SECOND)

    made = _made_since(scene, before)
    assert [(r.body["act"], r.body["media"]) for r in made] == [
        ("send_track_to_repair", str(scene.medium(SECOND)))
    ]
    assert scene.row(SECOND).file_state == FileState.UNREADABLE.value
    assert _work_of(scene).choices == {(scene.world.shell.member, TRACK): CHOICE}


def test_a_repair_names_a_view_in_papelera_and_keeps_the_choice(scene: RestoreScene) -> None:
    scene.set_state(SECOND, FileState.IN_THE_RECYCLE_BIN, "muestra una cara")
    before = len(scene.world.outbox.appended)

    _send_track(scene, SECOND)

    assert [(each.body["act"], each.body["file_state"]) for each in _made_since(scene, before)] == [
        ("send_track_to_repair", FileState.IN_THE_RECYCLE_BIN.value)
    ]
    assert _work_of(scene).choices == {(scene.world.shell.member, TRACK): CHOICE}


def test_a_view_that_opens_is_refused_and_a_missing_choice_keeps_none(scene: RestoreScene) -> None:
    with pytest.raises(ValueError, match="neither fails to open"):
        _send_track(scene, SECOND)
    _spoil(scene, SECOND)

    _send_track(scene, SECOND, None)

    assert not _work_of(scene).choices


def test_a_view_that_is_not_recorded_is_refused(scene: RestoreScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.send_track_to_repair(
            scene.world.shell.member, TRACK, MediaId(uuid.UUID(int=6)), None
        )


def _act_on(scene: RestoreScene, act: str) -> None:
    """Run one of the two repair acts on the card's first sequence, whose second photo is SECOND."""
    if act == "sequence":
        _send(scene, FIRST)
    else:
        _send_track(scene, SECOND)


ACTS = pytest.mark.parametrize("act", ["sequence", "track"])
"""The two acts that set damaged media aside, which read a medium's file in one way."""


@ACTS
@pytest.mark.parametrize("state", [FileState.IN_THE_RECYCLE_BIN, FileState.ERASED])
def test_a_gone_photo_missing_here_is_never_fetched_and_the_act_needs_no_cloud_store(
    scene: RestoreScene, act: str, state: FileState
) -> None:
    scene.set_state(SECOND, state)
    with scene.world.own.bound():
        path = PurePosixPath(records.media_named([scene.medium(SECOND)])[0].store_path)
    del scene.world.store.copies[path]
    scene.world.cloud.answers = False
    before = len(scene.world.outbox.appended)

    _act_on(scene, act)

    assert not scene.world.cloud.fetched
    assert [each.body["file_state"] for each in _made_since(scene, before)] == [state.value]


@ACTS
def test_a_damaged_copy_here_comes_again_from_the_cloud_store_and_then_opens(
    scene: RestoreScene, act: str
) -> None:
    medium = scene.medium(SECOND)
    with scene.world.own.bound():
        path = PurePosixPath(records.media_named([medium])[0].store_path)
    scene.world.cloud.files[medium] = scene.world.store.copies[path]
    _spoil(scene, SECOND)
    before = len(scene.world.outbox.appended)

    with pytest.raises(ValueError, match="fails to open"):
        _act_on(scene, act)

    assert medium in scene.world.cloud.fetched
    assert scene.row(SECOND).file_state == FileState.AVAILABLE.value
    assert not _made_since(scene, before)
    assert not _work_of(scene).kept
    assert not _work_of(scene).choices


def _remove(scene: RestoreScene, file_name: str) -> None:
    scene.world.service.remove_sequence_from_batch(
        scene.world.shell.member, _sequence(scene, file_name)
    )


def test_a_sequence_whose_every_photo_is_gone_is_withdrawn_and_its_work_dropped(
    scene: RestoreScene,
) -> None:
    scene.set_state(FIRST, FileState.ERASED)
    scene.set_state(SECOND, FileState.IN_THE_RECYCLE_BIN)
    before = len(scene.world.outbox.appended)

    _remove(scene, FIRST)

    assert [r.type for r in _made_since(scene, before)] == ["Sequence"]
    assert scene.sequence_of(FIRST).withdrawn
    assert _work_of(scene).dropped == [(scene.world.shell.member, _sequence(scene, FIRST))]


def test_a_sequence_with_one_photo_left_is_refused_and_keeps_its_work(scene: RestoreScene) -> None:
    scene.set_state(FIRST, FileState.ERASED)
    before = scene.snapshot()

    with pytest.raises(ValueError, match="neither in «Papelera» nor erased"):
        _remove(scene, FIRST)

    assert scene.snapshot() == before
    assert not _work_of(scene).dropped


def test_a_sequence_already_withdrawn_takes_no_second_record_but_drops_the_work(
    scene: RestoreScene,
) -> None:
    for name in (FIRST, SECOND):
        scene.set_state(name, FileState.ERASED)
    _remove(scene, FIRST)
    before = len(scene.world.outbox.appended)

    _remove(scene, FIRST)

    assert not _made_since(scene, before)
    assert len(_work_of(scene).dropped) == 2


def test_a_sequence_that_is_not_recorded_cannot_leave_a_batch(scene: RestoreScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.remove_sequence_from_batch(
            scene.world.shell.member, SequenceId(uuid.UUID(int=5))
        )


@pytest.mark.parametrize("problem", list(CardProblem), ids=lambda problem: problem.value)
def test_a_card_that_holds_no_media_takes_a_failure_with_its_kind_and_reason(
    scene: RestoreScene, problem: CardProblem
) -> None:
    card = scene.know_empty_card("ST09_R1")
    before = len(scene.world.outbox.appended)

    scene.world.service.record_card_problem(
        scene.world.coordinator, card.id, problem, "tarjeta sin datos"
    )

    made = _made_since(scene, before)
    assert [r.type for r in made] == ["CardFailure"]
    assert (made[0].body["card"], made[0].body["kind"], made[0].body["reason"]) == (
        str(card.id),
        problem.value,
        "tarjeta sin datos",
    )
    with scene.world.own.bound():
        row = CardFailureRow.get()
    assert (row.card, row.kind, row.reason) == (str(card.id), problem.value, "tarjeta sin datos")


def test_a_card_takes_one_failure_only(scene: RestoreScene) -> None:
    card = scene.know_empty_card("ST09_R1")
    scene.world.service.record_card_problem(
        scene.world.coordinator, card.id, CardProblem.LOST, "tarjeta perdida"
    )
    before = scene.snapshot()

    with pytest.raises(ValueError, match="failure recorded already"):
        scene.world.service.record_card_problem(
            scene.world.coordinator, card.id, CardProblem.UNREADABLE, "no se lee"
        )

    assert scene.snapshot() == before


def test_a_card_that_holds_media_is_refused(scene: RestoreScene) -> None:
    with scene.world.own.bound():
        card = CardId(uuid.UUID(scene.world.cards()[0].id))
    before = scene.snapshot()

    with pytest.raises(ValueError, match="holds media"):
        scene.world.service.record_card_problem(
            scene.world.coordinator, card, CardProblem.UNREADABLE, "no se lee"
        )

    assert scene.snapshot() == before


def test_a_card_that_is_not_recorded_is_refused(scene: RestoreScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.record_card_problem(
            scene.world.coordinator, CardId(uuid.UUID(int=9)), CardProblem.LOST, "perdida"
        )


def _cancelled(scene: RestoreScene, kind: TaskKind) -> TaskId:
    shell = scene.world.shell
    progress = shell.start(kind)
    shell.service.cancel_task(shell.member, progress.task)
    progress.stopped()
    return progress.task


def test_a_cancelled_upload_starts_again_with_a_record_that_names_its_task(
    scene: RestoreScene,
) -> None:
    task = _cancelled(scene, TaskKind.UPLOAD)
    before = len(scene.world.outbox.appended)

    scene.world.service.restart_photo_transfer(scene.world.shell.member, task)

    made = _made_since(scene, before)
    assert [(r.type, r.body["task"], r.body["status"]) for r in made] == [
        ("PhotoTransfer", str(task), "Running")
    ]
    with scene.world.own.bound():
        assert PhotoTransferRow.get().task == str(task)


def test_a_cancelled_download_starts_again_too(scene: RestoreScene) -> None:
    task = _cancelled(scene, TaskKind.DOWNLOAD)

    scene.world.service.restart_photo_transfer(scene.world.shell.member, task)

    with scene.world.own.bound():
        assert PhotoTransferRow.get().task == str(task)


@pytest.mark.parametrize("kind", [TaskKind.IMPORT, TaskKind.BACKUP])
def test_a_cancelled_task_that_moves_no_photos_is_refused(
    scene: RestoreScene, kind: TaskKind
) -> None:
    task = _cancelled(scene, kind)
    before = scene.snapshot()

    with pytest.raises(ValueError, match="no cancelled photo transfer"):
        scene.world.service.restart_photo_transfer(scene.world.shell.member, task)

    assert scene.snapshot() == before


def test_a_photo_transfer_that_still_runs_is_refused(scene: RestoreScene) -> None:
    task = scene.world.shell.start(TaskKind.UPLOAD).task

    with pytest.raises(ValueError, match="no cancelled photo transfer"):
        scene.world.service.restart_photo_transfer(scene.world.shell.member, task)


def test_a_task_that_the_list_lacks_is_refused(scene: RestoreScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.restart_photo_transfer(
            scene.world.shell.member, TaskId(uuid.UUID(int=4))
        )


def test_a_repair_whose_record_fails_to_save_has_kept_her_work(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    _spoil(scene, SECOND)

    def refuse(*_: object) -> None:
        message = "the outbox is full"
        raise OSError(message)

    monkeypatch.setattr(scene.world.outbox, "append", refuse)

    with pytest.raises(OSError, match="outbox is full"):
        _send(scene, FIRST)

    assert _work_of(scene).kept == {(scene.world.shell.member, _sequence(scene, FIRST)): WORK}


def test_a_withdrawal_whose_record_fails_to_save_has_not_dropped_her_work(
    scene: RestoreScene, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in (FIRST, SECOND):
        scene.set_state(name, FileState.ERASED)

    def refuse(*_: object) -> None:
        message = "the outbox is full"
        raise OSError(message)

    monkeypatch.setattr(scene.world.outbox, "append", refuse)

    with pytest.raises(OSError, match="outbox is full"):
        _remove(scene, FIRST)

    assert not _work_of(scene).dropped


def _handled_with(scene: RestoreScene, **changes: JsonValue) -> None:
    """Hand the record of a repair, with its body changed, to Media's row handler."""
    _spoil(scene, SECOND)
    before = len(scene.world.outbox.appended)
    _send(scene, FIRST)
    record = _made_since(scene, before)[0]
    body = {key: value for key, value in record.body.items() if changes.get(key, 0) is not None}
    body.update({key: value for key, value in changes.items() if value is not None})
    with scene.world.own.transaction():
        RowHandler(scene.world.own).handle(record.model_copy(update={"body": body}), None)


@pytest.mark.parametrize("missing", ["since", "media"])
def test_a_medium_record_that_names_an_act_without_its_other_keys_is_refused(
    scene: RestoreScene, missing: str
) -> None:
    with pytest.raises(ValueError, match="other keys"):
        _handled_with(scene, **{missing: None})


def test_a_medium_record_with_a_key_beyond_the_repair_keys_is_refused(
    scene: RestoreScene,
) -> None:
    with pytest.raises(ValueError, match="other keys"):
        _handled_with(scene, backup_place="a place")


def test_a_medium_record_with_an_act_that_is_no_text_is_refused(scene: RestoreScene) -> None:
    with pytest.raises(ValueError, match="names no act"):
        _handled_with(scene, act=3)
