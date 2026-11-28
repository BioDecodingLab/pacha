"""Tests of the route table that the local API reads from the services' signatures (S1 of D-1061).

Each operation keeps the catalog's name, module and parameters, and its input model is strict.
"""

import base64
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Final

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from pacha.annotation.errors import LevelLockedByAnotherCoordinator
from pacha.desktop_shell.errors import UpdateSignatureInvalid
from pacha.local_api.operations import catalog_operations, refusal_model
from pacha.shared_kernel.dtos import MediaFile
from pacha.shared_kernel.enumerations import MediaKind
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import MediaId, PersonId

ROOT: Final = Path(__file__).resolve().parents[3]
CATALOG: Final[dict[str, Any]] = json.loads(
    (ROOT / "tools" / "skeletons" / "operations.json").read_text(encoding="utf-8"),
)
OPERATIONS: Final = {operation.name: operation for operation in catalog_operations()}
MEMBER: Final = "0190f2a4-7c3e-7d1a-9b2c-3d4e5f607182"


def test_the_route_table_holds_each_operation_of_the_catalog_once() -> None:
    names = [operation.name for operation in catalog_operations()]

    assert names == sorted(CATALOG)


def test_each_operation_sits_in_the_module_that_the_catalog_names() -> None:
    misplaced = [
        name
        for name, entry in CATALOG.items()
        if OPERATIONS[name].module != Module(entry["module"])
    ]

    assert misplaced == []


def test_each_operation_keeps_the_catalog_s_parameters_in_order() -> None:
    differ = [
        name
        for name, entry in CATALOG.items()
        if list(OPERATIONS[name].parameters) != [pair[0] for pair in entry["params"]]
    ]

    assert differ == []


def _act(self: object, member: PersonId) -> None:
    """Stand for an operation; the test reads only its name and signature."""
    del self, member  # The route table reads the parameters' names and types, never their values.


def _helper(self: object, connection: sqlite3.Connection) -> None:
    """Stand for a helper whose parameter no input model can check, as Annotation's helpers do."""
    del self, connection  # The route table must never read this signature.


@pytest.mark.parametrize(
    "name",
    [
        "_own_record",
        "xǁServiceǁ_own_record__mutmut_1",
        "xǁServiceǁread_station__mutmut_orig",
        "Read_station",
        "read__station",
        "read_station_",
        "1read_station",
    ],
)
def test_a_member_without_the_catalog_s_form_of_name_is_no_operation(name: str) -> None:
    # The nightly run's mutmut adds a renamed copy of each method to a service class, and the
    # route table must stay the catalog's for its tests to pass there (D-1119).
    service = type("Service", (), {"read_station": _act, name: _helper})

    operations = catalog_operations({Module.MEDIA: service})

    assert [operation.name for operation in operations] == ["read_station"]


def test_a_name_of_lower_case_words_and_digits_is_an_operation() -> None:
    service = type("Service", (), {"read_station": _act, "read_2_stations": _act})

    operations = catalog_operations({Module.MEDIA: service})

    assert [operation.name for operation in operations] == ["read_2_stations", "read_station"]


def test_the_address_is_the_module_then_the_operation() -> None:
    assert OPERATIONS["download_new_version"].path == "/desktop_shell/download_new_version"


def test_the_actor_is_the_first_parameter_when_it_names_a_person() -> None:
    assert OPERATIONS["create_person"].actor == "coordinator"
    assert OPERATIONS["sign_up"].actor is None
    assert OPERATIONS["hand_back_overdue_assignments"].actor is None


def test_the_input_reads_identifiers_and_instants_from_their_json_texts() -> None:
    inputs = OPERATIONS["download_new_version"].inputs

    checked = inputs.model_validate_json(f'{{"member": "{MEMBER}"}}')

    assert str(OPERATIONS["download_new_version"].arguments_of(checked)["member"]) == MEMBER


@pytest.mark.parametrize(
    "body",
    ['{"member": 7}', "{}", f'{{"member": "{MEMBER}", "other": 1}}'],
)
def test_the_input_is_strict_and_closed(body: str) -> None:
    inputs = OPERATIONS["download_new_version"].inputs

    with pytest.raises(ValidationError):
        inputs.model_validate_json(body)


def test_a_whole_number_never_comes_from_a_text() -> None:
    inputs = OPERATIONS["list_matches"].inputs

    with pytest.raises(ValidationError):
        inputs.model_validate_json(f'{{"member": "{MEMBER}", "name_part": 3}}')


def test_the_exceptions_come_from_the_docstring_s_raises_section() -> None:
    assert OPERATIONS["download_new_version"].raises == (UpdateSignatureInvalid,)
    assert OPERATIONS["list_background_tasks"].raises == ()


def test_a_built_in_error_of_a_docstring_is_no_exception_of_the_contract() -> None:
    # lock_partition's docstring also names ValueError, for a precondition that the caller owns.
    assert OPERATIONS["lock_partition"].raises == (LevelLockedByAnotherCoordinator,)


def test_the_refusal_body_lists_exactly_the_operation_s_exceptions() -> None:
    model = refusal_model(OPERATIONS["download_new_version"])

    assert model is not None
    assert model.model_validate({"exception": "UpdateSignatureInvalid"}).model_dump() == {
        "exception": "UpdateSignatureInvalid"
    }
    with pytest.raises(ValidationError):
        model.model_validate({"exception": "ContactAlreadyRegistered"})


def test_an_operation_without_exceptions_has_no_refusal_body() -> None:
    assert refusal_model(OPERATIONS["list_background_tasks"]) is None


def test_every_exception_that_a_docstring_names_exists_in_its_module() -> None:
    named = sum(len(operation.raises) for operation in OPERATIONS.values())

    assert named > 0
    assert all(
        error.__module__ == f"pacha.{operation.module.value}.errors"
        for operation in OPERATIONS.values()
        for error in operation.raises
    )


@given(content=st.binary(max_size=64))
def test_a_medium_s_bytes_cross_the_api_as_url_safe_base64(content: bytes) -> None:
    result = OPERATIONS["get_medium"].result
    shown = MediaFile(
        medium=MediaId(uuid.UUID(MEMBER)), kind=MediaKind.STILL, content=content, opens=True
    )

    written = json.loads(result.dump_json(shown, warnings="error"))

    assert written["content"] == base64.urlsafe_b64encode(content).decode("ascii")
    assert result.validate_json(json.dumps(written)) == shown


def test_a_photo_that_opens_with_0xff_is_written_as_text() -> None:
    result = OPERATIONS["get_medium"].result
    shown = MediaFile(
        medium=MediaId(uuid.UUID(MEMBER)), kind=MediaKind.STILL, content=b"\xff\xd8\xff", opens=True
    )

    written = json.loads(result.dump_json(shown, warnings="error"))

    assert written["content"] == "_9j_"
