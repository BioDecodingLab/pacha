"""How RcloneRoom reads the store's room and items from rclone's replies (D-890, D-1047).

A control that gives each command the reply a test sets stands in for rclone's daemon, so each
test reads the folder that the reading names and the replies that it refuses. A real rclone
answers in the integration tests (D-1119).
"""

from collections.abc import Mapping

import pytest

from pacha.synchronisation.adapters.rclone import RcloneControl
from pacha.synchronisation.adapters.store_room import SHARED_DRIVE_ITEMS, RcloneRoom
from pacha.synchronisation.ports import CloudStoreError
from pacha.synchronisation.room_ports import Room
from tests.support.rclones import listening_at

type Call = tuple[str, dict[str, object]]

FOLDER = "Org/shared"


class _AnsweringControl(RcloneControl):
    """A control that gives each command the reply a test sets and records every call.

    Attributes:
        calls: Each command with its parameters, in order.
    """

    def __init__(self, replies: Mapping[str, dict[str, object]]) -> None:
        super().__init__(listening_at("http://127.0.0.1:1/"))
        self._replies = dict(replies)
        self.calls: list[Call] = []

    def call(self, command: str, params: Mapping[str, object]) -> dict[str, object]:
        self.calls.append((command, dict(params)))
        return self._replies[command]


@pytest.mark.parametrize(
    ("remote", "fs"),
    [
        ("pacha-drive:", "pacha-drive:Org/shared"),
        ("/", "/Org/shared"),
        ("/srv/store", "/srv/store/Org/shared"),
    ],
)
def test_the_reading_names_the_folder_inside_the_remote_as_rclone_names_it(
    remote: str, fs: str
) -> None:
    control = _AnsweringControl(
        {"operations/about": {}, "operations/size": {"count": 0, "bytes": 0}}
    )
    reading = RcloneRoom(control, remote)

    reading.room(FOLDER)
    reading.items(FOLDER)

    assert control.calls == [("operations/about", {"fs": fs}), ("operations/size", {"fs": fs})]


@pytest.mark.parametrize(
    ("reply", "room"),
    [
        ({"total": 2_000, "used": 1_500, "free": 500, "trashed": 0}, Room(free=500, total=2_000)),
        ({}, Room(free=None, total=None)),
    ],
)
def test_the_room_gives_the_figures_that_rclone_reports(
    reply: dict[str, object], room: Room
) -> None:
    reading = RcloneRoom(_AnsweringControl({"operations/about": reply}), "pacha-drive:")

    assert reading.room(FOLDER) == room


def test_the_count_gives_the_files_that_rclone_reports() -> None:
    reply: dict[str, object] = {"count": 499_999, "bytes": 2_048, "sizeless": 0}
    reading = RcloneRoom(_AnsweringControl({"operations/size": reply}), "pacha-drive:")

    assert reading.items(FOLDER) == 499_999


@pytest.mark.parametrize(("given", "limit"), [((SHARED_DRIVE_ITEMS,), 500_000), ((), None)])
def test_the_item_limit_is_the_one_the_storage_was_given(
    given: tuple[int, ...], limit: int | None
) -> None:
    reading = RcloneRoom(_AnsweringControl({}), "pacha-drive:", *given)

    assert reading.item_limit() == limit


@pytest.mark.parametrize(
    "reply",
    [
        {"free": "524288", "total": 1_000_000},
        {"free": 524_288, "total": True},
        {"free": 524_288.0, "total": 1_000_000},
    ],
)
def test_a_room_in_text_a_boolean_or_a_fraction_raises_a_cloud_store_error(
    reply: dict[str, object],
) -> None:
    reading = RcloneRoom(_AnsweringControl({"operations/about": reply}), "pacha-drive:")

    with pytest.raises(CloudStoreError, match="form PACHA does not read"):
        reading.room(FOLDER)


@pytest.mark.parametrize("reply", [{"count": "3"}, {"count": True}, {"bytes": 3}])
def test_a_count_in_text_a_boolean_or_missing_raises_a_cloud_store_error(
    reply: dict[str, object],
) -> None:
    reading = RcloneRoom(_AnsweringControl({"operations/size": reply}), "pacha-drive:")

    with pytest.raises(CloudStoreError, match="form PACHA does not read"):
        reading.items(FOLDER)
