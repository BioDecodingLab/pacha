"""Tests that the guards refuse exactly the SQLite openings and binds that break a boundary.

Each case runs a small function whose module name puts it inside a package of the core, as
the guard sees the module of the code that calls ``sqlite3.connect`` (D-1057, D-1119). A
module's service that calls a view, or a view that calls a kernel helper, is two such
functions, one calling the other.
"""

import socket
import sqlite3
import types
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from tests.contracts.architecture.guards import forget_writers

type Opener = Callable[[str], None]


def _open_file(database: str) -> None:
    connection = sqlite3.connect(database, uri=database.startswith("file:"))
    connection.close()


def _opener_in(module: str) -> Opener:
    """Copy _open_file into a function that runs as code of the named module.

    The copy keeps the code and takes globals whose ``__name__`` is the module, which is what
    the guard reads in each frame.
    """
    opener: Opener = types.FunctionType(
        _open_file.__code__, {"__name__": module, "sqlite3": sqlite3}
    )
    return opener


def _call(view: Opener, database: str) -> None:
    view(database)


def _service_in(module: str) -> Callable[[Opener, str], None]:
    """Copy _call into a function that runs as code of the named module and calls an opener."""
    service: Callable[[Opener, str], None] = types.FunctionType(
        _call.__code__, {"__name__": module}
    )
    return service


def _read_only(path: Path) -> str:
    return f"file:{path}?mode=ro"


@pytest.fixture
def media_file(tmp_path: Path) -> str:
    path = tmp_path / "media.sqlite3"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE medium (id INTEGER PRIMARY KEY)")
    return str(path)


def test_a_module_opens_its_own_file_for_writing_as_often_as_it_needs(media_file: str) -> None:
    media = _opener_in("pacha.media.store")

    media(media_file)
    media(media_file)


def test_a_second_module_that_opens_the_file_for_writing_is_refused(media_file: str) -> None:
    _opener_in("pacha.media.store")(media_file)

    with pytest.raises(PermissionError, match=r"pacha\.annotation\.store opened .* media writes"):
        _opener_in("pacha.annotation.store")(media_file)


def test_a_second_module_that_reads_the_file_without_the_views_is_refused(
    media_file: str,
) -> None:
    _opener_in("pacha.media.store")(media_file)

    with pytest.raises(PermissionError, match=r"pacha\.annotation\.store read .* media writes"):
        _opener_in("pacha.annotation.store")(_read_only(Path(media_file)))


def test_a_module_reads_its_own_file_or_a_file_of_no_known_writer(media_file: str) -> None:
    _opener_in("pacha.annotation.store")(_read_only(Path(media_file)))
    _opener_in("pacha.media.store")(media_file)

    _opener_in("pacha.media.store")(_read_only(Path(media_file)))


def test_a_view_that_a_module_calls_reads_another_module_file(media_file: str) -> None:
    _opener_in("pacha.media.store")(media_file)
    views = _opener_in("pacha.shared_kernel.views")

    _service_in("pacha.annotation.service")(views, _read_only(Path(media_file)))


def test_a_view_that_a_module_calls_is_refused_as_the_view_when_it_could_write(
    media_file: str,
) -> None:
    views = _opener_in("pacha.shared_kernel.views")

    with pytest.raises(PermissionError, match=r"pacha\.shared_kernel\.views opened .* a view"):
        _service_in("pacha.annotation.service")(views, media_file)


def test_a_view_that_opens_through_a_kernel_helper_is_judged_as_the_view(
    media_file: str,
) -> None:
    helper = _opener_in("pacha.shared_kernel.database")
    views = _service_in("pacha.shared_kernel.views")
    views(helper, _read_only(Path(media_file)))

    with pytest.raises(PermissionError, match=r"pacha\.shared_kernel\.views opened .* a view"):
        views(helper, media_file)


def test_kernel_code_that_a_module_calls_is_judged_by_no_rule(media_file: str) -> None:
    _opener_in("pacha.media.store")(media_file)
    outbox = _opener_in("pacha.shared_kernel.services")

    _service_in("pacha.annotation.service")(outbox, media_file)


def test_the_views_reading_a_file_read_only_pass(media_file: str) -> None:
    views = _opener_in("pacha.shared_kernel.views")

    views(_read_only(Path(media_file)))
    views(f"file:{media_file}?immutable=1")


@pytest.mark.parametrize("module", ["pacha.shared_kernel.views", "pacha.shared_kernel.views.media"])
def test_the_views_opening_a_file_they_could_write_are_refused(
    module: str, media_file: str
) -> None:
    views = _opener_in(module)

    with pytest.raises(PermissionError, match="a view opens its module's file read-only"):
        views(media_file)
    with pytest.raises(PermissionError, match="a view opens its module's file read-only"):
        views(f"file:{media_file}?mode=rw")


def test_memory_databases_and_code_outside_the_core_are_never_refused(media_file: str) -> None:
    _opener_in("pacha.media.store")(media_file)

    _opener_in("pacha.shared_kernel.views")(":memory:")
    _opener_in("pacha.annotation.store")("file:scratch?mode=memory")
    _opener_in("tests.helpers")(media_file)
    _opener_in("pacha.shared_kernel.services")(media_file)


def test_forgetting_the_writers_lets_another_module_own_the_file(media_file: str) -> None:
    _opener_in("pacha.media.store")(media_file)

    forget_writers()

    _opener_in("pacha.annotation.store")(media_file)


def test_a_bind_to_port_0_passes_and_reports_the_chosen_port() -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as bound:
        bound.bind(("127.0.0.1", 0))

        assert bound.getsockname()[1] > 0


@pytest.mark.parametrize("port", [1, 8000, 65535])
def test_a_bind_to_a_fixed_port_is_refused_before_it_happens(port: int) -> None:
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as bound,
        pytest.raises(PermissionError, match=f"a test bound port {port}; bind port 0"),
    ):
        bound.bind(("127.0.0.1", port))
