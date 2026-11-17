"""The checks that every operation contract test shares, and the clauses they check.

Each file under tests/contracts/operations/ holds one operation's design contract as data: the
names that its clauses use, each with its definition, and the clauses. One line turns that data
into the operation's tests, which check the following rules of the contract:

1. The call succeeds and returns the type that its signature declares; a query changes no state.
2. Each precondition holds in every state that the tests arrange, so no test calls the operation
   outside its contract.
3. Each exception fires when its condition holds, and the refused call changes no state.
4. Each postcondition holds after the call succeeds, under its guard where it has one.
5. A query's result follows the contract's definition.

A test reports pending while its operation keeps the skeleton body, so the suite starts green
before any code; once a task fills the body, every check runs (D-1114, D-1119). The tests build
each state and read each clause through the operation's contract binding,
tests/contract_bindings/<package>/<operation>.py, which the coder of the operation writes; one
file per operation lets the coders of one module work at once without touching the same file.
The bindings live outside the protected folder, while the clauses, the expected exception
classes and the rules above stay here, out of the coder's reach (D-1047). A binding only
arranges and reads: the tests call the operation themselves, on the service class that the
contract names.
"""

import ast
import contextlib
import enum
import importlib
import inspect
import textwrap
import types
import typing
from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Protocol, Self

import pytest

from pacha.shared_kernel.errors import ContractError

PENDING: Final = "pending:"
"""The start of the reason of a pending test, which tests/conftest.py reports as pending."""

BINDINGS: Final = "tests.contract_bindings"
"""The package that holds one contract binding per operation, in one package per module."""


class ClauseKind(enum.StrEnum):
    """The kinds of clause of a design contract that a test checks."""

    SUCCESS = "success"
    PRECONDITION = "precondition"
    EXCEPTION = "exception"
    POSTCONDITION = "postcondition"
    RESULT = "result"


@dataclass(frozen=True)
class Clause:
    """One clause of an operation's design contract, as its test checks it.

    Attributes:
        identifier: The clause's code in the contract, such as P1, X2 or Q3; R for a query's
            result and S for the plain successful call.
        kind: What the clause states.
        text: The clause in words, with its use-case steps and decisions.
        ocl: The clause in the contract's formal notation, which the binding reads.
        error: The exception class that an exception clause names; None for every other kind.
        guard: The condition under which a postcondition holds; None when it always holds.
        param: The argument that a precondition is about; None for a precondition on the state.
    """

    identifier: str
    kind: ClauseKind
    text: str
    ocl: str = ""
    error: type[ContractError] | None = None
    guard: str | None = None
    param: str | None = None

    def __post_init__(self) -> None:
        """Refuse an exception clause without its class, and a class on any other clause.

        Raises:
            ValueError: The clause breaks that rule.
        """
        if (self.kind is ClauseKind.EXCEPTION) != (self.error is not None):
            message = f"{self.identifier}: only an exception clause names an exception class"
            raise ValueError(message)

    @classmethod
    def precondition(cls, identifier: str, text: str, *, ocl: str, param: str | None) -> Self:
        """Create a precondition, which the caller makes true before the call.

        Args:
            identifier: The precondition's code, such as P1.
            text: The precondition in words.
            ocl: The precondition in the contract's formal notation.
            param: The argument it is about, or None for a condition on the state.

        Returns:
            The clause.
        """
        return cls(identifier, ClauseKind.PRECONDITION, text, ocl, param=param)

    @classmethod
    def exception(cls, identifier: str, error: type[ContractError], text: str, *, ocl: str) -> Self:
        """Create an exception, which the operation raises when its condition holds.

        Args:
            identifier: The exception's code, such as X1.
            error: The exception class that the contract names.
            text: The condition in words.
            ocl: The condition in the contract's formal notation.

        Returns:
            The clause.
        """
        return cls(identifier, ClauseKind.EXCEPTION, text, ocl, error=error)

    @classmethod
    def postcondition(
        cls, identifier: str, text: str, *, ocl: str, guard: str | None = None
    ) -> Self:
        """Create a postcondition, which holds after the call succeeds.

        Args:
            identifier: The postcondition's code, such as Q1.
            text: The postcondition in words, with its guard.
            ocl: The postcondition in the contract's formal notation.
            guard: The condition under which it holds, or None when it always holds.

        Returns:
            The clause.
        """
        return cls(identifier, ClauseKind.POSTCONDITION, text, ocl, guard=guard)

    @classmethod
    def result(cls, text: str, *, ocl: str) -> Self:
        """Create the definition of a query's result.

        Args:
            text: The fields of the result in words.
            ocl: The result's body in the contract's formal notation.

        Returns:
            The clause, coded R.
        """
        return cls("R", ClauseKind.RESULT, text, ocl)

    @property
    def label(self) -> str:
        """The clause's name in a test's identifier, such as X1-HolderMayNotTake."""
        return self.identifier if self.error is None else f"{self.identifier}-{self.error.__name__}"


SUCCESS: Final = Clause(
    "S", ClauseKind.SUCCESS, "Every precondition holds, and no exception's condition holds."
)
"""The state of a plain successful call, which the contract implies without a code of its own."""


@dataclass(frozen=True)
class Definition:
    """A name that the clauses of one contract use, with what it stands for.

    The design defines such a name once per contract, so a clause can write ``a_batch.onOffer``
    where the definition says that a_batch is ``batches[batch]`` in Annotation's own store.

    Attributes:
        name: The name as the clauses write it, such as a_batch.
        ocl: What the name stands for, in the contract's formal notation.
        reads: Where the data lives, as the design says: «own store» is the module's own file,
            and «BC2 view» the read-only views of Synchronisation and membership (D-1057).
    """

    name: str
    ocl: str
    reads: str


@dataclass(frozen=True)
class Call:
    """A call that a binding arranged: the service wired to its world, and the arguments.

    Attributes:
        service: The module's service, wired to the world's own store and fakes; an instance of
            the contract's service class itself, never of a subclass or a stand-in.
        arguments: The operation's arguments by name.
    """

    service: object
    arguments: Mapping[str, object]


class ContractWorld(Protocol):
    """One fresh state of a module, with its store and its fakes in a folder of its own."""

    def arrange(self, clause: Clause) -> Call:
        """Build a state in which the clause applies, and return the call to make.

        For an exception clause, every precondition holds and the exception's condition holds.
        For a postcondition with a guard, every precondition and the guard hold, and no
        exception's condition holds. For every other clause, the call is a plain success.

        Args:
            clause: The clause to arrange.

        Returns:
            The service wired to this world and the arguments of the call; the test makes it.
        """

    def meets(self, precondition: Clause, call: Call) -> bool:
        """Tell whether a precondition holds before the call.

        Args:
            precondition: The precondition to read.
            call: The arranged call, not yet made.

        Returns:
            True when the precondition holds in the arranged state.
        """

    def holds(self, clause: Clause, call: Call, result: object) -> bool:
        """Tell whether a postcondition or a query's result holds after the call.

        Args:
            clause: The postcondition or result to read.
            call: The call that was made.
            result: What the call returned.

        Returns:
            True when the clause holds after the call.
        """

    def snapshot(self) -> bytes:
        """Return a digest of the module's own store and of everything the world's fakes kept."""


WorldOpener = Callable[[Path], AbstractContextManager[ContractWorld]]
"""A binding's open_world: it opens a fresh world in the folder it receives and closes it."""


def conforms(value: object, hint: object) -> bool:
    """Tell whether a value has the type that a signature declares.

    Args:
        value: The value an operation returned.
        hint: The return annotation, resolved by typing.get_type_hints.

    Returns:
        Whether the value has that type.

    Raises:
        TypeError: The annotation has a form that this check does not read.
    """
    if hint is typing.Any:
        return True
    if hint is None or hint is types.NoneType:
        return value is None
    if isinstance(hint, typing.NewType):
        return conforms(value, hint.__supertype__)
    origin = typing.get_origin(hint)
    if origin is None and isinstance(hint, type):
        return isinstance(value, hint)
    return _conforms_generic(value, hint, origin, typing.get_args(hint))


def _conforms_generic(
    value: object, hint: object, origin: object, arguments: tuple[object, ...]
) -> bool:
    """Tell whether a value has a union, literal, tuple, collection or mapping type."""
    if origin is typing.Union or origin is types.UnionType:
        return any(conforms(value, argument) for argument in arguments)
    if origin is typing.Literal:
        return value in arguments
    if origin is tuple:
        return _conforms_tuple(value, arguments)
    if origin in {list, set, frozenset}:
        assert isinstance(origin, type)  # The set above holds only classes.
        return isinstance(value, origin) and all(conforms(item, arguments[0]) for item in value)
    if origin is dict:
        return isinstance(value, dict) and all(
            conforms(key, arguments[0]) and conforms(item, arguments[1])
            for key, item in value.items()
        )
    message = f"the contract tests read no return annotation of the form {hint!r}"
    raise TypeError(message)


def _conforms_tuple(value: object, arguments: tuple[object, ...]) -> bool:
    """Tell whether a value is a tuple of the declared items, of any length or of fixed length."""
    if not isinstance(value, tuple):
        return False
    # A tuple of any length, tuple[X, ...], has two arguments, the second an Ellipsis.
    if len(arguments) == 2 and arguments[1] is Ellipsis:
        return all(conforms(item, arguments[0]) for item in value)
    return len(value) == len(arguments) and all(
        conforms(item, argument) for item, argument in zip(value, arguments, strict=True)
    )


def is_skeleton(function: Callable[..., object]) -> bool:
    """Tell whether a function keeps the generated body, a docstring and a NotImplementedError.

    Args:
        function: The service method of an operation.

    Returns:
        Whether its body still raises NotImplementedError and does nothing else.
    """
    tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
    definition = tree.body[0]
    assert isinstance(definition, ast.FunctionDef)  # getsource returns the function's own text.
    body = definition.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    if len(body) != 1 or not isinstance(body[0], ast.Raise):
        return False
    raised = body[0].exc
    if isinstance(raised, ast.Call):
        raised = raised.func
    return isinstance(raised, ast.Name) and raised.id == "NotImplementedError"


@dataclass(frozen=True)
class Contract:
    """One operation's design contract, as data that its tests check.

    Attributes:
        service: The module's service class, which holds the operation as a public method.
        operation: The operation's name in the catalog.
        query: Whether the operation is a query, which only reads.
        clauses: The contract's preconditions, exceptions, postconditions and result.
        definitions: The names that the clauses use, each with what it stands for.
        opener: The function that opens a world; None takes the operation's contract binding.
    """

    service: type
    operation: str
    query: bool
    clauses: tuple[Clause, ...]
    definitions: tuple[Definition, ...] = ()
    opener: WorldOpener | None = field(default=None, compare=False)

    def of_kind(self, kind: ClauseKind) -> tuple[Clause, ...]:
        """Return the clauses of one kind, in the contract's order.

        Args:
            kind: The kind wanted.

        Returns:
            Those clauses.
        """
        return tuple(clause for clause in self.clauses if clause.kind is kind)

    @property
    def arranged(self) -> tuple[Clause, ...]:
        """Every clause whose test arranges a state, the plain success first."""
        return (SUCCESS, *(c for c in self.clauses if c.kind is not ClauseKind.PRECONDITION))

    @property
    def method(self) -> Callable[..., object]:
        """The service method that carries out the operation."""
        found = vars(self.service).get(self.operation)
        assert inspect.isfunction(found), f"{self.service.__name__} has no {self.operation}"
        return typing.cast("Callable[..., object]", found)

    def run(self, call: Call) -> object:
        """Make an arranged call through the function that is_skeleton read.

        The binding returns the service, and the test calls the operation itself. A binding
        that returned a stand-in, a subclass or an instance with the operation replaced could
        otherwise raise the expected exception in place of the operation under test.

        Args:
            call: The service and the arguments that the binding arranged.

        Returns:
            What the operation returns.

        Raises:
            pytest.fail.Exception: The service is not an instance of the contract's own class.
        """
        # pylint: disable-next=unidiomatic-typecheck  # isinstance would admit a subclass.
        if type(call.service) is not self.service:
            pytest.fail(
                f"the binding of {self.operation} arranged its call on "
                f"{type(call.service).__name__}, not on {self.service.__name__} itself"
            )
        return self.method(call.service, **call.arguments)

    def tests(self) -> type:
        """Build the test class of this contract, with one test per clause.

        The class takes a test method only for each kind of clause that the contract holds,
        from the table _TEST_OF, and inherits nothing.

        Returns:
            A class whose name starts with Test, so that pytest collects it.
        """
        namespace: dict[str, object] = {
            "__doc__": f"The contract tests of {self.operation}.",
            "contract": self,
            "pytest_generate_tests": _parametrise,
            "test_the_call_succeeds": _test_the_call_succeeds,
        }
        for kind, (name, test) in _TEST_OF.items():
            if self.of_kind(kind):
                namespace[name] = test
        return type("TestContract", (), namespace)


def _package_of(service: type) -> str:
    """Return the name of the core's module that a service belongs to, such as annotation."""
    parts = service.__module__.split(".")
    assert parts[0] == "pacha", f"{service.__name__} is no service of the core"
    return parts[1]


def _opener(contract: Contract) -> WorldOpener:
    """Find the function that opens a world for the contract's operation.

    Raises:
        pytest.fail.Exception: The operation has no contract binding, or it lacks open_world.
    """
    if contract.opener is not None:
        return contract.opener
    package = _package_of(contract.service)
    name = f"{BINDINGS}.{package}.{contract.operation}"
    path = f"tests/contract_bindings/{package}/{contract.operation}.py"
    try:
        binding = importlib.import_module(name)
    except ModuleNotFoundError as missing:
        # Only a missing binding, or a missing package above it, means «write it»; a binding
        # that imports a missing module is a fault of the binding, which the test shows as it is.
        if missing.name is None or not f"{name}.".startswith(f"{missing.name}."):
            raise
        pytest.fail(f"{contract.operation} has a body but no contract binding: write {path}")
    opener = getattr(binding, "open_world", None)
    if not callable(opener):
        pytest.fail(f"{path} has no function open_world(folder)")
    return typing.cast("WorldOpener", opener)


@contextlib.contextmanager
def _world(contract: Contract, folder: Path) -> Iterator[ContractWorld]:
    """Open a fresh world in a folder of its own, or report pending for a skeleton body.

    Raises:
        pytest.skip.Exception: The operation keeps its skeleton body.
    """
    if is_skeleton(contract.method):
        pytest.skip(f"{PENDING} {contract.operation} keeps its skeleton body")
    folder.mkdir(parents=True, exist_ok=True)
    with _opener(contract)(folder) as world:
        yield world


def check_success(contract: Contract, folder: Path) -> None:
    """Check that a plain call succeeds, returns its declared type and, for a query, reads only.

    Args:
        contract: The operation's contract.
        folder: A folder of the test's own.
    """
    with _world(contract, folder) as world:
        returns = typing.get_type_hints(contract.method)["return"]
        call = world.arrange(SUCCESS)
        before = world.snapshot()
        result = contract.run(call)
        assert conforms(result, returns), f"{contract.operation} returned {result!r}"
        if contract.query:
            assert world.snapshot() == before, f"the query {contract.operation} changed state"


def check_precondition(contract: Contract, precondition: Clause, folder: Path) -> None:
    """Check that a precondition holds in every state that the contract's tests arrange.

    A contract test that broke a precondition would test nothing that the contract promises,
    since the caller owns a precondition (Object-Oriented Analysis and Design for Information
    Systems, §12.2).

    Args:
        contract: The operation's contract.
        precondition: The precondition to check.
        folder: A folder of the test's own.
    """
    for clause in contract.arranged:
        with _world(contract, folder / clause.identifier) as world:
            call = world.arrange(clause)
            assert world.meets(precondition, call), (
                f"{precondition.identifier} does not hold where {clause.identifier} is arranged"
            )


def check_exception(contract: Contract, clause: Clause, folder: Path) -> None:
    """Check that an exception fires when its condition holds and that the refusal changes nothing.

    Args:
        contract: The operation's contract.
        clause: The exception to check.
        folder: A folder of the test's own.
    """
    assert clause.error is not None  # An exception clause always names its class.
    with _world(contract, folder) as world:
        call = world.arrange(clause)
        before = world.snapshot()
        with pytest.raises(clause.error) as raised:
            contract.run(call)
        # The local API sends the exception's own name to the window, so a subclass of the
        # named class would show another text there.
        assert raised.type is clause.error, f"{raised.type.__name__} was raised"
        assert world.snapshot() == before, f"the refused {contract.operation} changed state"


def check_postcondition(contract: Contract, clause: Clause, folder: Path) -> None:
    """Check that a postcondition, or a query's result, holds after the call succeeds.

    Args:
        contract: The operation's contract.
        clause: The postcondition or result to check.
        folder: A folder of the test's own.
    """
    with _world(contract, folder) as world:
        call = world.arrange(clause)
        result = contract.run(call)
        assert world.holds(clause, call, result), (
            f"{clause.identifier} does not hold after {contract.operation}"
        )


class _ContractClass(Protocol):
    """The test class that Contract.tests builds, as its test methods read it."""

    contract: Contract


# The test methods below become methods of each class that Contract.tests builds, so each takes
# the class's instance first. Their names start with «_», so that a module that imports them
# never collects them as tests of its own; the table _TEST_OF gives each its name in the class.


def _test_the_call_succeeds(self: _ContractClass, tmp_path: Path) -> None:
    """A plain call returns its declared type, and a query leaves the state as it was."""
    check_success(self.contract, tmp_path)


def _test_each_precondition(self: _ContractClass, clause: Clause, tmp_path: Path) -> None:
    """No other test of the contract calls the operation where this precondition fails."""
    check_precondition(self.contract, clause, tmp_path)


def _test_each_exception(self: _ContractClass, clause: Clause, tmp_path: Path) -> None:
    """The named class, and no other, is raised, and the refused call changes nothing."""
    check_exception(self.contract, clause, tmp_path)


def _test_each_postcondition(self: _ContractClass, clause: Clause, tmp_path: Path) -> None:
    """The binding reads the postcondition as true after the call, under its guard."""
    check_postcondition(self.contract, clause, tmp_path)


def _test_the_result(self: _ContractClass, clause: Clause, tmp_path: Path) -> None:
    """The binding reads each field of the query's result as the contract defines it."""
    check_postcondition(self.contract, clause, tmp_path)


def _parametrise(self: _ContractClass, metafunc: pytest.Metafunc) -> None:
    """Run each test of a kind of clause once for each clause of that kind.

    Args:
        self: The test class's instance, which holds the contract.
        metafunc: pytest's description of the test method to parametrise.
    """
    kinds = {name: kind for kind, (name, _) in _TEST_OF.items()}
    kind = kinds.get(metafunc.definition.originalname)
    if kind is not None:
        clauses = self.contract.of_kind(kind)
        metafunc.parametrize("clause", clauses, ids=[clause.label for clause in clauses])


_TEST_OF: Final[Mapping[ClauseKind, tuple[str, Callable[..., None]]]] = {
    ClauseKind.PRECONDITION: (
        "test_each_precondition_holds_where_the_tests_call",
        _test_each_precondition,
    ),
    ClauseKind.EXCEPTION: (
        "test_each_exception_fires_when_its_condition_holds",
        _test_each_exception,
    ),
    ClauseKind.POSTCONDITION: (
        "test_each_postcondition_holds_after_success",
        _test_each_postcondition,
    ),
    ClauseKind.RESULT: ("test_the_result_follows_its_definition", _test_the_result),
}
"""The name and the test function of each kind of clause in a contract's test class."""
