"""The rules of the code that PACHA proposes, and of the files that a reader can open (UC-49).

The scenarios of UC-49 walk the plain cases; these tests hold the edges of each rule. Every code
here is invented (D-1082, C32 of D-1070).
"""

import pytest

from pacha.annotation.catalogue_rules import flanks_without_photo, next_code, openable
from pacha.shared_kernel.enumerations import FileState, Flank


@pytest.mark.parametrize(
    ("taken", "held", "proposed"),
    [
        ("Oso 2", ["Oso 1", "Oso 2", "Oso 5"], "Oso 6"),
        ("OA-007", ["OA-007", "OA-008"], "OA-009"),
        ("OA-099", ["OA-099"], "OA-100"),
        ("Oso 1", ["Oso 1", "Puma 9"], "Oso 2"),
        ("Luna", ["Luna"], "Luna 2"),
        ("Luna", ["Luna", "Luna 2"], "Luna 3"),
    ],
    ids=["no gap filled", "padding kept", "padding grows", "own series", "unnumbered", "started"],
)
def test_the_next_code_follows_the_greatest_number_of_the_taken_codes_series(
    taken: str, held: list[str], proposed: str
) -> None:
    assert next_code(taken, held) == proposed


@pytest.mark.parametrize(
    ("state", "everyone", "coordinator"),
    [
        (FileState.AVAILABLE, True, True),
        (FileState.IN_THE_RECYCLE_BIN, False, True),
        (FileState.RETAINED, False, True),
        (FileState.ERASED, False, False),
        (FileState.LOST, False, False),
        (FileState.UNREADABLE, False, False),
    ],
)
def test_who_can_open_a_file_depends_on_its_state(
    state: FileState, *, everyone: bool, coordinator: bool
) -> None:
    assert openable(state, coordinator=False) is everyone
    assert openable(state, coordinator=True) is coordinator


def test_a_flank_lacks_a_photo_when_no_file_of_it_opens_for_the_reader() -> None:
    photos = [(Flank.LEFT, FileState.ERASED), (Flank.LEFT, FileState.RETAINED)]

    assert flanks_without_photo(photos, coordinator=False) == {Flank.LEFT, Flank.RIGHT}
    assert flanks_without_photo(photos, coordinator=True) == {Flank.RIGHT}
