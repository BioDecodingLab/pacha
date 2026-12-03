r"""Join a store's POSIX path to a folder of Windows, macOS or Linux, as each system reads it.

The node runs Linux, so each test hands the functions a pure path of the system it checks, such
as PureWindowsPath("C:\Users\greta\PACHA\store"). Every folder and file name is invented.
"""

from pathlib import PurePath, PurePosixPath, PureWindowsPath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.shared_kernel.paths import inside, joined

FILE = PurePosixPath("CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG")
WINDOWS_STORE = PureWindowsPath("C:\\Users\\greta\\PACHA\\store")
MAC_STORE = PurePosixPath("/Users/greta/Library/PACHA/store")
LINUX_STORE = PurePosixPath("/home/greta/.local/share/PACHA/store")
STORES = [
    pytest.param(WINDOWS_STORE, id="Windows"),
    pytest.param(MAC_STORE, id="macOS"),
    pytest.param(LINUX_STORE, id="Linux"),
]


@pytest.mark.parametrize(
    ("store", "place"),
    [
        pytest.param(
            WINDOWS_STORE,
            "C:\\Users\\greta\\PACHA\\store\\CAM03_R4\\DCIM\\100MEDIA\\IMG_0042.JPG",
            id="Windows",
        ),
        pytest.param(
            MAC_STORE,
            "/Users/greta/Library/PACHA/store/CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG",
            id="macOS",
        ),
    ],
)
def test_a_store_path_reaches_its_file_in_the_store_of_each_system(
    store: PurePath, place: str
) -> None:
    found = joined(store, str(FILE))

    assert str(found) == place
    assert type(found) is type(store)


@pytest.mark.parametrize("store", STORES)
def test_a_path_inside_the_store_is_kept(store: PurePath) -> None:
    found = inside(store, FILE)

    assert found == joined(store, FILE)
    assert found.relative_to(store).parts == FILE.parts


@pytest.mark.parametrize("store", STORES)
@pytest.mark.parametrize(
    "path",
    [
        pytest.param("/etc/passwd", id="an absolute path"),
        pytest.param("CAM03_R4/../../notes.txt", id="a climb with «..»"),
    ],
)
def test_a_path_that_leaves_the_store_on_every_system_is_refused(
    store: PurePath, path: str
) -> None:
    with pytest.raises(ValueError, match="leaves the folder"):
        inside(store, path)


# A folder at a root, such as a card mounted as drive E:, holds the place of every absolute path
# of its system, so only the check for an absolute path refuses one there.
@pytest.mark.parametrize(
    ("folder", "path"),
    [
        pytest.param(
            PureWindowsPath("E:\\"), "/CAM03_R4/DCIM/100MEDIA/IMG_0042.JPG", id="Windows drive"
        ),
        pytest.param(PurePosixPath("/"), "/etc/passwd", id="macOS and Linux root"),
    ],
)
def test_an_absolute_path_is_refused_in_a_folder_at_a_root(folder: PurePath, path: str) -> None:
    with pytest.raises(ValueError, match="leaves the folder"):
        inside(folder, path)


# Linux and macOS read «\» and «:» as parts of one name, so these paths stay in the store there.
# Windows reads «\» as a separator and «D:» as a drive, so they leave its store.
@pytest.mark.parametrize(
    "path",
    [
        pytest.param("CAM03_R4/..\\..\\notes.txt", id="a climb with «..\\»"),
        pytest.param("D:notes.txt", id="a drive"),
        pytest.param("CAM03_R4/C:\\Windows\\notes.txt", id="an absolute Windows path"),
    ],
)
def test_a_path_that_leaves_only_the_windows_store_is_refused_there_and_kept_elsewhere(
    path: str,
) -> None:
    kept = [inside(store, path).relative_to(store) for store in (MAC_STORE, LINUX_STORE)]

    with pytest.raises(ValueError, match="leaves the folder"):
        inside(WINDOWS_STORE, path)
    assert kept == [PurePosixPath(path)] * 2


# A camera names its folders and files with letters, digits, «_» and «.», as DCIM/100MEDIA does.
_NAME = st.from_regex(r"[A-Za-z0-9_]{1,8}(\.[A-Za-z0-9]{1,4})?", fullmatch=True)


@given(parts=st.lists(_NAME, min_size=1, max_size=5))
def test_every_camera_path_stays_in_the_store_of_each_system(parts: list[str]) -> None:
    path = PurePosixPath(*parts)

    places = [inside(store, path) for store in (WINDOWS_STORE, MAC_STORE, LINUX_STORE)]

    assert [place.parts[-len(parts) :] for place in places] == [tuple(parts)] * 3
