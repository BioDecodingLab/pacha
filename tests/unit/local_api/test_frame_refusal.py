"""Service test of the refusal of a box on a frame that the receiving animal boxes (UC-02 V7.4).

An animal has one box on a frame, so give_stretch and join_tracks refuse such an act (D-440).

A fake core stands behind the protocol Calls and raises the refusal with its frames (C12 of
D-1066). The address must answer with the status of a contract exception and send only the
exception's name, since the window names the frames from the boxes it already shows.
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Final

import pytest
from fastapi.testclient import TestClient

from pacha.annotation.errors import FrameAlreadyBoxed
from pacha.local_api.app import CONTRACT_EXCEPTION_STATUS, create_app
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.operations import (
    Operation,
    OperationInput,
    catalog_operations,
    refusal_model,
)
from pacha.shared_kernel.dtos import FrameRef
from pacha.shared_kernel.identifiers import MediaId

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
# Invented identifiers; the fake core reads none of them.
PERSON: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"
SEQUENCE: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607183"
TRACKS: Final = ("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607184", "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607185")
MEDIUM: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607186"
FRAME: Final = {"medium": MEDIUM, "instant": None}
OPERATIONS: Final = {operation.name: operation for operation in catalog_operations()}
INPUTS: Final = {
    "give_stretch": {
        "annotator": PERSON,
        "sequence": SEQUENCE,
        "stretch": {"track": TRACKS[0], "first": FRAME, "last": FRAME},
        "receiving_track": TRACKS[1],
    },
    "join_tracks": {
        "annotator": PERSON,
        "sequence": SEQUENCE,
        "first_track": TRACKS[0],
        "second_track": TRACKS[1],
    },
}


@dataclass
class RefusingCore:
    """Refuses every call as the service does when the receiving animal boxes the frame."""

    received: list[str] = field(default_factory=list)

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Keep the operation's name, then refuse it, naming the frame."""
        del checked  # The refusal does not depend on the input.
        self.received.append(operation.name)
        frame = FrameRef(medium=MediaId(uuid.UUID(MEDIUM)), instant=dt.timedelta(0))
        raise FrameAlreadyBoxed((frame,))


@pytest.fixture
def core() -> RefusingCore:
    return RefusingCore()


@pytest.fixture
def client(core: RefusingCore) -> Iterator[TestClient]:
    with TestClient(create_app(LaunchKey(THE_KEY), core)) as test_client:
        yield test_client


@pytest.mark.parametrize("operation", list(INPUTS))
def test_the_refusal_answers_as_a_contract_exception_and_sends_only_its_name(
    client: TestClient, core: RefusingCore, operation: str
) -> None:
    response = client.post(f"/annotation/{operation}", json=INPUTS[operation], headers=HEADERS)

    assert response.status_code == CONTRACT_EXCEPTION_STATUS
    assert response.json() == {"exception": "FrameAlreadyBoxed"}
    assert core.received == [operation]


@pytest.mark.parametrize("operation", list(INPUTS))
def test_the_window_s_types_list_the_refusal_for_both_operations(operation: str) -> None:
    model = refusal_model(OPERATIONS[operation])

    assert model is not None
    refused = model.model_validate({"exception": "FrameAlreadyBoxed"})
    assert refused.model_dump() == {"exception": "FrameAlreadyBoxed"}
