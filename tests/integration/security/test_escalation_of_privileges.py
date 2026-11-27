"""Threat LA-6: no caller of the local API makes an act that her roles do not grant (QA-5).

The test calls every address of the catalog over a real core, as a person of each of the five
roles and as a person who holds no role in force. The expected matrix, which
``python -m tools.role_matrix`` writes from the contracts and the use cases, says who may make each
act. A caller outside the row meets the enforcement point's refusal, which the refusal log keeps
with actor, action and time; a caller inside it never does, whether the operation has its body or
still answers 501 (D-190).

Each request carries the smallest body that the operation's strict input model accepts, built
from its JSON schema, so every request passes the boundary's check and reaches the enforcement
point. The actor's parameter names the caller; every other identifier names nothing.
"""

import dataclasses
import json
import logging
import time
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from uuid import UUID

import keyring
import pytest
from fastapi.testclient import TestClient

from pacha.local_api.app import ROLE_REFUSAL_STATUS, create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import BEFORE_SYNCHRONISATION, Core, CoreThread
from pacha.local_api.enforcement import REFUSALS
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.operations import Operation, catalog_operations
from pacha.shared_kernel.enumerations import Role, RoleGrantState
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from tests.support.clock import FakeClock
from tests.support.module_files import ModuleFiles
from tests.support.role_grants import grant_row
from tests.support.synchronisation import InMemoryKeyring
from tools.role_matrix.expected import EXPECTED_FILE, read_expected

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
EXPECTED: Final = read_expected(Path(__file__).parents[3] / EXPECTED_FILE)
OPERATIONS: Final = catalog_operations()
# The identifier of every input other than the actor: it names nothing in the core's files.
NOTHING: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f6071aa"
# The JSON schema's formats of texts, each with a value that strict JSON mode accepts.
FORMATTED_TEXTS: Final[Mapping[str, str]] = {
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


@pytest.fixture(scope="session")
def api(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Api]:
    """Give one local API over a real core per worker, in a data folder of its own.

    The 3,990 requests share the core, as one core per request would take minutes. No request
    can change a caller's grants: only Synchronisation's handler writes them, from a record, and
    no act makes a record with the empty key of a computer outside any organisation (D-580).
    Every identifier other than the actor names nothing. The core's trusted clock stands still
    at the fake clock's start, so the expired grant stays expired (D-371).
    """
    folder = tmp_path_factory.mktemp("escalation")
    _arrange_grants(ModuleFiles(folder))
    feed = ChangeFeed()
    ports = dataclasses.replace(BEFORE_SYNCHRONISATION, clock=FakeClock())
    # The core reads this computer's secure store, which no test may touch; the store is made
    # once, when the core opens, so the stand-in needs to replace keyring's only then (C12 of
    # D-1066).
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(keyring, "get_keyring", InMemoryKeyring)
        core = CoreThread(lambda: Core.open(folder, ports, feed))
    # An admitted act with an input that names nothing may fail inside its module, which
    # answers 500; the test reads that answer instead of the module's exception.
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
    return FORMATTED_TEXTS.get(str(schema.get("format")), "x")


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


def _body_of(operation: Operation, caller: Caller) -> object:
    schema = operation.inputs.model_json_schema()
    body = _value_of(schema, _mapping(schema.get("$defs", {})))
    assert isinstance(body, dict)
    if operation.actor is not None:
        body[operation.actor] = str(caller.person)
    return body


def _cases(*, admitted: bool) -> list[object]:
    return [
        pytest.param(operation, caller, id=f"{operation.name}-{caller.name}")
        for operation in OPERATIONS
        if operation.name in EXPECTED
        for caller in CALLERS
        if EXPECTED[operation.name].callers.admits(caller.role) is admitted
    ]


def _refusals(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [entry for entry in caplog.records if entry.name == REFUSALS.name]


def test_the_expected_matrix_holds_one_row_per_operation_of_the_catalog() -> None:
    served = sorted(operation.name for operation in OPERATIONS)

    assert served == sorted(EXPECTED)
    assert len(served) == 666


def test_every_minimal_body_passes_the_strict_check_of_its_operation() -> None:
    caller = CALLERS[0]

    refused = [
        operation.name
        for operation in OPERATIONS
        if not _passes(operation, _body_of(operation, caller))
    ]

    assert refused == []


def _passes(operation: Operation, body: object) -> bool:
    # The local API checks the request's JSON text in strict JSON mode, so the test checks the
    # same text; a body that failed here would answer 422 before the enforcement point.
    try:
        operation.inputs.model_validate_json(json.dumps(body))
    except ValueError:
        return False
    return True


@pytest.mark.parametrize(("operation", "caller"), _cases(admitted=False))
def test_a_caller_outside_the_row_is_refused_and_the_attempt_is_logged(
    operation: Operation,
    caller: Caller,
    api: Api,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(api.folder)
    body = _body_of(operation, caller)

    with caplog.at_level(logging.WARNING, logger=REFUSALS.name):
        before = time.time()
        response = api.client.post(operation.path, json=body, headers=HEADERS)
        after = time.time()

    assert response.status_code == ROLE_REFUSAL_STATUS
    assert response.json() == {"exception": "ActOutsideRole"}
    (entry,) = _refusals(caplog)
    # The logging module sets the fields of «extra» as the entry's own attributes (QA-5).
    assert (entry.__dict__["actor"], entry.__dict__["action"]) == (caller.person, operation.name)
    assert before <= entry.created <= after


@pytest.mark.parametrize(("operation", "caller"), _cases(admitted=True))
def test_a_caller_inside_the_row_passes_the_enforcement_point(
    operation: Operation,
    caller: Caller,
    api: Api,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(api.folder)
    body = _body_of(operation, caller)

    with caplog.at_level(logging.WARNING, logger=REFUSALS.name):
        response = api.client.post(operation.path, json=body, headers=HEADERS)

    # The module may still refuse the act or have no body yet; only the point's refusal is wrong.
    assert response.status_code != ROLE_REFUSAL_STATUS
    assert _refusals(caplog) == []
