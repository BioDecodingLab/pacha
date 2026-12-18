"""The model source: the anticorruption layer between PACHA and the models it imports (TC-5).

``ModelSource`` serves ModelSourcePort. A person imports a model in one of two ways (UC-28 main.1):
a public model, which the adapter downloads with requests from the address that the table of
public models holds (S12 of D-1061), or a file that she gives, which is never a public model
(D-920). In both ways the adapter stores the weights in the model's own local folder (S6 of
D-1061) and hands the core the model's categories as plain texts, so no name from the model's
format reaches the core.

A download that fails or arrives damaged registers nothing: the adapter raises ModelSourceError
and keeps how the download ended, which ``last_download`` gives (UC-28 E7, E7.1). Bytes that give
the table's digest but open as no model, or as another model than the line says, register nothing
either: the adapter raises ModelNotRunnable (UC-28 E1) and keeps the line as a model that does not
run, so ``check_runnable`` answers False for it and the next import downloads nothing (X1 of
import_external_model; UC-28 E1.1).
"""

import hashlib
from pathlib import Path

from pacha.models.downloads import (
    Download,
    DownloadProgress,
    RefusedDownloadError,
    RequestsTransport,
    TransientDownloadError,
)
from pacha.models.errors import ModelNotRunnable
from pacha.models.local_models import ModelFolders
from pacha.models.model_reader import ModelDescription, ModelReader, OnnxReader
from pacha.models.ports import ModelSourceError
from pacha.models.public_models import PUBLIC_MODELS, PublicModel, public_model_of
from pacha.models.rules import megabytes
from pacha.shared_kernel.dtos import DownloadOutcome, ModelToImport
from pacha.shared_kernel.enumerations import DownloadFault
from pacha.shared_kernel.errors import InvalidInputError, UnknownIdentifierError
from pacha.shared_kernel.identifiers import ModelId

_CHUNK = 1 << 20
_ONNX_SUFFIX = ".onnx"
_PARAMETER = "model_to_import"


class ModelSource:
    """Serves ModelSourcePort over the table of public models and the files that a person gives.

    The adapter keeps in memory how the last failed download of each public model ended, and
    which lines brought a file that does not run: the window asks right after the failure, and a
    new core starts with a clean sheet. A part file on the disk keeps the bytes that arrived, so a
    new import continues the download.
    """

    def __init__(
        self,
        root: Path,
        *,
        table: tuple[PublicModel, ...] = PUBLIC_MODELS,
        download: Download | None = None,
        reader: ModelReader | None = None,
    ) -> None:
        """Keep the folder of models, the table and the outside services.

        Args:
            root: This computer's folder of models; it need not exist yet.
            table: The public models of the release.
            download: Brings a public model's bytes, trying again after a fault; requests by
                default, with the pauses of ``RETRY_PAUSES``.
            reader: Opens a model's file; ONNX Runtime by default.
        """
        self._table = table
        self._folders = ModelFolders(root)
        self._download = Download(RequestsTransport()) if download is None else download
        self._reader = OnnxReader() if reader is None else reader
        self._failed: dict[PublicModel, DownloadOutcome] = {}
        self._not_running: set[PublicModel] = set()

    def check_runnable(self, model_to_import: ModelToImport) -> bool:
        """Tell whether PACHA can run the model.

        A public model of the table is runnable without a download, so the mapping and the room
        check come first. A download is refused unless its bytes give the table's SHA-256, and
        ``store_weights`` then opens them with ONNX Runtime (UC-28 E1). When that file does not
        run, the adapter keeps the line in memory and this check answers False: the validation
        lists the failure (UC-28 E1.1), and a new import stops before it downloads the same file
        again. The check opens a file that a person gives with ONNX Runtime.

        Args:
            model_to_import: The model.

        Returns:
            True for a public model of the table whose downloaded file never failed to run, and
            for a file that ONNX Runtime opens as a model with an image input and categories.
            False for a file that is no model, a file that does not exist, a public model that
            is not in the table, a public model whose downloaded file did not run, and a choice
            that names both a public source and a file or neither.
        """
        chosen = self._choose(model_to_import)
        if chosen is None:
            return False
        if isinstance(chosen, PublicModel):
            return chosen not in self._not_running
        return self._reader.describe(chosen) is not None

    def weights_size(self, model_to_import: ModelToImport) -> float:
        """Give the size of the model's weights, which the room check compares with the free room.

        Args:
            model_to_import: The model.

        Returns:
            The size in megabytes of 1,000,000 bytes: the table's size for a public model, so
            no download starts before the room check, and the file's size for a file.

        Raises:
            InvalidInputError: When the choice names no model that the table or a file gives.
            OSError: When the file that a person gave cannot be read.
        """
        chosen = self._required(model_to_import)
        size = chosen.weights_bytes if isinstance(chosen, PublicModel) else chosen.stat().st_size
        return megabytes(size)

    def store_weights(self, model_to_import: ModelToImport, model: ModelId) -> None:
        """Store the model's weights in the model's own folder.

        A public model downloads from the table's address, trying again after a fault. Its
        bytes must give the table's SHA-256, and ONNX Runtime must open them as a model whose
        input and categories are the line's. A file that a person gives is opened and copied.
        The folder appears whole or not at all.

        Args:
            model_to_import: The model.
            model: The identifier that the model will carry, which names its folder (S6 of
                D-1061). The design's call gives no identifier, and Synchronisation moves a
                folder that the identifier names.

        Raises:
            InvalidInputError: When the choice names no model that the table or a file gives.
            ModelSourceError: When the download fails or the file arrives damaged (UC-28 E7).
            ModelNotRunnable: When the file, whether downloaded or given, does not open as a
                model, or a downloaded file reads another input or other categories than its
                line says (X1 of import_external_model). The line of such a download is no
                longer runnable for this core: ``check_runnable`` answers False for it.
            OSError: When the disk refuses a write.
        """
        chosen = self._required(model_to_import)
        if isinstance(chosen, PublicModel):
            self._store_public(chosen, model)
        else:
            self._store_file(chosen, model)

    def last_download(self, model_to_import: ModelToImport) -> DownloadOutcome:
        """Give how the last download of a public model ended, when it failed or arrived damaged.

        The sizes are in bytes, as the contract of get_download_outcome says.

        Args:
            model_to_import: The model.

        Returns:
            The fault, the bytes that arrived and the bytes that the source announced.

        Raises:
            UnknownIdentifierError: When this core knows of no failed download of the model: it
                never downloaded it, the last download ended well, or the core started since.
        """
        chosen = self._choose(model_to_import)
        outcome = self._failed.get(chosen) if isinstance(chosen, PublicModel) else None
        if outcome is None:
            message = f"no failed download of {model_to_import.model_name} is on record"
            raise UnknownIdentifierError(message)
        return outcome

    def categories_of(self, model_to_import: ModelToImport) -> list[str]:
        """Give the model's own categories, in the order of its output.

        Args:
            model_to_import: The model.

        Returns:
            The table's categories for a public model, so the mapping of UC-28 needs no
            download, and the file's for a file. A file that is no model has none, and neither
            has a public model whose downloaded file did not run.
        """
        chosen = self._choose(model_to_import)
        if isinstance(chosen, PublicModel):
            return [] if chosen in self._not_running else list(chosen.categories)
        described = None if chosen is None else self._reader.describe(chosen)
        return [] if described is None else list(described.categories)

    def public_models(self) -> list[ModelToImport]:
        """Give the public models of the table, as the import dialog offers them.

        Returns:
            One row for each line of the table, in the table's order, with no weights file. The
            call reads the table in memory and reaches no network (S12 of D-1061).
        """
        return [line.to_import() for line in self._table]

    def _choose(self, model_to_import: ModelToImport) -> PublicModel | Path | None:
        """Tell which of the two ways the choice takes: a line of the table, a file or neither.

        A file is never a public model (D-920), so a choice that holds both is no valid choice. A
        choice that holds neither finds no line, since every line names its source.
        """
        source = (model_to_import.public_source or "").strip()
        file = (model_to_import.weights_file or "").strip()
        if source and file:
            return None
        if file:
            return Path(file)
        return public_model_of(model_to_import, self._table)

    def _required(self, model_to_import: ModelToImport) -> PublicModel | Path:
        chosen = self._choose(model_to_import)
        if chosen is None:
            problem = "a model comes from one public source of the table, or from one file"
            raise InvalidInputError(_PARAMETER, problem)
        return chosen

    def _store_public(self, line: PublicModel, model: ModelId) -> None:
        part = self._folders.part_file(line.sha256)
        progress = DownloadProgress()
        try:
            self._download.fetch(line.address, part, line.weights_bytes, progress)
        except (TransientDownloadError, RefusedDownloadError) as error:
            self._failed[line] = _outcome(DownloadFault.DOWNLOAD_FAILED, progress)
            message = f"the download of {line.name} {line.version} failed: {error}"
            raise ModelSourceError(message) from error
        if _digest(part) != line.sha256:
            # Damaged bytes are no part of a file, so the next import starts it again, as UC-28
            # E7 lets a person import a model again after a failure.
            part.unlink(missing_ok=True)
            self._failed[line] = _outcome(DownloadFault.FILE_DAMAGED, progress)
            message = f"the file of {line.name} {line.version} arrived damaged"
            raise ModelSourceError(message)
        self._failed.pop(line, None)
        described = self._reader.describe(part)
        expected = ModelDescription(input_size=line.input_size, categories=line.categories)
        if described != expected:
            # Bytes with the right digest can still be no model that reads what the line says,
            # when the line's address or digest names another file. X1 of import_external_model
            # gives the reason: a download may bring a different file. The part file goes, and
            # the line stays in memory as a model that does not run, so list_validation_failures
            # reports it (UC-28 E1.1) and a new import stops at its check without fetching the
            # same bytes. The nightly test of the table fails on such a line (D-1119).
            part.unlink(missing_ok=True)
            self._not_running.add(line)
            message = (
                f"the file of {line.name} {line.version} is no model that reads as its line says"
            )
            raise ModelNotRunnable(message)
        self._folders.place(model, part, line.file_name, expected, copy=False)

    def _store_file(self, path: Path, model: ModelId) -> None:
        described = self._reader.describe(path)
        if described is None:
            message = f"{path.name} is no model PACHA can run"
            raise ModelNotRunnable(message)
        name = (
            path.name if path.name.lower().endswith(_ONNX_SUFFIX) else f"{path.name}{_ONNX_SUFFIX}"
        )
        self._folders.place(model, path, name, described, copy=True)


def _outcome(fault: DownloadFault, progress: DownloadProgress) -> DownloadOutcome:
    return DownloadOutcome(
        download_fault=fault, received=float(progress.received), expected=float(progress.expected)
    )


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()
