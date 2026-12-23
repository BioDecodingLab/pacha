"""The body of a protected station's new record, at about 11 km (D-949, D-998)."""

import pytest
from pydantic import JsonValue

from pacha.field_register.records import at_protected_position
from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.records import RANDOM_VALUE


def _body(latitude: float, longitude: float) -> dict[str, JsonValue]:
    position = str(to_column(Position(latitude=latitude, longitude=longitude)))
    return {"id": "a station", "generalised_position": position, RANDOM_VALUE: "00ff"}


def test_a_fine_position_becomes_one_decimal_and_the_body_leaves_its_seal() -> None:
    coarser = at_protected_position(_body(-0.61, -78.29))

    assert coarser is not None
    assert RANDOM_VALUE not in coarser
    assert coarser == {
        key: value for key, value in _body(-0.6, -78.3).items() if key != RANDOM_VALUE
    }


@pytest.mark.parametrize(
    "body",
    [
        _body(-0.6, -78.3),
        {"generalised_position": None},
        {},
        {"generalised_position": "the hill behind the school"},
        {"generalised_position": 11},
    ],
    ids=["coarse", "none", "absent", "no-position", "a-number"],
)
def test_a_body_as_coarse_already_or_without_a_readable_position_needs_no_new_record(
    body: dict[str, JsonValue],
) -> None:
    assert at_protected_position(body) is None
