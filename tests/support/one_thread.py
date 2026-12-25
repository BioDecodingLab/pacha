"""A pytest plugin that gives three thread pools of a test process one thread each.

The check «tests» of ``scripts/check.sh`` loads this plugin with ``-p tests.support.one_thread``,
and the nightly mutation step loads it through [tool.mutmut] of ``pyproject.toml``. Both run
many test processes at once, beside other work of the node. On 27 November 2026, on 48 cores of
affinity, a worker of the check held a median of 97 threads, though each test needs one, because
several libraries start one thread per core (D-1119). The benchmarks keep their four threads,
since QA-3 times ONNX Runtime on four cores, and the nightly test runs keep every library's own
default.

The libraries that read their limit from the environment get it from the script itself, since
they read it once, when they load: OpenBLAS behind NumPy, OpenMP behind PyTorch and rayon
behind the media digests. This plugin limits the three pools that a setting in code sizes:

- ONNX Runtime's threads of a session, which the models worker takes from ``usable_cores()``.
- DuckDB's threads for queries and for input and output, which default to the node's 256 cores.
- x265's threads for each HEIC photo of ``tests.support.media_samples``, about 260 on the node.

FFmpeg's encoders of the invented clips keep their threads, since one thread writes other bytes.
"""

import importlib
from collections.abc import Iterator
from typing import Final

import pytest

WORKER_MODULES: Final = (
    "pacha_worker.detection",
    "pacha_worker.filling",
    "pacha_worker.runners",
    "pacha_worker.scoring",
)
"""The models worker's modules that call ``usable_cores()``, each through a name of its own."""

DUCKDB_LIMITS: Final = {"threads": "1", "async_threads": "1"}
"""DuckDB's settings of one thread for queries and one for input and output."""

X265_LIMITS: Final = {"x265:pools": "1"}
"""x265's setting of one pool of one thread, which writes the same bytes as its default."""


def one_core() -> int:
    """Give one core, the count that ONNX Runtime and PyTorch then take in a test worker.

    Returns:
        1.
    """
    return 1


def limit_threads(patch: pytest.MonkeyPatch) -> None:
    """Give ONNX Runtime, DuckDB and x265 one thread each, until the patch is undone.

    Each module of ``WORKER_MODULES`` imported ``usable_cores`` by its name, so the patch
    replaces each of those names. A test module that imported the function itself, such as
    the test of ``usable_cores``, keeps the real count.

    Args:
        patch: The monkeypatch that holds the changes and undoes them.
    """
    for module in WORKER_MODULES:
        patch.setattr(f"{module}.usable_cores", one_core)
    # pytest loads this plugin before coverage starts, so PACHA's modules load only here, at the
    # first test; an import at the top would hide their import-time lines from the floors.
    copied_tables = importlib.import_module("pacha.shared_kernel.copied_tables")
    for name, value in DUCKDB_LIMITS.items():
        # copying_tables opens every DuckDB connection with these settings, so one change limits
        # each connection of a test (D-1119).
        # pylint: disable-next=protected-access  # The settings live only under this name.
        patch.setitem(copied_tables._IN_MEMORY, name, value)  # noqa: SLF001  # Their one home.
    samples = importlib.import_module("tests.support.media_samples")
    for name, value in X265_LIMITS.items():
        # x265 sizes its pool by the node's 256 cores and ignores the worker's affinity.
        patch.setitem(samples.HEIC_ENCODER_SETTINGS, name, value)


@pytest.fixture(autouse=True, scope="session")
def one_thread_per_pool() -> Iterator[None]:
    """Keep the limits for every test of a worker's session.

    Yields:
        None while the session runs.
    """
    with pytest.MonkeyPatch.context() as patch:
        limit_threads(patch)
        yield
