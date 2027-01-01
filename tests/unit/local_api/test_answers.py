"""Service tests of each operation's address: strict inputs, results, and one status per refusal.

A fake core stands behind the protocol Calls (C12 of D-1066), so each test decides what the
operation does and checks how the address answers: each exception of a contract gives 409 and
its own name, an act outside a role 403, an input that breaks the strict model 422, an
operation without a body 501, and a result outside the operation's declared type 500 (D-1047,
D-190).
"""

import datetime as dt
import inspect
import logging
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Final, cast

import pytest
from fastapi.testclient import TestClient

from pacha.desktop_shell.errors import ReleaseFolderUnreachableError
from pacha.field_register.epicollect import EpicollectRefusedError, EpicollectUnreachableError
from pacha.field_register.ports import SecureStoreError
from pacha.local_api.app import create_app
from pacha.local_api.enforcement import ActOutsideRole
from pacha.local_api.launch_key import LaunchKey
from pacha.local_api.operations import ERRORS, Operation, OperationInput
from pacha.shared_kernel.dtos import BackupPasswordStatus, FrameRef
from pacha.shared_kernel.enumerations import ClientProblem
from pacha.shared_kernel.errors import (
    ContractError,
    InvalidInputError,
    RefusedFileError,
    UnknownIdentifierError,
)
from pacha.shared_kernel.identifiers import MediaId
from pacha.synchronisation.ports import (
    ClientNotRecognisedError,
    CloudStoreError,
    CloudStoreTokenRefusedError,
    CloudStoreUnreachableError,
    ProgramInterfaceNotSwitchedOnError,
    SecretStoreError,
    TimeSourceError,
)

THE_KEY: Final = "a-key-made-by-the-window-at-launch-0123456789"
HEADERS: Final = {"Authorization": f"Bearer {THE_KEY}"}
# An invented person; the fake core never reads her roles.
MEMBER: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"
COMMAND: Final = "/desktop_shell/download_new_version"
QUERY: Final = "/desktop_shell/list_background_tasks"
# A query whose result is one small DTO, so a test can build a valid result and a broken one.
STATUS_QUERY: Final = "/media/get_backup_password_status"
# A query whose result is a count; JSON would write a Boolean there as true, not as a number.
COUNT_QUERY: Final = "/media/count_fields_waiting_for_media"
# A refusal that names what refused the act takes it when PACHA raises it (C10 of D-1066), so the
# test gives each such exception an invented frame; every other exception takes nothing.
REFUSED_WITH: Final[Mapping[str, tuple[object, ...]]] = {
    "FrameAlreadyBoxed": (
        (
            FrameRef(
                medium=MediaId(uuid.UUID("0190f2a4-7c3e-7d1a-9b2c-3d4e5f607183")), instant=None
            ),
        ),
    ),
}


def _raised_by_the_modules() -> set[type[ContractError]]:
    return {
        member
        for errors in ERRORS.values()
        for _, member in inspect.getmembers(errors, inspect.isclass)
        if issubclass(member, ContractError) and member is not ContractError
    }


def _contract_errors() -> list[type[ContractError]]:
    # A refusal about a file also names it, so its own test reads its body.
    return sorted(
        (error for error in _raised_by_the_modules() if not issubclass(error, RefusedFileError)),
        key=lambda error: error.__name__,
    )


def _file_refusals() -> list[type[RefusedFileError]]:
    return sorted(
        (
            error
            for error in _raised_by_the_modules()
            if issubclass(error, RefusedFileError) and error is not RefusedFileError
        ),
        key=lambda error: error.__name__,
    )


@dataclass
class FakeCore:
    """Answers each call with a set result or a set exception, and keeps what it received."""

    result: object = None
    error: BaseException | None = None
    received: list[tuple[str, OperationInput]] = field(default_factory=list)

    async def run(self, operation: Operation, checked: OperationInput) -> object:
        """Keep the call, then raise the set exception or give the set result."""
        self.received.append((operation.name, checked))
        if self.error is not None:
            raise self.error
        return self.result


@pytest.fixture
def core() -> FakeCore:
    return FakeCore()


@pytest.fixture
def client(core: FakeCore) -> Iterator[TestClient]:
    with TestClient(create_app(LaunchKey(THE_KEY), core)) as test_client:
        yield test_client


def test_a_command_that_succeeds_answers_204_without_a_body(
    client: TestClient, core: FakeCore
) -> None:
    response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 204
    assert response.content == b""
    assert [name for name, _ in core.received] == ["download_new_version"]


def test_the_input_reaches_the_core_as_typed_values(client: TestClient, core: FakeCore) -> None:
    client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    ((_, checked),) = core.received
    assert checked.model_dump() == {"member": uuid.UUID(MEMBER)}


def test_a_query_answers_its_result_as_json(client: TestClient, core: FakeCore) -> None:
    core.result = []

    response = client.post(QUERY, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == []


def test_a_query_writes_its_dto_with_the_window_s_field_names(
    client: TestClient, core: FakeCore
) -> None:
    core.result = BackupPasswordStatus(accepted=True, given_on=dt.date(2030, 1, 7))

    response = client.post(STATUS_QUERY, json={"coordinator": MEMBER}, headers=HEADERS)

    assert response.status_code == 200
    assert response.json() == {"accepted": True, "given_on": "2030-01-07"}


@pytest.mark.parametrize(
    ("address", "result"),
    [
        (QUERY, [1, "two", None]),
        (QUERY, ["an-invented-value-outside-the-type"]),
        (QUERY, 7),
        (QUERY, ()),
        (STATUS_QUERY, {"accepted": True, "given_on": "2030-01-07"}),
        # A DTO made without validation passes the strict check as it is; its writer finds the
        # wrong value inside it.
        (
            STATUS_QUERY,
            BackupPasswordStatus.model_construct(accepted=cast("bool", "yes"), given_on=None),
        ),
        (COUNT_QUERY, True),
        (COMMAND, "a command returns nothing"),
    ],
    ids=[
        "mixed list",
        "texts",
        "number",
        "tuple",
        "plain dict",
        "unchecked DTO",
        "Boolean count",
        "command",
    ],
)
def test_a_result_outside_its_declared_type_never_reaches_the_window(
    client: TestClient,
    core: FakeCore,
    caplog: pytest.LogCaptureFixture,
    address: str,
    result: object,
) -> None:
    core.result = result
    actor = "coordinator" if address == STATUS_QUERY else "member"

    with caplog.at_level(logging.ERROR, logger="pacha.local_api.faults"):
        response = client.post(address, json={actor: MEMBER}, headers=HEADERS)

    assert response.status_code == 500
    assert response.json() == {"exception": "CoreFault"}
    (entry,) = caplog.records
    assert entry.getMessage().startswith(address.rpartition("/")[2])
    assert "invented-value" not in entry.getMessage()


@pytest.mark.parametrize(
    ("body", "kind"),
    [
        (b'{"member": 42}', "uuid_type"),
        (b'{"member": "not-an-identifier"}', "uuid_parsing"),
        (b"{}", "missing"),
        (b'{"member": "' + MEMBER.encode() + b'", "extra": 1}', "extra_forbidden"),
        (b"not json", "json_invalid"),
        (b"", "json_invalid"),
    ],
)
def test_an_input_that_breaks_the_strict_model_is_refused_with_422(
    client: TestClient, core: FakeCore, body: bytes, kind: str
) -> None:
    response = client.post(COMMAND, content=body, headers=HEADERS)

    assert response.status_code == 422
    assert response.json()["exception"] == "InvalidInput"
    assert kind in {problem["kind"] for problem in response.json()["problems"]}
    assert core.received == []


def test_a_refused_input_never_echoes_the_value_it_refused(client: TestClient) -> None:
    refused_value = "an-invented-value-that-must-not-come-back"

    response = client.post(COMMAND, json={"member": refused_value}, headers=HEADERS)

    assert response.status_code == 422
    assert refused_value not in response.text


def test_an_act_outside_a_role_answers_403_and_names_the_refusal(
    client: TestClient, core: FakeCore
) -> None:
    core.error = ActOutsideRole("download_new_version")

    response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 403
    assert response.json() == {"exception": "ActOutsideRole"}


def test_an_operation_without_a_body_answers_501(client: TestClient, core: FakeCore) -> None:
    core.error = NotImplementedError()

    response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 501
    assert response.json() == {"exception": "OperationNotBuilt"}


def test_an_input_that_names_nothing_answers_404(client: TestClient, core: FakeCore) -> None:
    core.error = UnknownIdentifierError("the list of background work holds no such task")

    response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 404
    assert response.json() == {"exception": "UnknownIdentifier"}


def test_a_rule_between_input_values_answers_422_and_names_the_field(
    client: TestClient, core: FakeCore
) -> None:
    core.error = InvalidInputError("account_kind", "only a storage with accounts has a kind")

    response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 422
    problem = {
        "location": ["account_kind"],
        "message": "only a storage with accounts has a kind",
        "kind": "precondition",
    }
    assert response.json() == {"exception": "InvalidInput", "problems": [problem]}


def test_a_value_fault_of_the_code_is_never_the_caller_s(
    client: TestClient, core: FakeCore
) -> None:
    # Only the kernel's error names a broken rule; a plain ValueError stays a fault of the code.
    core.error = ValueError("a value that the code itself got wrong")

    with pytest.raises(ValueError, match="the code itself"):
        client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)


def test_a_lookup_fault_of_the_code_is_never_the_caller_s(
    client: TestClient, core: FakeCore
) -> None:
    core.error = KeyError("a key that the code itself forgot")

    with pytest.raises(KeyError):
        client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)


def test_an_act_without_a_trusted_time_answers_503_and_names_the_reason(
    client: TestClient, core: FakeCore
) -> None:
    core.error = TimeSourceError("no storage states the time")

    response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 503
    assert response.json() == {"exception": "TrustedTimeUnknown"}


@pytest.mark.parametrize(
    ("error", "name"),
    [
        (
            ClientNotRecognisedError("the storage does not accept the client"),
            ClientProblem.CLIENT_NOT_RECOGNISED,
        ),
        (
            ProgramInterfaceNotSwitchedOnError("the storage's interface is off"),
            ClientProblem.PROGRAM_INTERFACE_NOT_SWITCHED_ON,
        ),
        (CloudStoreTokenRefusedError("the sign-in lapsed"), "CloudStoreUnavailable"),
        (CloudStoreError("rclone refused the write"), "CloudStoreUnavailable"),
        (
            CloudStoreUnreachableError("neither rclone nor the store answered"),
            "CloudStoreUnavailable",
        ),
        (
            ReleaseFolderUnreachableError("the folder of releases answered nothing"),
            "CloudStoreUnavailable",
        ),
        (SecretStoreError("the keyring is locked"), "SecureStoreUnavailable"),
        (SecureStoreError("the keyring has no backend"), "SecureStoreUnavailable"),
        (EpicollectRefusedError("Epicollect5 refused the client app"), "EpicollectUnavailable"),
        (EpicollectUnreachableError("Epicollect5 did not answer"), "EpicollectUnavailable"),
    ],
    ids=[
        "client refused",
        "client without the interface",
        "sign-in refused",
        "store refused",
        "store unreachable",
        "folder of releases silent",
        "secure store refused",
        "client app's secure store refused",
        "Epicollect5 refused",
        "Epicollect5 silent",
    ],
)
def test_an_outside_service_that_fails_the_act_answers_503_and_names_it(
    client: TestClient, core: FakeCore, error: Exception, name: str
) -> None:
    core.error = error

    response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 503
    assert response.json() == {"exception": name}


def test_an_application_without_a_core_answers_503() -> None:
    with TestClient(create_app(LaunchKey(THE_KEY))) as client:
        response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 503
    assert response.json() == {"exception": "CoreNotStarted"}


@pytest.mark.parametrize("error", _contract_errors(), ids=lambda error: error.__name__)
def test_each_exception_of_the_contracts_answers_409_with_its_own_name(
    client: TestClient, core: FakeCore, error: type[ContractError]
) -> None:
    core.error = error(*REFUSED_WITH.get(error.__name__, ()))

    response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 409
    assert response.json() == {"exception": error.__name__}


@pytest.mark.parametrize("error", _file_refusals(), ids=lambda error: error.__name__)
def test_a_refusal_about_a_file_also_names_the_file(
    client: TestClient, core: FakeCore, error: type[RefusedFileError]
) -> None:
    core.error = error("cards/invented/x.heic")

    response = client.post(COMMAND, json={"member": MEMBER}, headers=HEADERS)

    assert response.status_code == 409
    assert response.json() == {"exception": error.__name__, "file": "cards/invented/x.heic"}


def test_every_module_has_its_exceptions_mapped() -> None:
    names = [error.__name__ for error in _contract_errors()]

    assert len(names) == len(set(names))
    assert "UpdateSignatureInvalid" in names
