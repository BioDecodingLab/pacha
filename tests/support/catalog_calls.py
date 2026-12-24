"""The calls of every catalog operation over a real core, which the tests of the local API share.

Each call carries the smallest body that the operation's strict input model accepts, built from
its JSON schema, so the call passes the boundary's check and reaches the enforcement point. The
actor's parameter names the caller; every other identifier names nothing in the core's files.
The test of threat LA-6 sends each call as every caller, and the test of the table of statuses
sends the calls that the role matrix admits (D-190).

Every person and key here is invented (D-1082, C32 of D-1070).
"""

import dataclasses
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final, cast
from uuid import UUID

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import Calls, create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import BEFORE_SYNCHRONISATION, Core, CoreThread
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.operations import Operation, OperationInput, catalog_operations
from pacha.shared_kernel.enumerations import Role, RoleGrantState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.services import TrustedClock
from tests.support.disclosure import SMALLEST_BY_RULE
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring
from tools.role_matrix.expected import EXPECTED_FILE, read_expected

if TYPE_CHECKING:
    from fastapi import FastAPI

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
EXPECTED: Final = read_expected(Path(__file__).parents[2] / EXPECTED_FILE)
OPERATIONS: Final = catalog_operations()
NOTHING: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071aa"
"""The identifier of every input other than the actor: it names nothing in the core's files."""
# The JSON schema's formats of texts, each with a value that strict JSON mode accepts.
_FORMATTED_TEXTS: Final[Mapping[str, str]] = {
    "uuid": NOTHING,
    "date": "2026-01-01",
    "date-time": "2026-01-01T00:00:00Z",
    "duration": "PT1S",
    "time": "00:00:00",
}


@dataclass(frozen=True, slots=True)
class Caller:
    """An invented person who calls the local API.

    Attributes:
        name: The test's name of the caller, such as ``coordinator`` or ``no_role``.
        person: Her identifier.
        role: The one role she holds in force, or None when she holds none.
    """

    name: str
    person: PersonId
    role: Role | None


CALLERS: Final = (
    *(
        Caller(
            role.name.lower(), PersonId(UUID(f"0190f2a4-7c3e-7d1a-9b2c-3d4e5f60710{index}")), role
        )
        for index, role in enumerate(Role)
    ),
    Caller("no_role", PersonId(UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071ff")), None),
)
"""One person of each role, and one whose grants are no longer in force."""


@dataclass(frozen=True, slots=True)
class Api:
    """The local API over a real core, with the data folder that the core keeps its files in.

    Attributes:
        client: The client of the local API.
        folder: The data folder.
    """

    client: TestClient
    folder: Path


def _arrange_grants(files: ModuleFiles) -> None:
    grants = [
        grant_row(caller.person, caller.role) for caller in CALLERS if caller.role is not None
    ]
    # The person without a role in force held two grants that ended: one withdrawn, one expired.
    (no_role,) = (caller.person for caller in CALLERS if caller.role is None)
    ended = (
        (Role.COORDINATOR, RoleGrantState.WITHDRAWN),
        (Role.EXPERT, RoleGrantState.EXPIRED),
    )
    grants += [grant_row(no_role, role, state) for role, state in ended]
    files.arrange(Module.SYNCHRONISATION, "role_grant", *grants)


@contextmanager
def opened_api(folder: Path, clock: TrustedClock) -> Iterator[Api]:
    """Open the local API over a real core whose people view holds the callers' grants.

    The core has the empty key of a computer outside any organisation. No call can change a
    caller's grants: only Synchronisation's handler writes them, from a record, and no act makes
    a record with that key (D-580). Every identifier other than the actor names nothing.

    Args:
        folder: An empty data folder, which the test owns.
        clock: The core's trusted clock. The empty clock of ``BEFORE_SYNCHRONISATION`` refuses
            every act that dates something, as on a computer before its sign-in. A fake clock
            stands still at its start, so the expired grant stays expired (D-371).

    Yields:
        The local API, whose client answers a fault of a module with Starlette's 500.
    """
    _arrange_grants(ModuleFiles(folder))
    feed = ChangeFeed()
    ports = dataclasses.replace(BEFORE_SYNCHRONISATION, clock=clock)
    # The core reads this computer's secure store, which no test may touch; the store is made
    # once, when the core opens, so the stand-in needs to replace keyring's only then (C12 of
    # D-1066).
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(keyring, "get_keyring", InMemoryKeyring)
        core = CoreThread(lambda: Core.open(folder, ports, feed))
    # An admitted act with an input that names nothing may fail inside its module, which
    # answers 500; the tests read that answer instead of the module's exception.
    with (
        core,
        TestClient(
            create_app(LaunchKey(THE_KEY), core, feed), raise_server_exceptions=False
        ) as client,
    ):
        yield Api(client, folder)


def _value_of(schema: Mapping[str, object], definitions: Mapping[str, object]) -> object:
    # The smallest value of each kind: no optional value, no item, the first choice.
    if "$ref" in schema:
        name = str(schema["$ref"]).rsplit("/", 1)[1]
        if name in SMALLEST_BY_RULE:
            return dict(SMALLEST_BY_RULE[name])
        return _value_of(_mapping(definitions[name]), definitions)
    if "const" in schema or "enum" in schema:
        return schema["const"] if "const" in schema else _items(schema["enum"])[0]
    if "anyOf" in schema:
        choices = [_mapping(choice) for choice in _items(schema["anyOf"])]
        return None if {"type": "null"} in choices else _value_of(choices[0], definitions)
    return _VALUE_OF_TYPE[str(schema["type"])](schema, definitions)


def _object_of(schema: Mapping[str, object], definitions: Mapping[str, object]) -> object:
    properties = _mapping(schema.get("properties", {}))
    required = _items(schema.get("required", []))
    return {str(name): _value_of(_mapping(properties[str(name)]), definitions) for name in required}


def _text_of(schema: Mapping[str, object], _definitions: Mapping[str, object]) -> object:
    # A plain text may be read as a path, which the test's working folder holds.
    return _FORMATTED_TEXTS.get(str(schema.get("format")), "x")


def _mapping(value: object) -> Mapping[str, object]:
    assert isinstance(value, dict)
    return value


def _items(value: object) -> list[object]:
    assert isinstance(value, list)
    return value


_VALUE_OF_TYPE: Final[
    Mapping[str, Callable[[Mapping[str, object], Mapping[str, object]], object]]
] = {
    "object": _object_of,
    "string": _text_of,
    "integer": lambda _schema, _definitions: 0,
    "number": lambda _schema, _definitions: 0.0,
    "boolean": lambda _schema, _definitions: False,
    "array": lambda _schema, _definitions: [],
    "null": lambda _schema, _definitions: None,
}


def body_of(operation: Operation, caller: Caller) -> dict[str, object]:
    """Build the smallest body that the operation's strict input model accepts.

    Args:
        operation: The operation to call.
        caller: The person whose identifier fills the actor's parameter.

    Returns:
        The body, in which every identifier other than the actor names nothing.
    """
    schema = operation.inputs.model_json_schema()
    body = _value_of(schema, _mapping(schema.get("$defs", {})))
    assert isinstance(body, dict)
    if operation.actor is not None:
        body[operation.actor] = str(caller.person)
    return body


def cases(*, admitted: bool) -> list[object]:
    """List each pair of an operation and a caller, as pytest's parameters.

    Args:
        admitted: True for the callers whom the operation's row of the expected matrix admits,
            False for the others.

    Returns:
        One parameter per pair, named such as ``import_card-coordinator``.
    """
    return [
        pytest.param(operation, caller, id=f"{operation.name}-{caller.name}")
        for operation in OPERATIONS
        if operation.name in EXPECTED
        for caller in CALLERS
        if EXPECTED[operation.name].callers.admits(caller.role) is admitted
    ]


def caller_of(role: Role) -> Caller:
    """Give the invented caller who holds the role."""
    return next(caller for caller in CALLERS if caller.role is role)


class SpyingCalls:
    """Runs each call on the core with the operation's method behind a spy (C12 of D-1066).

    The local API shares its routes between the applications of a process, so the spy wraps the
    method where the route hands each call to the core, and the core's enforcement point still
    decides whether the method runs.

    Attributes:
        ran: The name of each operation whose method ran.
    """

    def __init__(self, calls: Calls) -> None:
        """Pass each call on to the core's calls."""
        self._calls = calls
        self.ran: list[str] = []

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Run the call with a method that notes its run first."""
        method = operation.method

        def spy(*arguments: object, **named: object) -> object:
            self.ran.append(operation.name)
            return method(*arguments, **named)

        return await self._calls.run(dataclasses.replace(operation, method=spy), checked)


def spied(api: Api) -> SpyingCalls:
    """Put a spy between the local API's routes and its core, and give the spy."""
    state = cast("FastAPI", api.client.app).state
    spying = SpyingCalls(state.calls)
    state.calls = spying
    return spying


def post_as(api: Api, operation: Operation, role: Role, changes: object) -> tuple[int, str]:
    """Call one operation as the caller of the role, and give the answer.

    Args:
        api: The opened local API.
        operation: The operation to call.
        role: The role of the caller.
        changes: The changes that the call carries; None keeps the body that ``body_of`` gives.

    Returns:
        The status code and the text of the answer.
    """
    body = body_of(operation, caller_of(role))
    if changes is not None:
        body["changes"] = changes
    path = f"/{operation.module.value}/{operation.name}"
    response = api.client.post(path, json=body, headers=HEADERS)
    return response.status_code, response.text
