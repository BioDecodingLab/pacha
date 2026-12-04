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

import json
import logging
import time
from collections.abc import Iterator

import pytest

from pacha.local_api.app import ROLE_REFUSAL_STATUS
from pacha.local_api.enforcement import REFUSALS
from pacha.local_api.operations import Operation
from tests.support.catalog_calls import (
    CALLERS,
    EXPECTED,
    HEADERS,
    OPERATIONS,
    Api,
    Caller,
    body_of,
    cases,
    opened_api,
)
from tests.support.clock import FakeClock


@pytest.fixture(scope="session")
def api(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Api]:
    """Give one local API over a real core per worker, in a data folder of its own.

    The 3,996 requests share the core, as one core per request would take minutes. The core's
    clock stands still at the fake clock's start, so the enforcement point dates every grant and
    the expired grant stays expired (D-371).
    """
    with opened_api(tmp_path_factory.mktemp("escalation"), FakeClock()) as opened:
        yield opened


def _refusals(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [entry for entry in caplog.records if entry.name == REFUSALS.name]


def test_the_expected_matrix_holds_one_row_per_operation_of_the_catalog() -> None:
    served = sorted(operation.name for operation in OPERATIONS)

    assert served == sorted(EXPECTED)
    assert len(served) == 670


def test_every_minimal_body_passes_the_strict_check_of_its_operation() -> None:
    caller = CALLERS[0]

    refused = [
        operation.name
        for operation in OPERATIONS
        if not _passes(operation, body_of(operation, caller))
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


@pytest.mark.parametrize(("operation", "caller"), cases(admitted=False))
def test_a_caller_outside_the_row_is_refused_and_the_attempt_is_logged(
    operation: Operation,
    caller: Caller,
    api: Api,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(api.folder)
    body = body_of(operation, caller)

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


@pytest.mark.parametrize(("operation", "caller"), cases(admitted=True))
def test_a_caller_inside_the_row_passes_the_enforcement_point(
    operation: Operation,
    caller: Caller,
    api: Api,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(api.folder)
    body = body_of(operation, caller)

    with caplog.at_level(logging.WARNING, logger=REFUSALS.name):
        response = api.client.post(operation.path, json=body, headers=HEADERS)

    # The module may still refuse the act or have no body yet; only the point's refusal is wrong.
    assert response.status_code != ROLE_REFUSAL_STATUS
    assert _refusals(caplog) == []
