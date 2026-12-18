"""The public models that a release can download, in one table (S12 of D-1061).

The dialog of UC-28 asks for a named public source, a name, a version and a size, and for no
address. The table therefore holds the rest of what a download needs: the address of the weights
file and that file's SHA-256. A model that is not in the table enters as a file, which a person
gives. A release adds a model by one line here (C13 of D-1066).
"""

from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Final

from pacha.shared_kernel.dtos import ModelToImport

_SHA256_HEX_LENGTH: Final = 64
_LOWER_HEX: Final = frozenset("0123456789abcdef")
_ONNX_SUFFIX: Final = ".onnx"


@dataclass(frozen=True, slots=True)
# pylint: disable-next=too-many-instance-attributes  # One attribute for each fact that a download needs.
class PublicModel:
    """One public model, with what PACHA needs to download its weights and to trust them.

    Attributes:
        source: The public source that the person names, such as «Microsoft AI for Good».
        name: The model's name, such as «MegaDetector».
        version: The model's version, such as «v6».
        size: The model's size, such as «compact»; each size is a model of its own (D-818).
        address: Where the weights file lies; the download reads it with requests.
        file_name: The name that the weights file takes in the model's folder. It ends in
            «.onnx», because the worker reads the one ONNX file among a job's weights.
        sha256: The SHA-256 of the weights file, in lower-case hexadecimal. The adapter refuses
            a download whose bytes give another one.
        weights_bytes: The size of the weights file in bytes. The room check reads it before the
            download starts, so a computer without room never begins one (UC-28 E6).
        input_size: The side, in pixels, of the square image that the model reads.
        categories: The model's own categories, in the order of its output. The mapping of
            UC-28 reads them before the download, so the table keeps them.
    """

    source: str
    name: str
    version: str
    size: str
    address: str
    file_name: str
    sha256: str
    weights_bytes: int
    input_size: int
    categories: tuple[str, ...]

    def __post_init__(self) -> None:
        """Refuse a line that no download could use or check.

        Raises:
            ValueError: When a text is empty, the digest is no SHA-256, the file name is no plain
                ONNX file name, or a number or the categories are missing.
        """
        texts = (self.source, self.name, self.version, self.size, self.address)
        if not all(text.strip() for text in texts):
            problem = f"a public model names its source, name, version, size and address: {self}"
            raise ValueError(problem)
        if len(self.sha256) != _SHA256_HEX_LENGTH or not set(self.sha256) <= _LOWER_HEX:
            problem = f"{self.name} {self.version} needs a lower-case SHA-256 of 64 digits"
            raise ValueError(problem)
        plain = PurePosixPath(self.file_name).name == self.file_name
        if not plain or not self.file_name.lower().endswith(_ONNX_SUFFIX):
            problem = f"the weights file of {self.name} {self.version} needs a plain ONNX name"
            raise ValueError(problem)
        if self.weights_bytes <= 0 or self.input_size <= 0 or not self.categories:
            problem = f"{self.name} {self.version} needs a size, an input and categories"
            raise ValueError(problem)

    def matches(self, model_to_import: ModelToImport) -> bool:
        """Tell whether a person's choice names this model.

        The comparison ignores case and the spaces around each text, because a person types the
        name of a public source and the table prints it.

        Args:
            model_to_import: What the person chose.

        Returns:
            True when the source, name, version and size are those of this line.
        """
        chosen = (
            model_to_import.public_source,
            model_to_import.model_name,
            model_to_import.model_version,
            model_to_import.model_size,
        )
        return _key(self.source, self.name, self.version, self.size) == _key(*chosen)

    def to_import(self) -> ModelToImport:
        """Give the row that the import dialog offers for this line.

        The row names the model and holds no weights file, because PACHA downloads the weights of
        a public model from the address that only this table knows (UC-28 main.1). A person who
        picks the row gives back the same four texts, which ``matches`` finds again.

        Returns:
            The model to import, with the line's source, name, version and size.
        """
        return ModelToImport(
            public_source=self.source,
            weights_file=None,
            model_name=self.name,
            model_version=self.version,
            model_size=self.size,
        )


def _key(*texts: str | None) -> tuple[str, ...]:
    return tuple((text or "").strip().casefold() for text in texts)


PUBLIC_MODELS: Final = (
    PublicModel(
        source="Microsoft AI for Good",
        name="MegaDetector",
        version="v6",
        size="MDV6-yolov9-c",
        # The publisher's own record of model weights, which UC-28 names as MegaDetector's
        # public source (S12 of D-1061). This file is the Ultralytics build, whose metadata
        # names the AGPL-3.0, and not the MIT build that UC-28 and D-965 call «MDV6-mit-yolov9-c»:
        # the record holds the MIT build only as a PyTorch checkpoint, and the installer carries
        # ONNX Runtime only (S5 of D-1061). The size therefore stays «MDV6-yolov9-c», so this
        # build never takes the name or the default threshold of 0.2 that D-965 gives the MIT
        # build. The record's checksum, an MD5 that starts 3db79883, agrees with the bytes of
        # this digest. The table holds no licence: the person declares it at the import, and a
        # restriction raises the warning of UC-28 E3.
        address="https://zenodo.org/records/15398270/files/MDV6-yolov9-c.onnx?download=1",
        file_name="MDV6-yolov9-c.onnx",
        sha256="ef9d9e8cc767d7bc987c529e7596604f67ef577c3f6f0af8ecd97d23afa90355",
        weights_bytes=101_437_043,
        input_size=640,
        categories=("animal", "person", "vehicle"),
    ),
)
"""The public models of this release, in the order of the dialog's list."""


def public_model_of(
    model_to_import: ModelToImport, table: tuple[PublicModel, ...] = PUBLIC_MODELS
) -> PublicModel | None:
    """Find the line of the table that a person's choice names.

    Args:
        model_to_import: What the person chose.
        table: The public models of the release.

    Returns:
        The line, or None when the table holds no such model, which then enters as a file.
    """
    return next((line for line in table if line.matches(model_to_import)), None)
