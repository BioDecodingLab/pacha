"""Schemathesis sends a few generated inputs to every address of the local API (threat LA-2).

The inputs follow the OpenAPI document that FastAPI builds from the strict models, so they reach
the real core: the enforcement point, then each module's operation (D-1047, D-1119). Every answer
must keep to the document: a documented status and a body of the documented form. An operation
whose task has not built it yet answers 501, which the document lists, so the run covers each
address from today on and needs no change when an operation gains its body.
"""

from collections.abc import Iterator
from typing import Any, Final

import pytest
import schemathesis
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, settings
from schemathesis.specs.openapi.checks import (
    content_type_conformance,
    response_schema_conformance,
    status_code_conformance,
)

from pacha.local_api.app import create_app
from pacha.local_api.changes import ChangeFeed
from pacha.local_api.core import BEFORE_SYNCHRONISATION, Core, CoreThread
from pacha.local_api.launch_key import LaunchKey

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
# The server error that no address may give; 501 and 503 are documented refusals.
INTERNAL_ERROR: Final = 500
SCHEMA: Final = schemathesis.openapi.from_dict(create_app(LaunchKey(THE_KEY)).openapi())


@pytest.fixture(scope="module")
def client(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    """Give a client of one application over a real core, in a data folder of its own."""
    folder = tmp_path_factory.mktemp("pacha-data")
    feed = ChangeFeed()
    with (
        CoreThread(lambda: Core.open(folder, BEFORE_SYNCHRONISATION, feed)) as core,
        TestClient(create_app(LaunchKey(THE_KEY), core, feed)) as test_client,
    ):
        yield test_client


@SCHEMA.parametrize()
@settings(
    max_examples=3,
    deadline=None,
    # The core and its client serve the whole module, and no example changes what they hold.
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
def test_every_address_answers_generated_inputs_as_its_document_says(
    case: schemathesis.Case[Any], client: TestClient
) -> None:
    sent = case.as_transport_kwargs(base_url=str(client.base_url), headers=HEADERS)
    # No address reads a cookie, and the test client refuses cookies given per request; the
    # client also takes a raw body as «content», where requests names it «data».
    sent.pop("cookies", None)
    if "data" in sent:
        sent["content"] = sent.pop("data")
    response = client.request(**sent)

    assert response.status_code != INTERNAL_ERROR
    case.validate_response(
        response,
        checks=[status_code_conformance, response_schema_conformance, content_type_conformance],
        headers=HEADERS,
    )
