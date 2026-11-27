"""Every admitted call of the catalog gets an outcome of the local API's table of statuses.

The table of statuses in docs/architecture.md, section «Process boundaries», gives each outcome
of a call one status and a body that names it, so the window shows the Spanish text of that
name. A service that finds a precondition broken raises the kernel's ``UnknownIdentifierError``
(404) or ``InvalidInputError`` (422); any other error escapes as Starlette's 500 in plain text,
a fault of the core that the table lacks.

The test sends every call that the role matrix admits, with the smallest body of the threat
LA-6 test, in which every identifier but the actor names nothing. The calls come from the
catalog, so an operation joins the test on the day its task builds it (D-1114).
"""

from collections.abc import Callable, Iterator, Mapping
from typing import Final

import pytest
from pydantic import ValidationError

from pacha.local_api.app import (
    CONTRACT_EXCEPTION_STATUS,
    INPUT_REFUSAL_STATUS,
    NOT_BUILT_STATUS,
    UNAVAILABLE_STATUS,
    UNKNOWN_IDENTIFIER_STATUS,
    InputRefusal,
    NotBuiltRefusal,
    UnavailableRefusal,
    UnknownIdentifierRefusal,
)
from pacha.local_api.core import BEFORE_SYNCHRONISATION
from pacha.local_api.operations import Operation, refusal_model
from pacha.shared_kernel.frozen import FrozenModel
from tests.support.catalog_calls import HEADERS, Api, Caller, body_of, cases, opened_api


@pytest.fixture(scope="session")
def api(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Api]:
    """Give one local API over a real core per worker, in a data folder of its own.

    The admitted calls share the core, as one core per call would take minutes. The core keeps
    the empty clock of a computer before its sign-in, so an act that dates something answers the
    table's 503 before it makes a record with the empty key (D-371, D-580).
    """
    with opened_api(tmp_path_factory.mktemp("statuses"), BEFORE_SYNCHRONISATION.clock) as opened:
        yield opened


def _holds(check: Callable[[bytes], object], body: bytes) -> bool:
    try:
        check(body)
    except ValidationError:
        return False
    return True


def _a_result(operation: Operation, body: bytes) -> bool:
    return _holds(operation.result.validate_json, body)


def _nothing(_operation: Operation, body: bytes) -> bool:
    return body == b""


def _an_exception_of_the_contract(operation: Operation, body: bytes) -> bool:
    # The body names one of the exceptions that the operation's contract lists.
    model = refusal_model(operation)
    return model is not None and _holds(model.model_validate_json, body)


def _refusal(model: type[FrozenModel]) -> Callable[[Operation, bytes], bool]:
    return lambda _operation, body: _holds(model.model_validate_json, body)


OUTCOMES: Final[Mapping[int, Callable[[Operation, bytes], bool]]] = {
    200: _a_result,
    204: _nothing,
    CONTRACT_EXCEPTION_STATUS: _an_exception_of_the_contract,
    INPUT_REFUSAL_STATUS: _refusal(InputRefusal),
    UNKNOWN_IDENTIFIER_STATUS: _refusal(UnknownIdentifierRefusal),
    NOT_BUILT_STATUS: _refusal(NotBuiltRefusal),
    UNAVAILABLE_STATUS: _refusal(UnavailableRefusal),
}
"""Each status that an admitted call may get, with the check of the body that names it.

The table's 403 belongs to a caller outside the row, which the LA-6 test covers, and its 500 to
a fault of the core, which no call may meet.
"""


@pytest.mark.parametrize(("operation", "caller"), cases(admitted=True))
def test_an_admitted_call_gets_a_status_of_the_table_with_the_body_that_names_it(
    operation: Operation, caller: Caller, api: Api, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A plain text of the smallest body may be read as a path inside the data folder.
    monkeypatch.chdir(api.folder)
    body = body_of(operation, caller)

    response = api.client.post(operation.path, json=body, headers=HEADERS)

    assert response.status_code in OUTCOMES, response.text
    assert OUTCOMES[response.status_code](operation, response.content), response.text
