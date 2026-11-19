"""The public detector of the nightly tests, downloaded once with requests and checked by digest.

The detector is MegaDetector v6 compact (yolov9-c) in an int8 ONNX export that a public Hugging
Face repository holds, under the AGPL-3.0 of its Ultralytics build. The tests only read it, and
PACHA never ships it; the default detector of D-965 is the MIT build of the same model. Public
models download with requests (S12 of D-1061), and the repository holds no weights (C23 of
D-1066), so the file waits in a folder outside git: the one that PACHA_PUBLIC_MODELS names, or
build/public-models.
"""

import hashlib
import os
from pathlib import Path
from typing import Final

import requests

PUBLIC_MODELS_VARIABLE: Final = "PACHA_PUBLIC_MODELS"
PUBLIC_DETECTOR_URL: Final = (
    "https://huggingface.co/flotek/megadetector-onnx/resolve/main/mdv6-yolov9c-int8.onnx"
)
PUBLIC_DETECTOR_SHA256: Final = "ac55a8a2b5f4637389a4faaed798daef39cc8697d746c78b62f91c3a5fdb700f"
PUBLIC_DETECTOR_INPUT: Final = 640
"""The side of the detector's square input, which its ONNX file fixes."""

PUBLIC_DETECTOR_CATEGORIES: Final = ("animal", "person", "vehicle")
"""MegaDetector's categories, in the order of its output."""

_DEFAULT_FOLDER: Final = Path(__file__).resolve().parents[2] / "build" / "public-models"
_CHUNK: Final = 1 << 20
_TIMEOUT_SECONDS: Final = 60


def public_models_folder() -> Path:
    """Give the folder that keeps the downloaded public models.

    Returns:
        The folder that PACHA_PUBLIC_MODELS names, or build/public-models of this checkout.
    """
    return Path(os.environ.get(PUBLIC_MODELS_VARIABLE, _DEFAULT_FOLDER))


def public_detector(folder: Path) -> Path:
    """Give the public detector's file, downloading it unless the folder holds it already.

    A download lands in a file of its own and replaces the target whole, so two tests that
    download at once never read half a file.

    Args:
        folder: The folder that keeps the public models.

    Returns:
        The detector's ONNX file, whose digest matches PUBLIC_DETECTOR_SHA256.

    Raises:
        ValueError: The downloaded file has another digest.
    """
    target = folder / "mdv6-yolov9c-int8.onnx"
    if target.is_file() and _digest(target) == PUBLIC_DETECTOR_SHA256:
        return target
    folder.mkdir(parents=True, exist_ok=True)
    partial = folder / f".{target.name}.{os.getpid()}.part"
    with requests.get(PUBLIC_DETECTOR_URL, stream=True, timeout=_TIMEOUT_SECONDS) as response:
        response.raise_for_status()
        with partial.open("wb") as file:
            for chunk in response.iter_content(_CHUNK):
                file.write(chunk)
    if _digest(partial) != PUBLIC_DETECTOR_SHA256:
        partial.unlink()
        problem = f"the file at {PUBLIC_DETECTOR_URL} changed, so its digest no longer matches"
        raise ValueError(problem)
    partial.replace(target)
    return target


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()
