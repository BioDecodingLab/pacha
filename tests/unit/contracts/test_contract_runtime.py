"""Tests of the checks that every operation contract test shares.

The checks run here against an invented service and a fake world, so each test can make a check
pass or fail on purpose; the real services keep their skeleton bodies until their tasks.
"""

import contextlib
import hashlib
import importlib
import inspect
import sys
import typing
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

import pytest

from pacha.annotation.service import Annotation
from pacha.shared_kernel.errors import ContractError
from pacha.shared_kernel.identifiers import PersonId
from tests.contracts.operations import contract as runtime
from tests.contracts.operations.contract import (
    PENDING,
    Call,
    Clause,
    ClauseKind,
    Contract,
    ContractWorld,
    check_exception,
    check_postcondition,
    check_precondition,
    check_success,
    conforms,
    is_skeleton,
)


class OwlUnknownError(ContractError):
    """The invented owl is unknown."""


class YoungOwlUnknownError(OwlUnknownError):
    """A narrower exception, which the window would show with another text."""


class Aviary:
    """An invented service with one filled operation of each kind and one skeleton."""

    def __init__(
        self, owls: list[str], error: type[ContractError] | None = None, *, trace: bool = False
    ) -> None:
        """Keep the owls, the exception that ring_owl raises, and whether it adds the owl first."""
        self.owls = owls
        self.error = error
        self.trace = trace

    def ring_owl(self, owl: str) -> None:
        """Add an owl, or raise the exception the test chose, after adding it when told to."""
        if self.trace or self.error is None:
            self.owls.append(owl)
        if self.error is not None:
            raise self.error

    def tag_owl(self, owl: str) -> None:
        """Return a tag against the declared None, as a broken operation would."""
        return typing.cast("None", f"tag of {owl}")

    def count_owls(self) -> int:
        """Return how many owls the aviary holds."""
        return len(self.owls)

    def free_owl(self, owl: str) -> None:
        """Wait for its task."""
        raise NotImplementedError


class StandIn:
    """A stand-in that a faulty binding returns in place of the service."""

    def ring_owl(self, owl: str) -> None:
        """Raise the exception that the clause names, whatever the real operation does."""
        raise OwlUnknownError(owl)


# pylint: disable-next=abstract-method  # free_owl stays a skeleton, as in Aviary.
class LooseAviary(Aviary):
    """A subclass that replaces the operation, which a faulty binding returns."""

    def ring_owl(self, owl: str) -> None:
        """Raise the exception that the clause names, whatever the real operation does."""
        raise OwlUnknownError(owl)


@dataclass
class FakeWorld:
    """A world whose answers each test sets, which keeps one aviary."""

    aviary: Aviary = field(default_factory=lambda: Aviary(["barn owl"]))
    stand_in: object | None = None
    meets_all: bool = True
    holds_all: bool = True
    arranged: list[str] = field(default_factory=list)
    read: list[str] = field(default_factory=list)
    folders: list[Path] = field(default_factory=list)

    def arrange(self, clause: Clause) -> Call:
        """Remember the clause and return a call on the aviary, or on the stand-in if any."""
        self.arranged.append(clause.identifier)
        arguments = {} if clause.kind is ClauseKind.RESULT else {"owl": "snowy owl"}
        return Call(self.aviary if self.stand_in is None else self.stand_in, arguments)

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Remember what the check read, and answer as the test set."""
        self.read.append(f"{precondition.identifier} {call.arguments}")
        return self.meets_all

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Remember what the check read, and answer as the test set."""
        self.read.append(f"{clause.identifier} {call.arguments} {result}")
        return self.holds_all

    def snapshot(self) -> bytes:
        """Digest the aviary's owls."""
        return hashlib.sha256("|".join(self.aviary.owls).encode()).digest()


@pytest.fixture
def binding(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Look for bindings in an invented package of the test's folder, and forget it afterwards.

    Yields:
        The path of the invented binding of count_owls in the module annotation, not yet
        written.
    """
    package = "invented_bindings"
    folder = tmp_path / "bindings" / package / "annotation"
    folder.mkdir(parents=True)
    monkeypatch.syspath_prepend(tmp_path / "bindings")
    monkeypatch.setattr(runtime, "BINDINGS", package)
    monkeypatch.setattr(Aviary, "__module__", "pacha.annotation.service")
    yield folder / "count_owls.py"
    for name in [name for name in sys.modules if name.split(".")[0] == package]:
        del sys.modules[name]


def _contract(world: FakeWorld, operation: str = "ring_owl", *, query: bool = False) -> Contract:
    @contextlib.contextmanager
    def opener(folder: Path) -> Iterator[ContractWorld]:
        assert folder.is_dir()
        world.folders.append(folder)
        yield world

    clauses = (
        Clause.precondition("P1", "The owl has a name.", ocl="owl <> ''", param="owl"),
        Clause.exception("X1", OwlUnknownError, "The owl is unknown.", ocl="x"),
        Clause.postcondition("Q1", "The aviary holds the owl.", ocl="owls->includes(owl)"),
    )
    return Contract(Aviary, operation, query, clauses, opener=opener)


def test_a_skeleton_body_with_or_without_docstring_is_found_and_a_filled_one_is_not() -> None:
    def bare() -> None:
        raise NotImplementedError

    def half_built(owls: list[str]) -> None:
        owls.append("snowy owl")
        raise NotImplementedError

    def refusing() -> None:
        raise ValueError

    assert is_skeleton(Aviary.free_owl)
    assert is_skeleton(bare)
    assert not is_skeleton(Aviary.ring_owl)
    assert not is_skeleton(half_built)
    assert not is_skeleton(refusing)
    assert is_skeleton(Annotation.take_batch)


def test_a_check_of_a_skeleton_operation_reports_pending(tmp_path: Path) -> None:
    contract = _contract(FakeWorld(), "free_owl")

    with pytest.raises(pytest.skip.Exception, match=PENDING):
        check_success(contract, tmp_path)


def test_a_check_of_a_filled_operation_runs_instead_of_reporting_pending(tmp_path: Path) -> None:
    world = FakeWorld()

    # Skipped escapes pytest.raises and only marks a test skipped, so a filled operation that
    # reported pending would leave the suite green; the test turns that skip into a failure.
    try:
        check_success(_contract(world), tmp_path)
    except pytest.skip.Exception as skipped:
        pytest.fail(f"ring_owl has a body, yet its check reported {skipped}")

    assert world.arranged == ["S"]


def test_a_command_that_succeeds_with_its_declared_type_passes(tmp_path: Path) -> None:
    world = FakeWorld()

    check_success(_contract(world), tmp_path)

    assert world.aviary.owls == ["barn owl", "snowy owl"]


def test_a_query_that_changes_state_fails(tmp_path: Path) -> None:
    world = FakeWorld()

    with pytest.raises(AssertionError, match="changed state"):
        check_success(_contract(world, query=True), tmp_path)


def test_a_precondition_is_read_in_every_arranged_state_and_fails_where_it_breaks(
    tmp_path: Path,
) -> None:
    world = FakeWorld()
    contract = _contract(world)

    check_precondition(contract, contract.clauses[0], tmp_path)
    world.meets_all = False

    assert world.arranged == ["S", "X1", "Q1"]
    # Each state opens in a folder of its own, so two arranged worlds never share a SQLite file
    # (D-1119).
    assert len(set(world.folders)) == len(world.folders) == 3
    with pytest.raises(AssertionError, match="P1 does not hold"):
        check_precondition(contract, contract.clauses[0], tmp_path / "again")


def test_an_exception_passes_only_as_its_own_class_and_without_a_change(tmp_path: Path) -> None:
    world = FakeWorld()
    contract = _contract(world)
    clause = contract.clauses[1]
    world.aviary.error = OwlUnknownError

    check_exception(contract, clause, tmp_path / "own")
    world.aviary.error = YoungOwlUnknownError

    with pytest.raises(AssertionError, match="YoungOwlUnknownError was raised"):
        check_exception(contract, clause, tmp_path / "narrower")


def test_a_refusal_that_changes_state_fails(tmp_path: Path) -> None:
    world = FakeWorld(Aviary(["barn owl"], OwlUnknownError, trace=True))
    contract = _contract(world)

    with pytest.raises(AssertionError, match="the refused ring_owl changed state"):
        check_exception(contract, contract.clauses[1], tmp_path)


@pytest.mark.parametrize(
    "make_stand_in", [StandIn, lambda: LooseAviary(["barn owl"])], ids=["stand-in", "subclass"]
)
def test_a_call_on_another_service_fails_even_when_it_raises_the_named_exception(
    make_stand_in: Callable[[], object], tmp_path: Path
) -> None:
    world = FakeWorld(stand_in=make_stand_in())
    contract = _contract(world)

    with pytest.raises(pytest.fail.Exception, match="not on Aviary itself"):
        check_exception(contract, contract.clauses[1], tmp_path)


def test_a_service_whose_instance_replaces_the_operation_still_runs_its_class_operation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    patched = Aviary(["barn owl"])
    monkeypatch.setattr(patched, "ring_owl", StandIn().ring_owl)
    contract = _contract(FakeWorld(stand_in=patched))

    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        check_exception(contract, contract.clauses[1], tmp_path)


def test_a_command_that_returns_a_value_against_its_declared_none_fails(tmp_path: Path) -> None:
    contract = _contract(FakeWorld(), "tag_owl")

    with pytest.raises(AssertionError, match="tag_owl returned 'tag of snowy owl'"):
        check_success(contract, tmp_path)


def test_an_exception_that_never_fires_fails(tmp_path: Path) -> None:
    contract = _contract(FakeWorld())

    with pytest.raises(pytest.fail.Exception, match="DID NOT RAISE"):
        check_exception(contract, contract.clauses[1], tmp_path)


def test_a_postcondition_that_the_binding_reads_as_false_fails(tmp_path: Path) -> None:
    world = FakeWorld(holds_all=False)
    contract = _contract(world)

    with pytest.raises(AssertionError, match="Q1 does not hold after ring_owl"):
        check_postcondition(contract, contract.clauses[2], tmp_path)


def test_a_filled_operation_without_its_binding_fails_and_names_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Aviary, "__module__", "pacha.annotation.service")
    contract = Contract(Aviary, "count_owls", query=True, clauses=())

    with pytest.raises(pytest.fail.Exception, match="tests/contract_bindings/annotation/count"):
        check_success(contract, tmp_path)


def test_a_binding_without_open_world_fails_and_names_the_function(
    binding: Path, tmp_path: Path
) -> None:
    binding.write_text('"""An invented binding that lacks its opener."""\n', encoding="utf-8")
    contract = Contract(Aviary, "count_owls", query=True, clauses=())

    with pytest.raises(pytest.fail.Exception, match="has no function open_world"):
        check_success(contract, tmp_path / "world")


def test_a_binding_that_imports_a_missing_module_raises_as_it_is(
    binding: Path, tmp_path: Path
) -> None:
    binding.write_text("import invented_module_nobody_wrote\n", encoding="utf-8")
    contract = Contract(Aviary, "count_owls", query=True, clauses=())

    with pytest.raises(ModuleNotFoundError, match="invented_module_nobody_wrote"):
        check_success(contract, tmp_path / "world")


def test_the_test_class_inherits_nothing_and_holds_the_tests_of_the_present_kinds() -> None:
    tests = _contract(FakeWorld()).tests()

    assert tests.__bases__ == (object,)
    assert "test_each_exception_fires_when_its_condition_holds" in vars(tests)
    assert "test_the_result_follows_its_definition" not in vars(tests)


def test_an_exception_clause_needs_its_class_and_no_other_clause_takes_one() -> None:
    with pytest.raises(ValueError, match="only an exception clause"):
        Clause("X1", ClauseKind.EXCEPTION, "The owl is unknown.")
    with pytest.raises(ValueError, match="only an exception clause"):
        Clause("Q1", ClauseKind.POSTCONDITION, "The owl is ringed.", error=OwlUnknownError)


@pytest.mark.parametrize(
    ("value", "hint", "expected"),
    [
        (None, None, True),
        (PersonId(UUID(int=1)), PersonId, True),
        ("a name", PersonId, False),
        ((1, 2), tuple[int, ...], True),
        ((1, "two"), tuple[int, str], True),
        ((1,), tuple[int, str], False),
        ([1], tuple[int, ...], False),
        ([1], list[int], True),
        (["a"], list[int], False),
        ({"a"}, set[int], False),
        (frozenset({1}), frozenset[int], True),
        ({"a": 1}, dict[str, int], True),
        ({"a": "b"}, dict[str, int], False),
        (None, int | None, True),
        ("a", typing.Literal["a", "b"], True),
        ("c", typing.Literal["a", "b"], False),
        (3, typing.Any, True),
    ],
)
def test_a_value_conforms_to_its_return_annotation(
    value: object, hint: object, *, expected: bool
) -> None:
    assert conforms(value, hint) is expected


def test_every_return_annotation_of_every_service_is_readable() -> None:
    services = ["annotation", "synchronisation", "models", "field_register", "media"]
    services += ["publication", "desktop_shell"]
    for package in services:
        module = importlib.import_module(f"pacha.{package}.service")
        for service in vars(module).values():
            if not inspect.isclass(service) or service.__module__ != module.__name__:
                continue
            for name, method in vars(service).items():
                if inspect.isfunction(method) and not name.startswith("_"):
                    conforms(object(), typing.get_type_hints(method)["return"])


def test_an_annotation_that_the_check_cannot_read_raises() -> None:
    with pytest.raises(TypeError, match="no return annotation"):
        conforms(1, Callable[[int], int])
