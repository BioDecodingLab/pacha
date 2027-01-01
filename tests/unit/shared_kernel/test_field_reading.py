"""The words that a Final field shows follow from how it became Final (A84).

The rule reads no file, so each case gives the three facts that it needs.
"""

import pytest

from pacha.shared_kernel.enumerations import FinalKind
from pacha.shared_kernel.field_reading import final_value_name


@pytest.mark.parametrize(
    ("kind", "number", "values", "words"),
    [
        (FinalKind.VALUE, 2.0, [], "2"),
        (FinalKind.VALUE, 0.0, [], "0"),
        (FinalKind.VALUE, None, ["Ocelot", "Puma"], "Ocelot, Puma"),
        (FinalKind.VALUE, None, [], None),
        (FinalKind.NOT_VISIBLE, None, [], "not visible"),
        (FinalKind.UNKNOWN, None, [], "unknown"),
        (None, None, [], None),
    ],
    ids=[
        "a count",
        "a count of zero",
        "two values, in their order",
        "a genus that the list holds no value of",
        "an animal's trait that the photos do not show",
        "experts who could not tell",
        "no kind kept",
    ],
)
def test_a_final_field_shows_its_number_its_values_or_how_it_closed(
    kind: FinalKind | None, number: float | None, values: list[str], words: str | None
) -> None:
    assert final_value_name(kind, number, values) == words
