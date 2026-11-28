"""Tests of the plugin that gives ONNX Runtime, DuckDB and x265 one thread in the check «tests»."""

import ast
import importlib
from pathlib import Path

import pytest
from PIL import Image

from tests.support import media_samples
from tests.support.one_thread import WORKER_MODULES, X265_LIMITS, limit_threads

WORKER_FOLDER = Path(__file__).resolve().parents[3] / "src" / "pacha_worker"
# The sizes of the tests' HEIC photos, with an odd size and a larger one that a later test may
# ask for.
SIZES = [(16, 16), (64, 48), (65, 49), (256, 192), (640, 480)]


def _calls_usable_cores(source: str) -> bool:
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "usable_cores"
        for node in ast.walk(ast.parse(source))
    )


def test_the_plugin_names_every_module_of_the_worker_that_calls_usable_cores() -> None:
    # A module that the list misses would size its pool by every core in the check «tests».
    calling = {
        f"pacha_worker.{path.stem}"
        for path in WORKER_FOLDER.glob("*.py")
        if _calls_usable_cores(path.read_text(encoding="utf-8"))
    }

    assert calling == set(WORKER_MODULES)


def test_each_module_of_the_worker_counts_one_core_until_the_limits_end() -> None:
    modules = [importlib.import_module(name) for name in WORKER_MODULES]
    before = [module.usable_cores for module in modules]

    with pytest.MonkeyPatch.context() as patch:
        limit_threads(patch)
        limited = [module.usable_cores() for module in modules]

    assert limited == [1] * len(modules)
    assert [module.usable_cores for module in modules] == before


def test_each_heic_photo_takes_one_pool_of_x265_until_the_limits_end() -> None:
    before = dict(media_samples.HEIC_ENCODER_SETTINGS)

    with pytest.MonkeyPatch.context() as patch:
        limit_threads(patch)
        limited = dict(media_samples.HEIC_ENCODER_SETTINGS)
    after = dict(media_samples.HEIC_ENCODER_SETTINGS)

    assert limited == {**before, "x265:pools": "1"}
    assert after == before


@pytest.mark.parametrize("size", SIZES, ids=[f"{width}x{height}" for width, height in SIZES])
def test_one_pool_of_x265_writes_the_same_heic_photo_as_its_default(
    size: tuple[int, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The check «tests» may limit a helper's threads only while its samples stay the same. The
    # helper draws new noise at each call, so both photos take one drawn image.
    noise = Image.effect_noise(size, 40)
    monkeypatch.setattr(Image, "effect_noise", lambda *_: noise)
    for name in X265_LIMITS:
        monkeypatch.delitem(media_samples.HEIC_ENCODER_SETTINGS, name, raising=False)
    default = media_samples.heic(size=size)

    with pytest.MonkeyPatch.context() as patch:
        limit_threads(patch)
        limited = media_samples.heic(size=size)

    assert limited == default
