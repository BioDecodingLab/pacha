"""Tests of the names that the photos of a camera's last card give, read through Media's view.

The Field register proposes a camera's make, model and serial number from them and warns when
they differ from its record (UC-12 V6, E7). Media's file keeps the names of each medium and no
camera, so the view finds the camera's deployments through the register's view (D-1057). Each
test arranges both files in its own data folder.
"""

import datetime as dt
import uuid
from collections.abc import Mapping
from typing import Final

import pytest

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import CameraId, CardId, DeploymentId
from pacha.shared_kernel.values import CameraNames
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView
from tests.support.module_files import ModuleFiles

CAMERA: Final = CameraId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600101"))
OTHER_CAMERA: Final = CameraId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600102"))
FIRST_DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600103"))
SECOND_DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600104"))
OTHER_DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600105"))
DELETED_DEPLOYMENT: Final = DeploymentId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600106"))
# The camera's two cards were imported in March and in April of an invented season.
MARCH: Final = dt.datetime(2029, 3, 20, 18, 0, tzinfo=dt.UTC)
APRIL: Final = dt.datetime(2029, 4, 12, 18, 0, tzinfo=dt.UTC)
MAY: Final = dt.datetime(2029, 5, 3, 18, 0, tzinfo=dt.UTC)


def _deployments(module_files: ModuleFiles) -> None:
    """Arrange the register's deployments: two of the camera, one of another, one deleted."""
    rows = (
        (FIRST_DEPLOYMENT, CAMERA, None),
        (SECOND_DEPLOYMENT, CAMERA, None),
        (OTHER_DEPLOYMENT, OTHER_CAMERA, None),
        (DELETED_DEPLOYMENT, CAMERA, MAY),
    )
    module_files.arrange(
        Module.FIELD_REGISTER,
        "deployment",
        *({"id": str(d), "camera": str(c), "deleted_at": deleted} for d, c, deleted in rows),
    )


def _card(
    module_files: ModuleFiles,
    label: str,
    deployment: DeploymentId,
    media: Mapping[dt.datetime, tuple[str | None, str | None, str | None]],
    *,
    card: CardId | None = None,
) -> None:
    """Arrange a card of a deployment, with each medium's import time and its three names."""
    identifier = str(card or CardId(uuid.uuid4()))
    module_files.arrange(
        Module.MEDIA, "card", {"id": identifier, "label": label, "deployment": str(deployment)}
    )
    for imported_at, (make, model, serial_number) in media.items():
        (medium,) = module_files.arrange(Module.MEDIA, "media", {"imported_at": imported_at})
        module_files.arrange(
            Module.MEDIA,
            "card_medium",
            {
                "id": medium,
                "card": identifier,
                "deployment": str(deployment),
                "camera_make": make,
                "camera_model": model,
                "camera_serial_number": serial_number,
            },
        )


def _names(module_files: ModuleFiles, camera: CameraId = CAMERA) -> CameraNames | None:
    batches = BatchView(module_files.owner_file(Module.ANNOTATION))
    deployments = DeploymentView(module_files.owner_file(Module.FIELD_REGISTER))
    # The names come from Media's file alone, so the folder of Media's store stays empty.
    store = module_files.folder / MEDIA_STORE_FOLDER
    media = module_files.owner_file(Module.MEDIA)
    view = MediaView(media, batches, deployments, local_store=store)
    return view.camera_names_of_last_card(camera)


def _at(base: dt.datetime, *seconds: int) -> list[dt.datetime]:
    return [base + dt.timedelta(seconds=s) for s in seconds]


def test_the_names_come_from_the_camera_s_card_imported_last(module_files: ModuleFiles) -> None:
    _deployments(module_files)
    _card(module_files, "ST11_R1", FIRST_DEPLOYMENT, {MARCH: ("ACME", "TR-1", "SN0001")})
    _card(module_files, "ST11_R2", SECOND_DEPLOYMENT, {APRIL: ("BUSHNELL", "119938C", None)})
    # Another camera's card came later, and so did a card of a deployment that a coordinator
    # deleted.
    _card(module_files, "ST12_R1", OTHER_DEPLOYMENT, {MAY: ("ACME", "TR-9", "SN0009")})
    _card(module_files, "ST11_R3", DELETED_DEPLOYMENT, {MAY: ("ACME", "TR-8", "SN0008")})

    names = _names(module_files)

    assert names == CameraNames(
        camera_make="BUSHNELL", camera_model="119938C", serial_number=None, card="ST11_R2"
    )


def test_each_name_is_the_one_that_most_of_the_card_s_media_carry(
    module_files: ModuleFiles,
) -> None:
    _deployments(module_files)
    times = _at(APRIL, 0, 1, 2, 3)
    media = {
        times[0]: ("BUSHNELL", "119938C", "SN0002"),
        times[1]: ("BUSHNELL", "119937C", None),
        times[2]: (None, None, None),
        # The model ties at one photo each, so the model that sorts first wins.
        times[3]: ("ACME", None, "SN0002"),
    }
    _card(module_files, "ST11_R2", SECOND_DEPLOYMENT, media)

    names = _names(module_files)

    assert names == CameraNames(
        camera_make="BUSHNELL", camera_model="119937C", serial_number="SN0002", card="ST11_R2"
    )


def test_a_card_imported_again_counts_from_its_latest_medium(module_files: ModuleFiles) -> None:
    # The March card received two more files in May, after the April card's import (UC-14 V1).
    _deployments(module_files)
    acme = ("ACME", "TR-1", None)
    _card(module_files, "ST11_R1", FIRST_DEPLOYMENT, dict.fromkeys([MARCH, *_at(MAY, 0, 1)], acme))
    _card(module_files, "ST11_R2", SECOND_DEPLOYMENT, {APRIL: ("BUSHNELL", "119938C", None)})

    names = _names(module_files)

    assert names is not None
    assert (names.card, names.camera_make) == ("ST11_R1", "ACME")


def test_two_cards_imported_at_one_instant_give_the_card_with_the_larger_identifier(
    module_files: ModuleFiles,
) -> None:
    _deployments(module_files)
    smaller = CardId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600201"))
    larger = CardId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600202"))
    _card(module_files, "ST11_R1", FIRST_DEPLOYMENT, {APRIL: ("ACME", None, None)}, card=larger)
    _card(module_files, "ST11_R2", SECOND_DEPLOYMENT, {APRIL: ("BETA", None, None)}, card=smaller)

    names = _names(module_files)

    assert names is not None
    assert names.card == "ST11_R1"


def test_a_last_card_whose_media_name_nothing_gives_no_names(module_files: ModuleFiles) -> None:
    # An earlier card names a camera, but the last card's photos name none (UC-12 V6.1).
    _deployments(module_files)
    _card(module_files, "ST11_R1", FIRST_DEPLOYMENT, {MARCH: ("ACME", "TR-1", None)})
    _card(
        module_files,
        "ST11_R2",
        SECOND_DEPLOYMENT,
        dict.fromkeys(_at(APRIL, 0, 1), (None, None, None)),
    )

    names = _names(module_files)

    assert names is None


@pytest.mark.parametrize(
    "named",
    [(None, None, "SN0002"), (None, "119938C", None)],
    ids=["serial number only", "model only"],
)
def test_a_last_card_that_names_one_field_gives_that_field(
    module_files: ModuleFiles, named: tuple[str | None, str | None, str | None]
) -> None:
    # A camera may write its serial number or its model without its make, and the register still
    # proposes the one name it gets (UC-12 V6.1).
    _deployments(module_files)
    _card(module_files, "ST11_R2", SECOND_DEPLOYMENT, dict.fromkeys(_at(APRIL, 0, 1), named))

    names = _names(module_files)

    make, model, serial_number = named
    assert names == CameraNames(
        camera_make=make, camera_model=model, serial_number=serial_number, card="ST11_R2"
    )


def test_a_camera_without_a_card_gives_no_names(module_files: ModuleFiles) -> None:
    _deployments(module_files)
    _card(module_files, "ST12_R1", OTHER_DEPLOYMENT, {APRIL: ("ACME", "TR-9", None)})
    never_deployed = CameraId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f600107"))

    answers = (_names(module_files), _names(module_files, never_deployed))

    assert answers == (None, None)


def test_a_camera_s_deployments_leave_out_the_deleted_ones(module_files: ModuleFiles) -> None:
    _deployments(module_files)
    view = DeploymentView(module_files.owner_file(Module.FIELD_REGISTER))

    found = view.deployments_of_camera(CAMERA)

    assert found == {FIRST_DEPLOYMENT, SECOND_DEPLOYMENT}
