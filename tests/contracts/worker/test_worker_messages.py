"""Tests that every message between the core and the models worker reads back equal.

The core sends the worker a job sheet that lists everything one job needs, and the worker runs
models and never opens a database (D-1058). The two processes talk in Pydantic messages over a
pipe (D-1050), and the job kit of an HPC carries the same job sheet (S3 of D-1061). The
messages are the arguments and answers of the core's ``WorkerPort``, so each one must survive a
trip through strict JSON: a value that one side writes and the other cannot read fails here.
"""

import ast
import dataclasses
import importlib.util
import inspect
import math
import subprocess
import sys
import types
import typing
from collections.abc import Callable, Iterable, Mapping, MutableMapping, MutableSequence, Sequence
from decimal import Decimal
from itertools import chain
from pathlib import Path, PurePath
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import BaseModel, TypeAdapter

from pacha.models.domain import JobSheet
from pacha.models.ports import WorkerPort
from tests.contracts.architecture.boundaries import DRIVERS, imported_packages
from tests.contracts.operations.contract import PENDING
from tests.support.worker_messages import MESSAGE_STRATEGIES, MessageStrategies

# The design leaves the worker's package unnamed; this name is the one its task must use, so
# that this file finds it (docs/testing.md, «The boundaries between the parts have contract
# tests»).
WORKER_PACKAGE: Final = "pacha_worker"
PENDING_WORKER: Final = f"{PENDING} the models worker's package {WORKER_PACKAGE} does not exist yet"
# pathlib drops a part «.», so Path(".") has no parts, and a part «..» climbs out of its
# folder; neither names a file, so no drawn part is one of them alone.
_PATH_PART: Final = st.text(alphabet="abcdefghij-_.0123456789éñ", min_size=1, max_size=8).filter(
    lambda part: part not in {".", ".."}
)
# JSON has no number for NaN or infinity, so a message's numbers are drawn finite.
_FINITE_NUMBERS: Final[Mapping[object, st.SearchStrategy[object]]] = {
    float: st.floats(allow_nan=False, allow_infinity=False),
    Decimal: st.decimals(allow_nan=False, allow_infinity=False),
}
# A map or a collection of these kinds draws its keys, values and items through values_of, so
# that a number at any depth of a message stays finite. A sequence is drawn as a list, since
# Pydantic reads a JSON array back as a list.
_MAPS: Final = frozenset({dict, Mapping, MutableMapping})
_COLLECTIONS: Final[Mapping[object, Callable[[Iterable[object]], object]]] = {
    tuple: tuple,
    list: list,
    Sequence: list,
    MutableSequence: list,
    set: set,
    frozenset: frozenset,
}
# The entry point would start the worker, so the import check leaves it to the source scan.
_ENTRY_POINT: Final = "__main__"
# A fresh interpreter loads every module of the package and prints the modules that the
# loading added, so that a library loaded at the interpreter's start, such as a coverage
# tracer, counts against no package.
_LOAD_EVERY_MODULE: Final = f"""
import importlib, pkgutil, sys
sys.path[:0] = sys.argv[2:]
before = set(sys.modules)
package = importlib.import_module(sys.argv[1])
for module in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
    if module.name.rpartition(".")[2] != "{_ENTRY_POINT}":
        importlib.import_module(module.name)
print(*sorted(set(sys.modules) - before), sep="\\n")
"""


def values_of(
    annotation: object,
    registered: MessageStrategies = MESSAGE_STRATEGIES,
) -> st.SearchStrategy[object]:
    """Draw values of a message's type, field by field, or from the strategy registered for it.

    JSON has no number for NaN or infinity, so a message carries finite numbers only, at any
    depth of its maps and sequences. A path is drawn from short parts, since Hypothesis draws
    no path of its own. A message whose constructor refuses some values takes its strategy, or
    those of its checked fields, from the table in tests/support/worker_messages.py, wherever
    it appears inside another message.

    Args:
        annotation: A type of the messages: a class, a union, a NewType or a collection.
        registered: The strategies of the messages whose constructor checks a rule.

    Returns:
        A strategy that draws values of that type.
    """
    if annotation in registered.whole:
        return registered.whole[annotation]
    supertype = getattr(annotation, "__supertype__", None)
    if supertype is not None:
        return values_of(supertype, registered)
    if annotation in _FINITE_NUMBERS:
        return _FINITE_NUMBERS[annotation]
    if typing.get_origin(annotation) is not None or isinstance(annotation, types.UnionType):
        return _values_of_generic(annotation, registered)
    if isinstance(annotation, type):
        return _values_of_class(annotation, registered)
    return st.from_type(typing.cast("type[object]", annotation))


def _values_of_generic(
    annotation: object, registered: MessageStrategies
) -> st.SearchStrategy[object]:
    origin = typing.get_origin(annotation)
    arguments = typing.get_args(annotation)
    if isinstance(annotation, types.UnionType) or origin is typing.Union:
        return st.one_of(*(values_of(argument, registered) for argument in arguments))
    if origin is tuple and arguments[-1:] != (Ellipsis,):
        return st.tuples(*(values_of(argument, registered) for argument in arguments))
    if origin in _MAPS:
        keys, values = arguments
        return st.dictionaries(
            values_of(keys, registered), values_of(values, registered), max_size=3
        )
    if origin in _COLLECTIONS:
        items = values_of(arguments[0], registered)
        return st.lists(items, max_size=3).map(_COLLECTIONS[origin])
    return st.from_type(typing.cast("type[object]", annotation))


def _values_of_class(annotation: type, registered: MessageStrategies) -> st.SearchStrategy[object]:
    if issubclass(annotation, PurePath):
        path = annotation
        return st.lists(_PATH_PART, min_size=1, max_size=4).map(lambda parts: path(*parts))
    if dataclasses.is_dataclass(annotation):
        hints = typing.get_type_hints(annotation)
        types_of = {
            item.name: hints[item.name] for item in dataclasses.fields(annotation) if item.init
        }
        return st.builds(annotation, **_values_of_fields(annotation, types_of, registered))
    if issubclass(annotation, BaseModel):
        types_of = {name: item.annotation for name, item in annotation.model_fields.items()}
        return st.builds(annotation, **_values_of_fields(annotation, types_of, registered))
    return st.from_type(annotation)


def _values_of_fields(
    message: type,
    types_of: Mapping[str, object],
    registered: MessageStrategies,
) -> dict[str, st.SearchStrategy[object]]:
    chosen = registered.fields.get(message, {})
    # A misspelt field in the table would leave the constructor's rule to the plain draw, so
    # the draw stops at once with the name to correct.
    unknown = sorted(set(chosen) - set(types_of))
    if unknown:
        problem = f"the table of tests/support names fields that {message} lacks: {unknown}"
        raise ValueError(problem)
    return {
        name: chosen[name] if name in chosen else values_of(annotation, registered)
        for name, annotation in types_of.items()
    }


def database_imports(folders: Iterable[Path]) -> list[str]:
    """Name each database library that a file of a package imports, wherever the import sits.

    The scan reads every .py file under the package's folders, so it sees the entry point
    ``__main__.py`` and an import inside a function, which loading the package never runs.

    Args:
        folders: The folders of one package.

    Returns:
        One problem per file and library, such as ``stages/train.py imports peewee``.
    """
    # Windows writes «\» between folders, so the problem names the file with «/» and reads
    # the same on each of the three systems that run the tests (D-1047).
    return [
        f"{path.relative_to(folder).as_posix()} imports {driver}"
        for folder in folders
        for path in sorted(folder.rglob("*.py"))
        for driver in sorted(
            imported_packages(ast.parse(path.read_text(encoding="utf-8"))) & DRIVERS
        )
    ]


def database_libraries_loaded(package: str, *search_path: Path) -> set[str]:
    """Name each database library that loading every module of a package brings in.

    A library that the package imports may import a database library in turn, which no scan
    of the package's own source sees. Every module but the entry point loads in a fresh
    interpreter, so this test's own imports count for nothing.

    Args:
        package: The name of the package to load.
        search_path: Folders to search before the interpreter's own, such as a test's folder.

    Returns:
        The database libraries among the modules that the loading added.
    """
    finished = subprocess.run(  # noqa: S603  # The command holds no outside input.
        [sys.executable, "-c", _LOAD_EVERY_MODULE, package, *map(str, search_path)],
        capture_output=True,
        check=True,
        text=True,
    )
    return {name.partition(".")[0] for name in finished.stdout.split()} & DRIVERS


def _messages() -> list[object]:
    """List each argument and answer of the worker port, with the method it belongs to."""
    messages: list[object] = []
    for name, method in sorted(vars(WorkerPort).items()):
        if name.startswith("_") or not inspect.isfunction(method):
            continue
        for argument, hint in typing.get_type_hints(method).items():
            if hint is not types.NoneType:
                messages.append(pytest.param(hint, id=f"{name}.{argument}"))
    return messages


def _round_trip(annotation: object, value: object) -> None:
    adapter = TypeAdapter(typing.cast("type[object]", annotation))
    written = adapter.dump_json(value)

    read = adapter.validate_json(written, strict=True)

    assert read == value
    assert adapter.dump_json(read) == written


@given(sheet=values_of(JobSheet))
def test_a_job_sheet_reads_back_equal_after_a_trip_through_strict_json(sheet: JobSheet) -> None:
    _round_trip(JobSheet, sheet)


def test_the_worker_port_carries_the_job_sheet() -> None:
    assert pytest.param(JobSheet, id="submit.sheet") in _messages()


@pytest.mark.parametrize("annotation", _messages())
@given(data=st.data())
def test_each_message_of_the_worker_port_reads_back_equal(
    annotation: object,
    data: st.DataObject,
) -> None:
    _round_trip(annotation, data.draw(values_of(annotation)))


@dataclasses.dataclass(frozen=True)
class _Named:
    """An invented message whose constructor refuses an empty name, as C9 of D-1066 asks."""

    name: str

    def __post_init__(self) -> None:
        if not self.name:
            message = "a name is never empty"
            raise ValueError(message)


_Alias = typing.NewType("_Alias", _Named)


@dataclasses.dataclass(frozen=True)
class _Envelope:
    """An invented message that carries a message with a rule in each kind of collection."""

    named: tuple[_Named, ...]
    listed: list[_Named]
    pair: tuple[_Named, int]
    maybe: _Named | None
    alias: _Alias
    by_key: Mapping[str, _Named]
    count: int

    def every_named(self) -> list[_Named]:
        """List each message with a rule that the envelope carries, wherever it sits."""
        maybe = [] if self.maybe is None else [self.maybe]
        return [*self.named, *self.listed, self.pair[0], *maybe, self.alias, *self.by_key.values()]


@dataclasses.dataclass(frozen=True)
class _Measures:
    """An invented message whose numbers sit inside maps and sequences."""

    thresholds: dict[str, float]
    limits: Mapping[str, Sequence[float]]
    scale: Decimal


_NAMES: Final = st.text(min_size=1)


@pytest.mark.parametrize(
    "registered",
    [
        pytest.param(MessageStrategies(whole={_Named: st.builds(_Named, name=_NAMES)}), id="whole"),
        pytest.param(MessageStrategies(fields={_Named: {"name": _NAMES}}), id="fields"),
    ],
)
@given(data=st.data())
def test_a_registered_strategy_draws_each_message_that_its_constructor_accepts(
    registered: MessageStrategies,
    data: st.DataObject,
) -> None:
    envelope = data.draw(values_of(_Envelope, registered))

    assert isinstance(envelope, _Envelope)
    assert all(named.name for named in envelope.every_named())


def test_a_field_that_the_message_lacks_stops_the_draw() -> None:
    misspelt = MessageStrategies(fields={_Named: {"nmae": _NAMES}})

    with pytest.raises(ValueError, match=r"names fields that .*_Named.* lacks: \['nmae'\]"):
        values_of(_Envelope, misspelt)


def test_the_messages_draw_from_the_table_of_tests_support() -> None:
    default = inspect.signature(values_of).parameters["registered"].default

    assert default is MESSAGE_STRATEGIES


def _invented_package(root: Path, files: Mapping[str, str]) -> Path:
    """Write an invented package under a test's folder and give the package's folder."""
    folder = root / "invented_worker"
    folder.mkdir()
    for name, source in {"__init__.py": "", **files}.items():
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(source, encoding="utf-8")
    return folder


def test_the_scan_names_imports_in_submodules_subpackages_functions_and_the_entry_point(
    tmp_path: Path,
) -> None:
    folder = _invented_package(
        tmp_path,
        {
            "jobs.py": "def run(path):\n    import sqlite3\n    return sqlite3.connect(path)\n",
            "__main__.py": "from duckdb import connect\n",
            "detect.py": "import json\n",
            "stages/__init__.py": "",
            "stages/train.py": "import peewee\n",
        },
    )

    assert database_imports([folder]) == [
        "__main__.py imports duckdb",
        "jobs.py imports sqlite3",
        "stages/train.py imports peewee",
    ]


def test_the_loading_names_a_library_that_a_submodule_brings_in(tmp_path: Path) -> None:
    _invented_package(tmp_path, {"jobs.py": "import invented_store\n"})
    (tmp_path / "invented_store.py").write_text("import sqlite3\n", encoding="utf-8")

    assert database_libraries_loaded("invented_worker", tmp_path) == {"sqlite3"}


def test_the_loading_skips_the_entry_point_and_names_nothing_in_a_clean_package(
    tmp_path: Path,
) -> None:
    _invented_package(
        tmp_path, {"__main__.py": "raise SystemExit(1)\n", "jobs.py": "import json\n"}
    )

    assert database_libraries_loaded("invented_worker", tmp_path) == set()


def test_the_worker_imports_no_database_code() -> None:
    spec = importlib.util.find_spec(WORKER_PACKAGE)
    if spec is None or spec.submodule_search_locations is None:
        pytest.skip(PENDING_WORKER)
    folders = [Path(folder) for folder in spec.submodule_search_locations]

    problems = database_imports(folders)
    loaded = database_libraries_loaded(WORKER_PACKAGE)

    assert problems == []
    assert loaded == set()


@given(number=values_of(float), path=values_of(Path))
def test_the_strategy_draws_finite_numbers_and_real_paths(number: object, path: object) -> None:
    assert isinstance(number, float)
    assert math.isfinite(number)
    assert isinstance(path, Path)
    assert path.parts
    assert not {".", ".."} & set(path.parts)


@given(measures=values_of(_Measures))
def test_numbers_inside_maps_and_sequences_are_finite_and_read_back_equal(
    measures: _Measures,
) -> None:
    numbers = [*measures.thresholds.values(), *chain.from_iterable(measures.limits.values())]

    assert all(math.isfinite(number) for number in numbers)
    assert measures.scale.is_finite()
    _round_trip(_Measures, measures)
