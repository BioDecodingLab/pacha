"""The rules of the acts that set damaged media aside (UC-02 E1, E14; UC-50 V5)."""

import itertools

import pytest

from pacha.media.repairs import fails_to_open, is_cancelled_photo_transfer, is_gone
from pacha.shared_kernel.enumerations import FileState, TaskKind, TaskState


@pytest.mark.parametrize("state", list(FileState))
@pytest.mark.parametrize("opens", [True, False])
def test_only_an_available_file_that_does_not_open_fails_and_only_it_is_read(
    state: FileState, *, opens: bool
) -> None:
    reads: list[FileState] = []

    def read() -> bool:
        reads.append(state)
        return opens

    assert fails_to_open(state, read) is (state is FileState.AVAILABLE and not opens)
    assert bool(reads) is (state is FileState.AVAILABLE)


@pytest.mark.parametrize("state", list(FileState))
def test_a_file_in_papelera_or_erased_is_gone(state: FileState) -> None:
    gone = state in {FileState.IN_THE_RECYCLE_BIN, FileState.ERASED}

    assert is_gone(state) is gone


@pytest.mark.parametrize(
    ("kind", "state"), list(itertools.product(TaskKind, TaskState)), ids=lambda value: value.value
)
def test_only_a_cancelled_upload_or_download_starts_again(kind: TaskKind, state: TaskState) -> None:
    expected = kind in {TaskKind.UPLOAD, TaskKind.DOWNLOAD} and state is TaskState.CANCELLED

    assert is_cancelled_photo_transfer(kind, state) is expected
