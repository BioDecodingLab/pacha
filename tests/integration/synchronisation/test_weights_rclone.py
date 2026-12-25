"""Model weights travel between two computers through rclone and the record bus (S6 of D-1061).

rclone runs as PACHA runs it, a daemon behind its remote control, over a remote that is a local
folder of the test (D-263). Each computer keeps its real file of Synchronisation and membership,
and the bus hands it the records of Models and datasets in arrival order (D-1056, D-1091).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Final

from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.enumerations import Role
from pacha.synchronisation.adapters.rclone import RcloneControl, RcloneStore
from pacha.synchronisation.folder_paths import WholeFolder
from pacha.synchronisation.subscriber import SynchronisationSubscriber
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.weight_files import WeightFiles
from pacha.synchronisation.weights import MODEL, WEIGHTS_DELETION
from tests.support.bus import History, Waiting, arrival
from tests.support.synchronisation import FakeOrganisationFolders
from tests.support.weights import DETECTOR, EXPERT, PRACTITIONER, act, grant

_WEIGHTS: Final = bytes(range(256)) * 64


@contextmanager
def _computer(
    folder: Path, history: History, store: RcloneStore
) -> Iterator[tuple[RecordBus, WeightFiles]]:
    """Open one computer's file, with its subscriber on a bus over the shared history."""
    (folder / "data").mkdir(parents=True)
    with open_own_file(folder / "data") as own:
        bus = RecordBus(history, Waiting(history))
        bus.subscribe(SynchronisationSubscriber(own).subscriber)
        folders = FakeOrganisationFolders(WholeFolder("PACHA · Bosque Alto"))
        yield bus, WeightFiles(own, store, folders, folder / "models")


def test_weights_go_up_from_one_computer_down_to_another_and_leave_both(
    tmp_path: Path, rclone_control: RcloneControl
) -> None:
    store = RcloneStore(rclone_control, str(tmp_path / "remote"))
    history = History()
    imported = tmp_path / "laptop" / "models" / str(DETECTOR)
    imported.mkdir(parents=True)
    (imported / "detector.onnx").write_bytes(_WEIGHTS)
    received = tmp_path / "office" / "models" / str(DETECTOR) / "detector.onnx"
    in_remote = tmp_path / "remote" / "shared" / "models" / str(DETECTOR)
    with (
        _computer(tmp_path / "laptop", history, store) as (laptop_bus, laptop),
        _computer(tmp_path / "office", history, store) as (office_bus, office),
    ):
        history.land(arrival(grant(EXPERT, Role.EXPERT), 1))
        history.land(arrival(act(MODEL, PRACTITIONER, DETECTOR), 2))
        laptop_bus.catch_up()
        office_bus.catch_up()
        laptop.move()
        office.move()
        uploaded = (in_remote / "detector.onnx").read_bytes()
        downloaded = received.read_bytes()

        history.land(arrival(act(WEIGHTS_DELETION, EXPERT, DETECTOR), 3))
        laptop_bus.catch_up()
        office_bus.catch_up()
        laptop.move()
        office.move()

        assert uploaded == downloaded == _WEIGHTS
        assert not imported.exists()
        assert not received.exists()
        # The remote keeps the file, which only a coordinator's PACHA deletes for good (D-1023).
        assert (in_remote / "detector.onnx").read_bytes() == _WEIGHTS
