"""The make and model of a card's photos, from the import's records to Media's view (UC-12 V6.1).

The import writes each medium's three names into its CardMedium record, so every computer that
reads the record file derives the same rows (D-265). Each test imports a card of invented photos
into Media's real SQLite file, then reads the names through the view that the Field register
uses, over a register file that holds the card's deployment (D-1057).
"""

from pathlib import Path
from typing import Final

from pacha.media.adapters import MEDIA_STORE_FOLDER
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import CameraId
from pacha.shared_kernel.values import CameraNames
from pacha.shared_kernel.views import BatchView, DeploymentView, MediaView, OwnerFile
from tests.support.bus import arrival
from tests.support.field_register import through_a_record_file
from tests.support.media_samples import MAKE, MODEL, SERIAL_NUMBER
from tests.support.media_world import CAMERA, DEPLOYMENT, FIRST_PHOTO, MediaWorld, burst
from tests.support.module_files import ModuleFiles

CARD: Final = "/cards/CAM03_R4"
NAMES: Final = CameraNames(
    camera_make=MAKE, camera_model=MODEL, serial_number=SERIAL_NUMBER, card="CAM03_R4"
)


def _names(world: MediaWorld, register: ModuleFiles, camera: CameraId) -> CameraNames | None:
    """Read the names of a camera's last card through Media's view of the world's file."""
    batches = BatchView(register.owner_file(Module.ANNOTATION))
    deployments = DeploymentView(register.owner_file(Module.FIELD_REGISTER))
    data = world.folder / "media"
    # The names come from Media's file alone, so the view reads no file in the store's folder.
    view = MediaView(
        OwnerFile.of(data, Module.MEDIA),
        batches,
        deployments,
        local_store=data / MEDIA_STORE_FOLDER,
    )
    return view.camera_names_of_last_card(camera)


def test_each_medium_keeps_the_make_and_model_that_its_photo_names(tmp_path: Path) -> None:
    with MediaWorld.open(tmp_path) as world:
        world.source.add_card(CARD, burst(FIRST_PHOTO, [10, 60]))

        world.import_card(CARD)

        names = {(row.camera_make, row.camera_model) for row in world.card_media()}
        bodies = [r.body for r in world.outbox.appended if r.type == "CardMedium"]
    assert names == {(MAKE, MODEL)}
    assert {(body["camera_make"], body["camera_model"]) for body in bodies} == {(MAKE, MODEL)}


def test_a_second_computer_that_reads_the_record_file_gives_the_same_names(
    tmp_path: Path,
) -> None:
    # Arrange: the register's file on both computers holds the card's deployment of the camera.
    (tmp_path / "register").mkdir()
    register = ModuleFiles(tmp_path / "register")
    register.arrange(
        Module.FIELD_REGISTER, "deployment", {"id": str(DEPLOYMENT), "camera": str(CAMERA)}
    )
    with (
        MediaWorld.open(tmp_path / "office") as office,
        MediaWorld.open(tmp_path / "laptop") as laptop,
    ):
        office.source.add_card(CARD, burst(FIRST_PHOTO, [10, 60, 10]))
        office.import_card(CARD)
        sent = office.outbox.send(len(office.outbox.waiting.made))
        # Act: the laptop reads the office's records from a signed record file.
        read_back = through_a_record_file(sent)
        for world, records in ((office, sent), (laptop, read_back)):
            world.outbox.waiting.history.land(*(arrival(record, 1) for record in records))
            world.outbox.bus.catch_up()

        answers = (_names(office, register, CAMERA), _names(laptop, register, CAMERA))
        laptop_rows = len(laptop.card_media())
    # Assert
    assert answers == (NAMES, NAMES)
    assert laptop_rows == 4
