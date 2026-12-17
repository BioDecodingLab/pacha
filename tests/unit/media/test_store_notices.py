"""The notice that each finding of the check of the cloud store gives, on values (UC-10 E20, E24).

The window words each kind in Spanish from the keys of the notice's text, so these tests fix the
text key by key. Every medium and file here is invented.
"""

import json
import uuid

from pacha.media.store_notices import NOTICE_OF, PhotoName, notice_of
from pacha.media.store_rules import Finding, StoreProblem
from pacha.shared_kernel.enumerations import FolderKind, NoticeKind
from pacha.shared_kernel.identifiers import MediaId

MEDIUM = MediaId(uuid.UUID(int=4100))
SINCE = "2026-12-01T10:00:00+00:00"
PHOTO = PhotoName("IMG_0003.JPG", "CAM03_R1")
SHARED = FolderKind.SHARED_FOLDER
COORDINATORS = FolderKind.COORDINATORS_FOLDER


def _text(notice_text: str) -> dict[str, str]:
    keys: dict[str, str] = json.loads(notice_text)
    return keys


def test_a_missing_medium_names_its_photo_its_card_and_its_folder() -> None:
    finding = Finding(StoreProblem.MISSING, SHARED, str(MEDIUM), MEDIUM)

    notice = notice_of(str(MEDIUM), finding, SINCE, PHOTO)

    assert notice.kind is NoticeKind.MEDIUM_MISSING_OR_ALTERED
    assert _text(notice.text) == {
        "problem": "Missing",
        "folder": "SharedFolder",
        "name": str(MEDIUM),
        "file": "IMG_0003.JPG",
        "card": "CAM03_R1",
    }


def test_an_altered_medium_names_the_file_that_the_store_holds() -> None:
    finding = Finding(StoreProblem.ALTERED, COORDINATORS, "CAM03_R1/IMG_0003.JPG", MEDIUM)

    notice = notice_of(str(MEDIUM), finding, SINCE, PHOTO)

    assert notice.kind is NoticeKind.MEDIUM_MISSING_OR_ALTERED
    assert _text(notice.text) == {
        "problem": "Altered",
        "folder": "CoordinatorsFolder",
        "name": "CAM03_R1/IMG_0003.JPG",
        "file": "IMG_0003.JPG",
        "card": "CAM03_R1",
    }


def test_a_planted_file_names_its_folder_and_its_name_and_no_photo() -> None:
    finding = Finding(StoreProblem.PLANTED, SHARED, "puma.jpg", None)

    notice = notice_of("SharedFolder|puma.jpg", finding, SINCE, None)

    assert notice.kind is NoticeKind.UNIMPORTED_FILE
    assert _text(notice.text) == {
        "problem": "Planted",
        "folder": "SharedFolder",
        "name": "puma.jpg",
    }


def test_a_deleted_file_that_came_back_is_a_copy_that_pacha_removed() -> None:
    finding = Finding(StoreProblem.ERASED_AGAIN, SHARED, str(MEDIUM), MEDIUM)

    notice = notice_of("SharedFolder|" + str(MEDIUM), finding, SINCE, PHOTO)

    assert notice.kind is NoticeKind.COPY_REMOVED
    assert _text(notice.text)["problem"] == "ErasedAgain"
    assert _text(notice.text)["file"] == "IMG_0003.JPG"


def test_a_photo_whose_card_has_no_row_names_no_card() -> None:
    finding = Finding(StoreProblem.ALTERED, SHARED, str(MEDIUM), MEDIUM)

    notice = notice_of(str(MEDIUM), finding, SINCE, PhotoName("IMG_0009.JPG", None))

    assert "card" not in _text(notice.text)
    assert _text(notice.text)["file"] == "IMG_0009.JPG"


def test_every_problem_of_the_check_has_a_kind_of_notice() -> None:
    assert set(NOTICE_OF) == set(StoreProblem)


def test_a_problem_that_returns_after_the_medium_was_verified_starts_another_occasion() -> None:
    finding = Finding(StoreProblem.ALTERED, SHARED, str(MEDIUM), MEDIUM)

    first = notice_of(str(MEDIUM), finding, SINCE, PHOTO)
    later = notice_of(str(MEDIUM), finding, "2026-12-08T10:00:00+00:00", PHOTO)

    assert first.occasion != later.occasion


def test_a_missing_and_an_altered_file_of_one_medium_are_two_findings() -> None:
    missing = Finding(StoreProblem.MISSING, SHARED, str(MEDIUM), MEDIUM)
    altered = Finding(StoreProblem.ALTERED, SHARED, str(MEDIUM), MEDIUM)

    one = notice_of(str(MEDIUM), missing, SINCE, PHOTO)
    other = notice_of(str(MEDIUM), altered, SINCE, PHOTO)

    assert one.occasion != other.occasion


def test_a_planted_file_in_each_folder_is_two_findings() -> None:
    shared = Finding(StoreProblem.PLANTED, SHARED, "puma.jpg", None)
    coordinators = Finding(StoreProblem.PLANTED, COORDINATORS, "puma.jpg", None)

    one = notice_of("SharedFolder|puma.jpg", shared, SINCE, None)
    other = notice_of("CoordinatorsFolder|puma.jpg", coordinators, SINCE, None)

    assert one.occasion != other.occasion
