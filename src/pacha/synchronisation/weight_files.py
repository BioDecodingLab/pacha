"""The move of model weights between this computer and the shared folder (S6 of D-1061).

Each model keeps its weights in a folder of its own, named by the model's identifier, both in
the folder «models» of the shared folder and in this computer's folder of models. rclone moves
the files, through the cloud store that the running core reaches (D-263, D-1050). No operation
of the catalog runs the move, and no code runs ``WeightFiles.move`` yet: the exchange must run it
after it applies the arrived records, on the thread that opened the module's file. Task MD-SOURCE
places this computer's folder of models, which ``local`` names. Until the exchange runs the move,
the listing stays empty, so CloudFileView finds no weights file and
``delete_retired_weight_files`` deletes nothing.

Each move compares what the records ask with what both places hold, so a move that a silent
cloud store stopped continues at the next move, and a second move with nothing new changes
nothing. The following steps follow one model's weights:

1. A practitioner imports a detector of 81 MB on her laptop. Once its Model record counts, her
   next move uploads the file, and every other computer's next move downloads it.
2. An expert deletes its weights. Once the deletion counts, every computer's next move removes
   its own copy (D-853).
3. The file in the shared folder stays until a coordinator's PACHA deletes it for good through
   Models and datasets. On a shared drive every other member holds the storage's Contributor
   role, which adds and changes files but cannot delete them (D-895, D-1023).

A file in the cloud store is never replaced: a move uploads only the files that the shared
folder lacks, and downloads only the files that this computer lacks. A file that a coordinator's
PACHA deleted for good never comes back either, since a move neither uploads nor downloads it.
"""

import shutil
import tempfile
import uuid
from collections.abc import Iterable
from pathlib import Path, PurePosixPath
from typing import Final

from pacha.shared_kernel.enumerations import FolderKind
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ModelId
from pacha.synchronisation.exchange_sources import folders_in
from pacha.synchronisation.ports import CloudStore, OrganisationFolderStore, StoredFile
from pacha.synchronisation.weights import ModelWeights, WeightsRows

WEIGHTS_FOLDER: Final = "models"
"""The folder of the shared folder that holds one folder of weights per model (S6 of D-1061)."""

_LISTED: Final = 'INSERT INTO "weights_file" ("path", "model", "size") VALUES (?, ?, ?)'

# The parts of a path that name no file or folder of their own: none, the folder itself and its
# parent.
_NO_NAME: Final = frozenset({"", ".", ".."})


class WeightFiles:
    """Uploads, downloads and removes the weights files that the records ask for."""

    def __init__(
        self, own: OwnFile, store: CloudStore, kept: OrganisationFolderStore, local: Path
    ) -> None:
        """Keep the module's file, the cloud store and this computer's folder of models.

        Args:
            own: The module's own file, which keeps the flags of each model and the listing.
            store: The cloud store that the running core reaches.
            kept: The kept path of the organisation's folder «PACHA · name».
            local: This computer's folder of models, which holds one folder per model.
        """
        self._own = own
        self._store = store
        self._kept = kept
        self._local = local

    def move(self) -> None:
        """Bring this computer's weights and the shared folder in line with the records.

        A computer of no organisation moves nothing. Each model whose deletion counts loses its
        copy on this computer. Each model whose registration counts, that no deletion names and
        whose file no record says left for good sends the files that the shared folder lacks,
        and receives the files that this computer lacks. The module's file then keeps what the
        shared folder lists, which CloudFileView reads (D-1038).

        Raises:
            CloudStoreError: When the cloud store does not answer or refuses. The files moved
                before stay, and the next move continues with the rest.
            OSError: When this computer's disk refuses a download, such as when it is full. The
                download's temporary file goes, and the next move tries again.
        """
        root = self._kept.last()
        if root is None:
            return
        folder = f"{folders_in(root)[FolderKind.SHARED_FOLDER].folder}/{WEIGHTS_FOLDER}"
        listed = _by_model(folder, self._store.list_files(folder))
        for weights in WeightsRows(self._own.connection).models():
            here = self._local / str(weights.model)
            if weights.retired or weights.removed:
                # A copy that the system keeps open, such as weights that a running model holds on
                # Windows, stays for now; its flag stays set, so the next move removes it.
                shutil.rmtree(here, ignore_errors=True)
            elif weights.wanted and not weights.gone:
                # A model is gone without a counted deletion here when Models and datasets counted
                # a deletion that this module refused by role. Its file left the shared folder for
                # good, and CloudFileView reports it gone, so an upload would bring back a file
                # that no PACHA deletes again (D-895).
                in_cloud = listed.setdefault(weights.model, {})
                self._send(folder, weights, here, in_cloud)
                self._receive(folder, weights, here, in_cloud)
        with self._own.transaction() as connection:
            connection.execute('DELETE FROM "weights_file"')
            connection.executemany(
                _LISTED,
                (
                    (f"{folder}/{model}/{name}", to_column(model), size)
                    for model, files in listed.items()
                    for name, size in files.items()
                ),
            )

    def _send(
        self, folder: str, weights: ModelWeights, here: Path, in_cloud: dict[str, int]
    ) -> None:
        """Upload each file of a model's folder on this computer that the shared folder lacks."""
        for name in _files_in(here):
            if name not in in_cloud:
                content = here.joinpath(*PurePosixPath(name).parts).read_bytes()
                self._store.write_file(f"{folder}/{weights.model}/{name}", content)
                in_cloud[name] = len(content)

    def _receive(
        self, folder: str, weights: ModelWeights, here: Path, in_cloud: dict[str, int]
    ) -> None:
        """Download each file of a model that the shared folder lists and this computer lacks.

        A file lands in a hidden temporary file in the folder of models, outside every model's
        folder, then takes its name in one step. A download cut short therefore never leaves part
        of a file among the model's weights, and a write that fails removes its temporary file. A
        download whose size differs from the listing's is dropped and tried at the next move.
        """
        held = set(_files_in(here))
        for name, size in sorted(in_cloud.items()):
            if name in held:
                continue
            content = self._store.read_file(f"{folder}/{weights.model}/{name}")
            if len(content) != size:
                continue
            target = here.joinpath(*PurePosixPath(name).parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            # The with block removes the temporary file unless the rename took it (C10 of D-1066).
            with tempfile.NamedTemporaryFile(
                dir=self._local, prefix=".", delete_on_close=False
            ) as part:
                part.write(content)
                part.close()
                Path(part.name).replace(target)


def _files_in(here: Path) -> list[str]:
    """List the files under a model's folder, as paths with «/» from the folder, in order.

    A file whose name no other computer could write inside its own folder stays off the list, so
    a move never uploads a file that the listing would leave out (see ``_stays_inside``).
    """
    if not here.is_dir():
        return []
    names = (path.relative_to(here).as_posix() for path in here.rglob("*") if path.is_file())
    return sorted(name for name in names if _stays_inside(name))


def _by_model(folder: str, stored: Iterable[StoredFile]) -> dict[ModelId, dict[str, int]]:
    """Group the files of the folder «models» by the model whose folder holds them.

    A file outside a model's folder, in a folder whose name is no identifier, or whose path
    would lead out of the model's folder belongs to no model, so a move neither copies nor lists
    it.

    Returns:
        For each model, the size of each file by its path from the model's folder.
    """
    found: dict[ModelId, dict[str, int]] = {}
    for file in stored:
        inside = file.path.removeprefix(f"{folder}/")
        model_folder, _, name = inside.partition("/")
        try:
            model = ModelId(uuid.UUID(model_folder))
        except ValueError:
            continue
        # A move names each folder by the canonical text of its identifier, so another spelling
        # of the same identifier is a folder that no move wrote.
        if str(model) == model_folder and _stays_inside(name):
            found.setdefault(model, {})[name] = file.size
    return found


def _stays_inside(name: str) -> bool:
    """Tell whether a path from a model's folder names a file inside that folder on every system.

    Any member can write any name into the shared folder, so a listed name could lead another
    computer's download out of its folder of models. A path stays inside when each part between
    two «/» names a file or folder: none is empty, «.» or «..», and none holds a backslash or a
    colon, which Windows reads as a separator and a drive. An absolute path starts with an empty
    part.
    """
    return all(
        part not in _NO_NAME and "\\" not in part and ":" not in part for part in name.split("/")
    )
