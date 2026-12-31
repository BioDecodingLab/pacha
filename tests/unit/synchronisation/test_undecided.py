"""Which calls build on an act that the cloud store has not confirmed (UC-01 E9, CE-4)."""

import uuid
from collections.abc import Mapping
from typing import Final

import pytest
from pydantic import JsonValue

from pacha.shared_kernel.dtos import (
    ArchiveConfirmation,
    ArchiveSource,
    BackupRequest,
    FilePlacement,
    MediaReference,
    MessageDraft,
    ProposalAcceptance,
)
from pacha.shared_kernel.enumerations import AcceptanceScope, FileState
from pacha.shared_kernel.identifiers import (
    BackupPlaceId,
    DeploymentId,
    MediaId,
    ObservationFieldId,
    PersonId,
    RecordId,
    SequenceId,
    VisitId,
)
from pacha.shared_kernel.records import make_record, new_record_id
from pacha.shared_kernel.services import StoreActId, UndecidedAct
from pacha.synchronisation.undecided import builds_on_undecided, may_save
from tests.support.annotation import KEY
from tests.support.clock import FakeClock
from tests.support.media_world import plain_confirmation

_NADIA: Final = PersonId(uuid.UUID(int=1))
_OMAR: Final = PersonId(uuid.UUID(int=2))
_VISIT: Final = uuid.UUID(int=11)
_EARLIER_VISIT: Final = uuid.UUID(int=12)
_DEPLOYMENT: Final = DeploymentId(uuid.UUID(int=21))
_SEQUENCE: Final = uuid.UUID(int=31)
_PLACE: Final = BackupPlaceId(uuid.UUID(int=41))
_PHOTO: Final = MediaId(uuid.UUID(int=71))

type _Made = tuple[str, Mapping[str, JsonValue]]
"""The type and the body of a record."""


def _undecided(*made: _Made, changed: _Made | None = None) -> UndecidedAct:
    """Give an undecided act of the records in ``made``, which name no earlier record.

    Args:
        *made: The type and the body of each record.
        changed: The type and the body of one more record, the act's first, which replaces an
            earlier record.

    Returns:
        The act.
    """
    clock = FakeClock()
    earlier = RecordId(new_record_id(clock.now()))
    replacing = () if changed is None else ((*changed, earlier),)
    records = tuple(
        make_record(
            clock,
            record_type=record_type,
            version=1,
            author=_NADIA,
            key=KEY,
            body=dict(body),
            superseded_record=superseded,
        )
        for record_type, body, superseded in (*replacing, *((*each, None) for each in made))
    )
    return UndecidedAct(StoreActId(uuid.uuid4()), records, frozenset(), uses_reserve=False)


_RETRIEVAL: Final = ("Visit", {"id": str(_VISIT), "deployment": str(_DEPLOYMENT)})
_CAMERA: Final = ("Camera", {"id": str(uuid.UUID(int=51))})


def _visit(*, changed: bool = False) -> UndecidedAct:
    return _undecided(changed=_RETRIEVAL) if changed else _undecided(_RETRIEVAL)


def _import_of_a_card(visit: uuid.UUID) -> dict[str, object]:
    # A second camera took one of the files, so the confirmation names a deployment too.
    placement = FilePlacement(file="IMG_0001.JPG", deployment=_DEPLOYMENT)
    confirmation = plain_confirmation(
        "/cards/ST22_R1", visit=VisitId(visit), file_placements=(placement,)
    )
    return {"coordinator": _NADIA, "confirmation": confirmation}


def _import_of_an_archive(deployment: uuid.UUID) -> dict[str, object]:
    confirmation = ArchiveConfirmation(
        source=ArchiveSource(location="Invented disk", top_folder="/archive"),
        confirmed_deployments=frozenset({str(deployment)}),
        survey_choices=(),
        folder_mappings=(),
        skipped_folders=frozenset(),
    )
    return {"coordinator": _NADIA, "confirmation": confirmation}


@pytest.mark.parametrize("changed", [False, True], ids=["new visit", "changed visit"])
def test_a_card_waits_only_for_the_undecided_visit_that_it_names(*, changed: bool) -> None:
    undecided = [_visit(changed=changed)]

    of_the_visit = builds_on_undecided("import_card", _import_of_a_card(_VISIT), undecided)
    of_another = builds_on_undecided("import_card", _import_of_a_card(_EARLIER_VISIT), undecided)

    assert (of_the_visit, of_another) == (True, False)


@pytest.mark.parametrize("changed", [False, True], ids=["new visit", "changed visit"])
def test_an_archive_waits_only_for_an_undecided_visit_of_a_deployment_that_it_confirms(
    *, changed: bool
) -> None:
    # The confirmation of an archive names no visit; the import finds each one itself.
    of_the_deployment, of_another = (
        builds_on_undecided(
            "import_archive",
            _import_of_an_archive(deployment),
            [_undecided(_CAMERA), _visit(changed=changed)],
        )
        for deployment in (_DEPLOYMENT, uuid.UUID(int=22))
    )

    assert (of_the_deployment, of_another) == (True, False)


def test_a_card_waits_for_its_visit_wherever_the_visit_stands_among_the_undecided() -> None:
    undecided = [_undecided(_CAMERA), _undecided(_CAMERA, _RETRIEVAL)]

    assert builds_on_undecided("import_card", _import_of_a_card(_VISIT), undecided)


def test_only_the_holder_of_an_undecided_take_answers_none_of_its_sequences() -> None:
    take = _undecided(
        ("BatchAssignment", {"holder": str(_NADIA), "covered_sequences": [str(_SEQUENCE)]})
    )
    acceptance = ProposalAcceptance(
        scope=AcceptanceScope.AGREED_VALUES, track=None, field=None, value=None, model=None
    )

    hers, another_s = (
        builds_on_undecided(
            "accept_proposals",
            {"annotator": person, "sequence": _SEQUENCE, "acceptance": acceptance},
            [take],
        )
        for person in (_NADIA, _OMAR)
    )

    assert (hers, another_s) == (True, False)


_DEPLOYED: Final = ("Deployment", {"id": str(_DEPLOYMENT)})
_FIELD_TEAM: Final = ("DeploymentForCoordinators", {"id": str(_DEPLOYMENT)})


@pytest.mark.parametrize(
    ("undecided", "waits"),
    [
        (_undecided(("BackupPlace", {"id": str(_PLACE), "act": "create_backup_place"})), True),
        (_undecided(("BackupPlace", {"id": str(_PLACE), "act": "record_backup_keeper"})), False),
        (
            _undecided(("BackupPlace", {"id": str(_PLACE), "act": "record_backup_place_lost"})),
            False,
        ),
        (_undecided(_DEPLOYED, _FIELD_TEAM), True),
        (_undecided(_FIELD_TEAM, changed=_DEPLOYED), False),
    ],
    ids=[
        "new place",
        "new keeper of a place",
        "lost place",
        "new deployment",
        "new team of a deployment",
    ],
)
def test_a_backup_waits_for_what_an_undecided_act_made_and_for_nothing_that_it_changed(
    undecided: UndecidedAct, *, waits: bool
) -> None:
    request = BackupRequest(
        deployments=frozenset({_DEPLOYMENT}),
        cards=frozenset(),
        every_card_not_backed_up=False,
        backup_place=_PLACE,
        verify_again=False,
        only_what_the_place_lacks=False,
    )

    backup = {"coordinator": _NADIA, "request": request}

    assert builds_on_undecided("back_up_media", backup, [undecided]) is waits


@pytest.mark.parametrize(
    "change",
    [
        {"act": "send_sequence_to_repair"},
        {"act": "send_track_to_repair"},
        {"file_state": FileState.IN_THE_RECYCLE_BIN.value},
    ],
    ids=["sequence to repair", "animal to repair", "photo to «Papelera»"],
)
def test_a_message_about_a_photo_saves_while_a_change_of_the_photo_is_undecided(
    change: Mapping[str, JsonValue],
) -> None:
    # A message always waits in the outbox, and the photo outlives a change taken back (CE-4).
    undecided = _undecided(("CardMedium", {"id": str(_PHOTO), **change}))
    draft = MessageDraft(
        sequence=SequenceId(_SEQUENCE),
        field=ObservationFieldId(uuid.UUID(int=61)),
        text="The second photo does not open.",
        addressed_to=None,
        reply_to=None,
        reference=MediaReference(medium=_PHOTO, instant=None),
    )

    message = {"author": _NADIA, "draft": draft}

    assert builds_on_undecided("write_message", message, [undecided]) is False


@pytest.mark.parametrize(
    ("operation", "refused"),
    [("create_camera", True), ("anonymise_person", True), ("make_computer_key", False)],
)
def test_every_command_that_needs_the_store_waits_but_the_one_that_lets_it_answer(
    operation: str, *, refused: bool
) -> None:
    assert builds_on_undecided(operation, {}, [_visit()]) is refused


def test_nothing_waits_once_every_act_is_decided() -> None:
    assert builds_on_undecided("create_camera", {}, []) is False


@pytest.mark.parametrize(
    ("operation", "saves"),
    [("import_card", True), ("get_camera", False), ("synchronise", False)],
)
def test_neither_a_query_nor_the_exchange_can_save_a_record(operation: str, *, saves: bool) -> None:
    assert may_save(operation, {}) is saves
