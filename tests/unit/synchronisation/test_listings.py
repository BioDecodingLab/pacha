"""The listing of the record files: changes since a mark give what a whole listing gives.

An exchange asks only for the changes since this computer's last listing, and a computer with no
mark, or whose mark the storage refuses, lists once whole (UC-10 main.2, V2). A listing cut short
keeps the old mark (D-590). Each test keeps its module file in its own folder.
"""

import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.dtos import SharedFolder
from pacha.shared_kernel.files import OwnFile
from pacha.synchronisation.listings import (
    KeptListings,
    apply_changes,
    changed_paths,
    files_of,
)
from pacha.synchronisation.ports import (
    CloudStoreUnreachableError,
    FolderItems,
    ListedItem,
    StoreItemId,
)
from pacha.synchronisation.tables import open_own_file
from tests.support.store_changes import (
    FIRST_ROOT,
    ORGANISATION_ID,
    RECORDS,
    SHARED_ID,
    LoggedStorage,
)

SHARED = SharedFolder(folder="PACHA · Ridge/shared", shared_by="")
ELSEWHERE = StoreItemId("elsewhere")
"""A folder of the account outside the organisation's folders, such as one of photos."""


def _id(text: str) -> StoreItemId:
    return StoreItemId(text)


def _file(item: str, name: str, *, size: int = 10, modified: str = "t0") -> ListedItem:
    return ListedItem(_id(item), _id(""), name, folder=False, size=size, modified=modified)


@pytest.fixture
def own(tmp_path: Path) -> Iterator[OwnFile]:
    with open_own_file(tmp_path) as opened:
        yield opened


def _day(storage: LoggedStorage, name: str = "2030-01-07") -> StoreItemId:
    return storage.put(FIRST_ROOT, name, folder=True)


def _rows(own: OwnFile) -> int:
    return int(own.connection.execute("SELECT count(*) FROM listed_item").fetchone()[0])


def _mark(own: OwnFile) -> str | None:
    row = own.connection.execute('SELECT "mark" FROM listing_mark').fetchone()
    return None if row is None else row[0]


def test_two_listings_name_only_the_path_whose_content_changed_at_the_same_size() -> None:
    before = {
        "a": _file("a", "a.jsonl"),
        "b": _file("b", "b.jsonl"),
        "c": _file("c", "c.jsonl"),
    }
    after = {
        "a": _file("a", "a.jsonl"),
        "b": _file("b", "b.jsonl", modified="t9"),
        "d": _file("d", "d.jsonl"),
        "e": _file("c", "e.jsonl"),
    }

    changed = changed_paths(before, after)

    # d.jsonl was added, c.jsonl moved to e.jsonl and nothing lies at c.jsonl any more: the
    # receiving turn and the repair see those three from the paths alone.
    assert changed == {"b"}


def test_another_item_at_the_same_path_counts_as_changed() -> None:
    before = {"x.jsonl": _file("old", "x.jsonl")}
    after = {"x.jsonl": _file("new", "x.jsonl")}

    assert changed_paths(before, after) == {"x.jsonl"}


def test_a_file_of_another_size_counts_as_changed_when_its_time_of_change_stayed() -> None:
    before = {"x.jsonl": _file("x", "x.jsonl", size=10)}
    after = {"x.jsonl": _file("x", "x.jsonl", size=11)}

    assert changed_paths(before, after) == {"x.jsonl"}


def test_a_file_moved_into_another_day_takes_its_new_path_and_leaves_the_old_one() -> None:
    storage = LoggedStorage.with_records()
    monday = _day(storage)
    tuesday = _day(storage, "2030-01-08")
    moved = storage.put(monday, "a.jsonl")
    whole = storage.list_whole(RECORDS)
    storage.set(ListedItem(moved, tuesday, "b.jsonl", folder=False, size=10, modified="t9"))

    after = apply_changes(
        {i.item: i for i in whole.listed.items}, storage.log[int(str(whole.mark)) :]
    )

    assert set(files_of(FIRST_ROOT, after)) == {"2030-01-08/b.jsonl"}


def test_a_file_whose_folders_leave_the_listing_drops_out_of_it() -> None:
    storage = LoggedStorage.with_records()
    day = _day(storage)
    storage.put(day, "a.jsonl")
    archive = storage.put(ELSEWHERE, "archive", folder=True)
    storage.set(ListedItem(day, archive, "2030-01-07", folder=True, size=0, modified="t9"))

    assert files_of(FIRST_ROOT, storage.items) == {}


def test_a_loop_of_parents_places_no_file() -> None:
    items = {
        _id("f1"): ListedItem(_id("f1"), _id("f2"), "a", folder=True, size=0, modified="t"),
        _id("f2"): ListedItem(_id("f2"), _id("f1"), "b", folder=True, size=0, modified="t"),
        _id("x"): ListedItem(_id("x"), _id("f1"), "x.jsonl", folder=False, size=1, modified="t"),
    }

    assert files_of(FIRST_ROOT, items) == {}


def test_a_missing_folder_places_no_file() -> None:
    items = {_id("x"): ListedItem(_id("x"), None, "x.jsonl", folder=False, size=1, modified="t")}

    assert files_of(None, items) == {}


_STEPS = st.lists(
    st.tuples(
        st.sampled_from(["file", "folder", "change", "move", "remove", "records"]),
        st.integers(min_value=0, max_value=50),
    ),
    max_size=12,
)


@given(batches=st.lists(_STEPS, min_size=1, max_size=5))
def test_each_look_gives_the_files_of_a_whole_listing(batches: list[list[tuple[str, int]]]) -> None:
    storage = LoggedStorage.with_records()
    with tempfile.TemporaryDirectory() as folder, open_own_file(Path(folder)) as own:
        listing = KeptListings(own, storage)
        for batch in batches:
            _play(storage, batch)

            looked = listing.look([SHARED])

            assert {path: file.size for path, file in looked.files.items()} == storage.files()


def _play(storage: LoggedStorage, steps: list[tuple[str, int]]) -> None:
    """Play invented steps inside and outside the records folder.

    A step may rename or move any item, the records folder and the folders above it included. A
    step that names nothing to act on does nothing, and no move puts a folder inside itself.
    """
    for step, number in steps:
        root = storage.records()
        folders = [ELSEWHERE, *(i.item for i in storage.items.values() if i.folder)]
        parent = folders[number % len(folders)]
        movable = list(storage.items.values())
        if step == "records":
            if root is None:
                storage.put(SHARED_ID, "records", folder=True)
            else:
                storage.remove(root)
        elif step in {"file", "folder"}:
            storage.put(parent, f"n{len(storage.log)}", size=number, folder=step == "folder")
        elif movable and step == "change":
            old = movable[number % len(movable)]
            storage.set(
                ListedItem(old.item, old.parent, old.name, old.folder, old.size, f"m{number}")
            )
        elif movable and step == "move":
            old = movable[number % len(movable)]
            if parent == old.item or (old.folder and _holds(storage, old.item, parent)):
                continue
            name = f"n{len(storage.log)}"
            storage.set(ListedItem(old.item, parent, name, old.folder, old.size, old.modified))
        elif movable:
            storage.remove(movable[number % len(movable)].item)


def _holds(storage: LoggedStorage, folder: StoreItemId, item: StoreItemId) -> bool:
    current = storage.items.get(item)
    while current is not None and current.parent is not None:
        if current.parent == folder:
            return True
        current = storage.items.get(current.parent)
    return False


def test_a_computer_with_no_mark_lists_whole_once_and_then_asks_only_for_changes(
    own: OwnFile,
) -> None:
    storage = LoggedStorage.with_records()
    day = _day(storage)
    storage.put(day, "a.jsonl")
    listing = KeptListings(own, storage)

    first = listing.look([SHARED])
    storage.put(day, "b.jsonl")
    second = listing.look([SHARED])

    assert set(first.files) == {f"{RECORDS}/2030-01-07/a.jsonl"}
    assert set(second.files) == {
        f"{RECORDS}/2030-01-07/a.jsonl",
        f"{RECORDS}/2030-01-07/b.jsonl",
    }
    assert storage.whole_listings == 1
    # The second look keeps the storage's new mark, so the next one asks only for later changes.
    assert _mark(own) == str(len(storage.log))


def test_a_removed_file_leaves_the_listing(own: OwnFile) -> None:
    storage = LoggedStorage.with_records()
    day = _day(storage)
    storage.put(day, "a.jsonl")
    removed = storage.put(day, "b.jsonl")
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    storage.remove(removed)

    looked = listing.look([SHARED])

    assert set(looked.files) == {f"{RECORDS}/2030-01-07/a.jsonl"}
    assert storage.whole_listings == 1


def test_a_refused_mark_falls_back_to_one_whole_listing(own: OwnFile) -> None:
    storage = LoggedStorage.with_records()
    day = _day(storage)
    storage.put(day, "a.jsonl")
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    storage.put(day, "b.jsonl")
    storage.forgotten = len(storage.log)

    looked = listing.look([SHARED])
    storage.put(day, "c.jsonl")
    listing.look([SHARED])

    assert len(looked.files) == 2
    assert storage.whole_listings == 2


def test_a_connection_lost_halfway_through_the_changes_keeps_the_old_mark(own: OwnFile) -> None:
    storage = LoggedStorage.with_records()
    day = _day(storage)
    first = storage.put(day, "a.jsonl")
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    mark = _mark(own)
    for name in ("b", "c", "d", "e"):
        storage.put(day, f"{name}.jsonl")
    storage.set(ListedItem(first, day, "a.jsonl", folder=False, size=10, modified="t9"))
    storage.cut_after = 1

    with pytest.raises(CloudStoreUnreachableError):
        listing.look([SHARED])
    kept = _mark(own)
    storage.cut_after = None
    looked = listing.look([SHARED])

    assert kept == mark
    assert len(looked.files) == 5
    # The change of a.jsonl came on the page after the cut, and the mark kept before the cut
    # still finds it.
    assert looked.changed == {f"{RECORDS}/2030-01-07/a.jsonl"}
    assert storage.whole_listings == 1


def test_a_changed_path_stays_named_until_the_repair_settles_it(own: OwnFile) -> None:
    storage = LoggedStorage.with_records()
    day = _day(storage)
    first = storage.put(day, "a.jsonl")
    second = storage.put(day, "b.jsonl")
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    storage.set(ListedItem(first, day, "a.jsonl", folder=False, size=10, modified="t9"))
    storage.set(ListedItem(second, day, "b.jsonl", folder=False, size=10, modified="t9"))
    resolved = f"{RECORDS}/2030-01-07/a.jsonl"
    waiting = f"{RECORDS}/2030-01-07/b.jsonl"

    seen = listing.look([SHARED])
    again = listing.look([SHARED])
    listing.settle([resolved])
    settled = listing.look([SHARED])

    assert seen.changed == again.changed == {resolved, waiting}
    assert settled.changed == {waiting}


def test_a_folder_changed_elsewhere_and_then_moved_in_brings_its_older_files(
    own: OwnFile,
) -> None:
    storage = LoggedStorage.with_records()
    _day(storage)
    outside = storage.put(ELSEWHERE, "2030-01-01", folder=True)
    storage.put(outside, "z.jsonl", size=7)
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    storage.set(ListedItem(outside, ELSEWHERE, "2030-01-02", folder=True, size=0, modified="t8"))
    listing.look([SHARED])
    storage.put(storage.put(outside, "late", folder=True), "y.jsonl")
    storage.set(ListedItem(outside, FIRST_ROOT, "2030-01-02", folder=True, size=0, modified="t9"))

    looked = listing.look([SHARED])

    assert set(looked.files) == {
        f"{RECORDS}/2030-01-02/z.jsonl",
        f"{RECORDS}/2030-01-02/late/y.jsonl",
    }
    # The folder that entered is listed alone, with the folder inside it, and the records folder
    # is not listed again.
    assert storage.folder_listings == [f"{RECORDS}/2030-01-02"]
    assert storage.whole_listings == 1


def test_a_new_day_folder_is_listed_alone_and_the_records_folder_is_not(own: OwnFile) -> None:
    storage = LoggedStorage.with_records()
    monday = _day(storage)
    storage.put(monday, "a.jsonl")
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    tuesday = _day(storage, "2030-01-08")
    storage.put(tuesday, "b.jsonl")

    looked = listing.look([SHARED])

    assert set(looked.files) == {
        f"{RECORDS}/2030-01-07/a.jsonl",
        f"{RECORDS}/2030-01-08/b.jsonl",
    }
    assert storage.whole_listings == 1
    assert storage.folder_listings == [f"{RECORDS}/2030-01-08"]


def test_a_folder_created_elsewhere_in_the_account_takes_no_listing(own: OwnFile) -> None:
    storage = LoggedStorage.with_records()
    _day(storage)
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    storage.put(ELSEWHERE, "photos", folder=True)

    listing.look([SHARED])

    assert storage.whole_listings == 1
    assert not storage.folder_listings


def test_a_change_outside_the_listed_folder_keeps_no_row(own: OwnFile) -> None:
    storage = LoggedStorage.with_records()
    day = _day(storage)
    storage.put(day, "a.jsonl")
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    photos = storage.put(ELSEWHERE, "photos", folder=True)
    for number in range(3):
        storage.put(photos, f"IMG_{number}.jpg", size=4_000_000)
    storage.put(ELSEWHERE, "tax-return-2030.pdf")

    listing.look([SHARED])

    # The day folder and its file alone.
    assert _rows(own) == 2


def test_a_folder_missing_at_its_first_listing_is_listed_whole_until_it_exists(
    own: OwnFile,
) -> None:
    storage = LoggedStorage()
    listing = KeptListings(own, storage)
    empty = listing.look([SHARED])
    mark_while_missing = _mark(own)
    records = storage.put(SHARED_ID, "records", folder=True)
    day = storage.put(records, "2030-01-07", folder=True)
    storage.put(day, "a.jsonl")
    storage.put(day, "b.jsonl")

    found = listing.look([SHARED])
    listing.look([SHARED])

    assert empty.files == {}
    assert mark_while_missing is None
    assert set(found.files) == {
        f"{RECORDS}/2030-01-07/a.jsonl",
        f"{RECORDS}/2030-01-07/b.jsonl",
    }
    # One whole listing while missing and one once it exists; its mark then serves.
    assert storage.whole_listings == 2


def _remove_records(storage: LoggedStorage) -> None:
    storage.remove(FIRST_ROOT)


def _rename_records(storage: LoggedStorage) -> None:
    storage.set(
        ListedItem(FIRST_ROOT, SHARED_ID, "records-old", folder=True, size=0, modified="t9")
    )


def _move_records_away(storage: LoggedStorage) -> None:
    storage.set(ListedItem(FIRST_ROOT, ELSEWHERE, "records", folder=True, size=0, modified="t9"))


def _move_organisation_folder(storage: LoggedStorage) -> None:
    archive = storage.put(ELSEWHERE, "archive", folder=True)
    storage.set(
        ListedItem(ORGANISATION_ID, archive, "PACHA · Ridge", folder=True, size=0, modified="t9")
    )


@pytest.mark.parametrize(
    ("leave", "made_again"),
    [
        (_remove_records, True),
        (_rename_records, True),
        (_rename_records, False),
        (_move_records_away, False),
        (_move_organisation_folder, False),
    ],
    ids=[
        "removed-and-made-again",
        "renamed-while-a-new-one-is-made",
        "renamed",
        "moved-away",
        "organisation-folder-moved",
    ],
)
def test_a_records_folder_that_leaves_its_path_is_listed_whole_at_that_path(
    own: OwnFile, leave: Callable[[LoggedStorage], None], *, made_again: bool
) -> None:
    storage = LoggedStorage.with_records()
    storage.put(_day(storage), "a.jsonl")
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    leave(storage)
    if made_again:
        records = storage.put(SHARED_ID, "records", folder=True)
        storage.put(storage.put(records, "2030-01-08", folder=True), "b.jsonl")

    looked = listing.look([SHARED])

    # Before this look, the kept listing holds a.jsonl under the old folder's identifier,
    # wherever that folder went; the look gives only what lies at the path now (UC-10 main.2).
    expected = {f"{RECORDS}/2030-01-08/b.jsonl"} if made_again else set()
    assert set(looked.files) == expected
    assert storage.whole_listings == 2


class _MovingStorage(LoggedStorage):
    """Moves the entering folder away and puts another one at its path, as it is listed."""

    def list_folder(self, folder: str) -> FolderItems:
        entering = next(i for i in self.items.values() if i.name == "2030-01-02")
        self.set(
            ListedItem(entering.item, FIRST_ROOT, "2030-01-03", folder=True, size=0, modified="t9")
        )
        other = self.put(FIRST_ROOT, "2030-01-02", folder=True)
        self.put(other, "y.jsonl")
        return super().list_folder(folder)


def test_another_folder_at_the_path_of_an_entering_one_falls_back_to_a_whole_listing(
    own: OwnFile,
) -> None:
    storage = _MovingStorage.with_records()
    outside = storage.put(ELSEWHERE, "2030-01-02", folder=True)
    storage.put(outside, "z.jsonl")
    listing = KeptListings(own, storage)
    listing.look([SHARED])
    storage.set(ListedItem(outside, FIRST_ROOT, "2030-01-02", folder=True, size=0, modified="t"))

    looked = listing.look([SHARED])

    assert {path: file.size for path, file in looked.files.items()} == storage.files()
    assert storage.whole_listings == 2
