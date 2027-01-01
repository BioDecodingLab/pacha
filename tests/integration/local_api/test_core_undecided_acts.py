"""Nothing of a running core builds on an act whose upload no answer confirmed (UC-01 E9).

The connection breaks, or the power goes, halfway through the upload of the founder's act. Until an
exchange asks the cloud store whether it holds the file, PACHA cannot tell whether it keeps the act.
Only an act on the state of files stays for certain, and the next exchange sends it again.
"""

import dataclasses
import datetime as dt
import shutil
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

import pytest
from keyring.errors import KeyringError

from pacha.local_api.core import Core
from pacha.shared_kernel.dtos import PersonChanges
from pacha.shared_kernel.enumerations import FileState, Role, VisitAction
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import CameraId, SurveyId, VisitId
from pacha.synchronisation.ports import CloudStoreUnreachableError
from tests.support.field_register import camera_details, new_deployment, new_visit
from tests.support.fields import draft, value_row
from tests.support.founded_core import (
    MINUTE,
    Change,
    FoundedCore,
    ThreadNotingStore,
    camera_change,
    core_over,
    field_change,
    found_in,
    founded_core,
    founding_world,
)
from tests.support.media_samples import exif, photo
from tests.support.media_world import plain_confirmation
from tests.support.people import grant_of, no_changes
from tests.support.synchronisation import InMemoryKeyring

_UNREACHABLE: Final = (503, {"exception": "CloudStoreUnavailable"})
_CAMERA_COMMENT: Final = "SELECT comment FROM camera"
# The camera stood at its station from 1 December 2029 until the retrieval of 5 January 2030, two
# days before the world's clock starts, and took three photos in between.
_PLACED: Final = dt.datetime(2029, 12, 1, 15, 0, tzinfo=dt.UTC)
_RETRIEVED: Final = dt.datetime(2030, 1, 5, 15, 0, tzinfo=dt.UTC)
_PHOTO_TIMES: Final = ("2029:12:20 06:00:00", "2029:12:20 06:00:10", "2029:12:20 06:00:20")


def _power_cut(store: ThreadNotingStore, data: Path, copy: Path) -> Callable[[str, bytes], None]:
    """Give a write that keeps the data folder as a power cut halfway through the upload leaves it.

    The core that made the act goes on without a store, so only a core on the copy reaches it.
    """

    def write(path: str, content: bytes) -> None:
        store.files[path] = content[: len(content) // 2]
        shutil.copytree(data, copy)
        store.unreachable = True
        message = "the power went off halfway through the file"
        raise CloudStoreUnreachableError(message)

    return write


@contextmanager
def _after_a_power_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, of: Callable[[FoundedCore], Change]
) -> Iterator[tuple[FoundedCore, Change]]:
    """Give the core and the change whose upload a power cut stopped, on the folder that it left.

    The core of the change is closed. ``_opened_again`` opens the next one.
    """
    data, copy = tmp_path / "pacha", tmp_path / "pacha after the cut"
    with founding_world(tmp_path, monkeypatch) as (world, store):
        with core_over(world, store, data) as (core, client):
            founded = FoundedCore(core, client, data, world, store, found_in(client, data))
            make = of(founded)
            # The tick waits behind the exchanges that the arrangement started.
            core.tick()
            # Two acts of one instant have no order but that of their random identifiers.
            world.clock.advance(MINUTE)
            with monkeypatch.context() as patch:
                patch.setattr(store, "write_file", _power_cut(store, data, copy))
                answer = make(founded, "Texto antes del corte")
        assert answer.status_code == 204, answer.text
        store.unreachable = False
        yield dataclasses.replace(founded, data=copy), make


@contextmanager
def _opened_again(cut: FoundedCore) -> Iterator[FoundedCore]:
    with core_over(cut.world, cut.store, cut.data) as (core, client):
        yield dataclasses.replace(cut, core=core, client=client)


@pytest.mark.parametrize(
    ("of", "module", "text_shown"),
    [
        (camera_change, Module.FIELD_REGISTER, _CAMERA_COMMENT),
        (
            field_change,
            Module.ANNOTATION,
            (
                "SELECT json_extract(description, '$.original') AS words FROM observation_field"
                " WHERE words LIKE 'Texto%'"
            ),
        ),
    ],
    ids=["camera", "observation field"],
)
def test_a_change_made_right_after_a_power_cut_counts_and_so_does_the_next(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    of: Callable[[FoundedCore], Change],
    module: Module,
    text_shown: str,
) -> None:
    with (
        _after_a_power_cut(tmp_path, monkeypatch, of) as (cut, make),
        _opened_again(cut) as opened,
    ):
        answers, texts = [], []
        for text in ("Texto tras el corte", "Texto corregido"):
            opened.world.clock.advance(MINUTE)
            answers.append(make(opened, text).status_code)
            texts.append(opened.rows(module, text_shown))
        waiting = opened.waiting()

    assert answers == [204, 204]
    assert texts == [[("Texto tras el corte",)], [("Texto corregido",)]]
    assert waiting == 0


def test_the_work_of_the_opening_starts_once_every_act_is_decided(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Such work sends media, and none may leave for an act that PACHA may take back (UC-01 E9.1).
    with _after_a_power_cut(tmp_path, monkeypatch, camera_change) as (cut, _):
        starts: list[tuple[str, int]] = []
        for name in ("start_at_opening", "start_after_arrival"):
            monkeypatch.setattr(
                Core, name, lambda _, name=name: starts.append((name, cut.undecided()))
            )
        with _opened_again(cut) as opened:
            # The tick's exchange waits behind the one of the opening.
            opened.core.tick()
            at_the_opening = starts[:2]

    assert at_the_opening == [("start_at_opening", 0), ("start_after_arrival", 0)]


def test_an_opening_with_every_act_decided_starts_no_exchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founding_world(tmp_path, monkeypatch) as (world, store):
        data = tmp_path / "pacha"
        with core_over(world, store, data) as (core, client):
            founded = FoundedCore(core, client, data, world, store, found_in(client, data))
        before = founded.log()
        with _opened_again(founded) as opened:
            opened.ask("get_camera_holding_identifier", identifier="CAM 212")
            after = opened.log()

    assert after == before


def test_her_change_waits_for_an_act_that_the_opening_could_not_decide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def locked(self: InMemoryKeyring, service: str, username: str) -> str | None:
        del self, service, username
        message = "the secure store is locked"
        raise KeyringError(message)

    with (
        _after_a_power_cut(tmp_path, monkeypatch, camera_change) as (cut, make),
        ExitStack() as stack,
    ):
        # No exchange runs without this computer's key, so the opening decides nothing.
        with monkeypatch.context() as patch:
            patch.setattr(InMemoryKeyring, "get_password", locked)
            opened = stack.enter_context(_opened_again(cut))
            opened.ask("get_camera_holding_identifier", identifier="CAM 212")
        refused = make(opened, "Texto tras el corte")
        shown = opened.rows(Module.FIELD_REGISTER, _CAMERA_COMMENT)
        opened.core.tick()
        again = make(opened, "Texto tras el corte")
        shown_later = opened.rows(Module.FIELD_REGISTER, _CAMERA_COMMENT)

    assert (refused.status_code, refused.json()) == _UNREACHABLE
    assert shown == [("Texto antes del corte",)]
    assert again.status_code == 204, again.text
    assert shown_later == [("Texto tras el corte",)]


def test_a_change_that_pacha_refuses_after_a_broken_upload_runs_no_other_exchange(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
        founded.core.tick()
        before = len(founded.log())
        founded.store.cut_next_write = True
        first = founded.rename("Ridge founder")

        second = founded.rename("Valley founder")
        # A query waits behind whatever exchange the refused change had started.
        shown = founded.name()
        exchanges = len(founded.log()) - before

    assert (first, second) == ((204, None), _UNREACHABLE)
    # PACHA makes no other attempt until the clock's next exchange (UC-10 V1).
    assert (shown, exchanges) == ("Ridge founder", 1)


def test_an_answer_waits_for_the_new_field_that_it_is_about(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with founded_core(tmp_path, monkeypatch) as founded:
        annotator = {**no_changes(), "roles_to_grant": (grant_of(Role.ANNOTATOR),)}
        granted = founded.call(
            "/synchronisation/update_person",
            coordinator=founded.founder,
            person=founded.founder,
            changes=PersonChanges.model_validate(annotator).model_dump(mode="json"),
        )
        founded.core.tick()
        founded.store.cut_next_write = True
        field = draft("Altura", values=(value_row("Uno"),)).model_dump(mode="json")
        created = founded.call(
            "/annotation/create_observation_field", member=founded.founder, field=field
        )
        listed = founded.call("/annotation/list_observation_fields", member=founded.founder)
        (height,) = [each["field"] for each in listed.json() if each["name"] == "Altura"]

        answer = founded.call(
            "/annotation/mark_time_estimated",
            annotator=founded.founder,
            sequence=str(uuid4()),
            field=height,
        )
        shown = founded.call(
            "/annotation/get_observation_field", member=founded.founder, field=height
        )

    assert (granted.status_code, created.status_code) == (204, 204)
    assert (answer.status_code, answer.json()) == _UNREACHABLE
    # A query builds nothing, so reading goes on (CE-4).
    assert shown.status_code == 200, shown.text


def _deployed(founded: FoundedCore) -> str:
    """Register a survey, a camera and its deployment, and give the deployment."""
    survey = {
        "name": "Invented valley survey",
        "period": {"start": "2029-01-01", "end": "2030-12-31"},
        "design": "systematicRandom",
        "contributors": [],
    }
    camera = camera_details("CAM 207").model_dump(mode="json")
    answers = [
        founded.ask("create_survey", survey=survey),
        founded.ask("create_camera", details=camera),
    ]
    ((survey_id,),) = founded.rows(Module.FIELD_REGISTER, "SELECT id FROM survey")
    ((camera_id,),) = founded.rows(Module.FIELD_REGISTER, "SELECT id FROM camera")
    placement = new_deployment(
        CameraId(UUID(camera_id)), frozenset({SurveyId(UUID(survey_id))}), start=_PLACED
    )
    answers.append(
        founded.ask("create_deployment", new_deployment=placement.model_dump(mode="json"))
    )
    assert [each.status_code for each in answers] == [204, 204, 204]
    ((deployment,),) = founded.rows(Module.FIELD_REGISTER, "SELECT id FROM deployment")
    return deployment


def _record_the_retrieval(founded: FoundedCore, deployment: str) -> str:
    """Record by hand the visit that took the card out, and give the visit."""
    retrieval = new_visit(VisitAction.RETRIEVAL, _RETRIEVED).model_dump(mode="json")
    recorded = founded.ask("add_visit_by_hand", deployment=deployment, visit=retrieval)
    assert recorded.status_code == 204, recorded.text
    ((visit,),) = founded.rows(
        Module.FIELD_REGISTER, "SELECT id FROM visit WHERE action = 'retrieval'"
    )
    return visit


def _card_of_three_photos(cards: Path) -> Path:
    folder = cards / "ST22_R1" / "DCIM" / "100MEDIA"
    folder.mkdir(parents=True)
    for number, taken in enumerate(_PHOTO_TIMES, start=1):
        (folder / f"IMG_{number:04}.JPG").write_bytes(photo("JPEG", tags=exif(taken)))
    return cards / "ST22_R1"


def _import(founded: FoundedCore, card: Path, visit: str) -> tuple[int, object]:
    confirmation = plain_confirmation(str(card), visit=VisitId(UUID(visit)))
    response = founded.call(
        "/media/import_card",
        coordinator=founded.founder,
        confirmation=confirmation.model_dump(mode="json"),
    )
    return response.status_code, response.json() if response.content else None


def _deployment_state(founded: FoundedCore) -> str:
    return founded.rows(Module.FIELD_REGISTER, "SELECT state FROM deployment")[0][0]


def test_a_card_waits_for_its_undecided_retrieval_and_is_imported_under_the_one_that_counts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = _card_of_three_photos(tmp_path / "cards")
    with founded_core(tmp_path, monkeypatch) as founded:
        deployment = _deployed(founded)
        founded.core.tick()
        founded.store.cut_next_write = True
        undecided = _record_the_retrieval(founded, deployment)
        refused = _import(founded, card, undecided)
        cards_recorded = founded.rows(Module.MEDIA, "SELECT id FROM card")
        founded.tick_at(5)
        after_the_return = _deployment_state(founded)

        counted = _record_the_retrieval(founded, deployment)
        imported = _import(founded, card, counted)
        taken_out = founded.rows(
            Module.FIELD_REGISTER, "SELECT id, card_taken_out FROM visit WHERE action = 'retrieval'"
        )
        ((card_id,),) = founded.rows(Module.MEDIA, "SELECT id FROM card")
        state = _deployment_state(founded)

    assert (refused, cards_recorded) == (_UNREACHABLE, [])
    # The store held half of the file, so PACHA took the retrieval back (UC-01 E9).
    assert after_the_return == "Active"
    assert imported == (204, None)
    assert taken_out == [(counted, card_id)]
    assert state == "Ingested"


def test_a_card_whose_retrieval_counts_is_imported_while_another_act_is_undecided(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = _card_of_three_photos(tmp_path / "cards")
    with founded_core(tmp_path, monkeypatch) as founded:
        visit = _record_the_retrieval(founded, _deployed(founded))
        founded.core.tick()
        founded.store.cut_next_write = True
        renamed, _ = founded.rename("Ridge founder")

        imported = _import(founded, card, visit)

    # An import runs without a connection, so only the card of an undecided visit waits (UC-14).
    assert (renamed, imported) == (204, (204, None))


def _change_second_photo(founded: FoundedCore, state: FileState, reason: str | None) -> int:
    """Send the photo IMG_0002.JPG to «Papelera» or restore it, and give the answer's status."""
    ((photo_id,),) = founded.rows(
        Module.MEDIA, "SELECT id FROM card_medium WHERE file_name = 'IMG_0002.JPG'"
    )
    response = founded.call(
        "/media/change_file_state",
        coordinator=founded.founder,
        media={"media": [photo_id], "card": None, "deployment": None},
        state=state.value,
        reason=reason,
    )
    return response.status_code


def _state_of_second_photo(founded: FoundedCore) -> str:
    return founded.rows(
        Module.MEDIA,
        "SELECT media.file_state FROM media JOIN card_medium ON card_medium.id = media.id"
        " WHERE card_medium.file_name = 'IMG_0002.JPG'",
    )[0][0]


def test_a_photo_whose_restore_broke_halfway_outlives_its_thirty_days_in_papelera(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = _card_of_three_photos(tmp_path / "cards")
    with founded_core(tmp_path, monkeypatch) as founded:
        visit = _record_the_retrieval(founded, _deployed(founded))
        imported = _import(founded, card, visit)
        binned = _change_second_photo(founded, FileState.IN_THE_RECYCLE_BIN, "Sale una persona")
        in_the_bin = _state_of_second_photo(founded)
        # This exchange packs the bundle of the weeks that passed, so the restore goes up next.
        founded.world.advance(30 * 24 * 60 - 8)
        founded.core.tick()
        # Two minutes are left of the 30 days after which an exchange erases the photo (D-968).
        founded.world.advance(6)
        founded.store.cut_next_write = True
        restored = _change_second_photo(founded, FileState.AVAILABLE, None)
        broken_off = founded.undecided()
        states = []
        for _ in range(3):
            founded.world.advance(6)
            founded.core.tick()
            states.append(_state_of_second_photo(founded))
        left_undecided = founded.undecided()

    assert (imported, binned, in_the_bin) == ((204, None), 204, "in the recycle bin")
    assert (restored, broken_off) == (204, 1)
    assert (states, left_undecided) == (["available"] * 3, 0)
