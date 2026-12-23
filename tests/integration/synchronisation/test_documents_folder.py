"""A new file in her Documents folder never replaces another, over the real disk (D-929)."""

from pathlib import Path

import pytest

from pacha.shared_kernel.record_files import PARTIAL_SUFFIX
from pacha.synchronisation.adapters.documents_folder import OsDocumentsFolder

_NAME = "PACHA - respuestas por enviar 2030-01-07.jsonl"


def test_a_new_file_takes_the_next_free_name_and_every_earlier_file_stays(tmp_path: Path) -> None:
    documents = tmp_path / "Documentos"
    folder = OsDocumentsFolder(lambda: documents)

    paths = [folder.keep_new(_NAME, content) for content in (b"first", b"second", b"third")]

    stem = "PACHA - respuestas por enviar 2030-01-07"
    assert [path.name for path in paths] == [_NAME, f"{stem} (2).jsonl", f"{stem} (3).jsonl"]
    assert [path.read_bytes() for path in paths] == [b"first", b"second", b"third"]
    assert sorted(documents.iterdir()) == sorted(paths)


def test_a_file_that_the_disk_refuses_leaves_nothing_and_harms_no_earlier_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = OsDocumentsFolder(lambda: tmp_path)
    earlier = folder.keep_new(_NAME, b"first")

    def cut(path: Path, content: bytes) -> None:
        path.with_name(path.name + PARTIAL_SUFFIX).write_bytes(content[:3])
        message = "no space left on the device"
        raise OSError(message)

    monkeypatch.setattr("pacha.synchronisation.adapters.documents_folder.save_whole", cut)

    with pytest.raises(OSError, match="no space left"):
        folder.keep_new(_NAME, b"second")

    assert list(tmp_path.iterdir()) == [earlier]
    assert earlier.read_bytes() == b"first"
