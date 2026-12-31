"""The destination adapter writes a package whole or not at all, and locks it with a password.

A package reaches the destination through a hidden folder that takes its name once complete, so a
full drive or a stop leaves nothing (UC-11 E6, B1 of export_package). A package that carries exact
places or the files of media showing people is locked with AES-256-GCM under the coordinator's
password, in chunks that a person cannot cut or reorder unseen (UC-11 E2.2; D-951, D-1005).
"""

import dataclasses
import errno
import json
import shutil
import struct
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.publication import destination
from pacha.publication.destination import (
    DEFAULT_COST,
    LOCKED_SUFFIX,
    SIDECAR,
    FolderDestination,
    PackageLock,
    ScryptCost,
    derive_key,
    key_for,
    lock_file,
    read_cost,
    read_locked,
    read_salt,
)
from pacha.publication.domain import ExportDestination
from pacha.publication.package import Mark, marks_of
from pacha.publication.staging import StagedExport, Staging
from pacha.shared_kernel.dtos import ExportRequest
from pacha.shared_kernel.enumerations import SamplingDesign
from tests.support.package_sources import METADATA, request, sources

PASSWORD = "an invented password"  # noqa: S105  # A test value, never a secret.
SALT = bytes(range(16))
KEY = derive_key(PASSWORD, SALT, DEFAULT_COST)
"""The key that the tests of the chunks lock with; scrypt is slow on purpose, so it runs once."""


class _Usage(NamedTuple):
    """The answer of ``shutil.disk_usage``, which the tests give a free space of their own."""

    total: int
    used: int
    free: int


@contextmanager
def _staged(
    tmp_path: Path,
    asked: ExportRequest,
    designs: tuple[SamplingDesign, ...] = (SamplingDesign.SIMPLE_RANDOM,),
) -> Iterator[tuple[FolderDestination, StagedExport]]:
    """Stage one package for each design, and give the destination that reads them."""
    staging = Staging(tmp_path / "staging")
    with staging.export_for(asked) as export:
        for design in designs:
            export.add(sources(design=design), METADATA)
        yield FolderDestination(staging), export


def _entries(folder: Path) -> list[str]:
    """Name what a folder holds, hidden folders too."""
    return sorted(path.name for path in folder.iterdir()) if folder.exists() else []


def test_a_package_that_needs_no_lock_takes_its_name_and_its_sidecar(tmp_path: Path) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out))

    with _staged(tmp_path, asked) as (written, export):
        written.write_package(asked)
        package = export.packages[0]

    assert _entries(out) == [package.name]
    sidecar = json.loads((out / package.name / SIDECAR).read_text(encoding="utf-8"))
    assert sidecar == {
        "name": package.name,
        "design": "simpleRandom",
        "validated_against": "Camtrap DP 1.0.2",
        "locked": False,
        "marks": [],
    }
    assert (out / package.name / "datapackage.json").is_file()
    listed = written.packages_at(ExportDestination(str(out)))[0]
    assert (listed.name, listed.design, listed.locked) == (
        package.name,
        SamplingDesign.SIMPLE_RANDOM,
        False,
    )


def test_a_second_export_of_the_same_package_keeps_the_first(tmp_path: Path) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out))

    for _ in range(2):
        with _staged(tmp_path, asked) as (written, _):
            written.write_package(asked)

    assert len(_entries(out)) == 2
    assert _entries(out)[1].endswith("-2")


def test_a_destination_folder_that_does_not_exist_yet_is_made_with_its_parents(
    tmp_path: Path,
) -> None:
    out = tmp_path / "drive" / "exports" / "2025"
    asked = request(destination=str(out))

    with _staged(tmp_path, asked) as (written, export):
        written.write_package(asked)
        package = export.packages[0]

    assert _entries(out) == [package.name]


def test_a_copy_that_fails_before_it_makes_its_folder_gives_the_drives_own_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out))

    def fails_at_once(*_: object, **__: object) -> None:
        raise OSError(errno.ENOSPC, "the drive is full")

    with _staged(tmp_path, asked) as (written, _):
        monkeypatch.setattr(shutil, "copytree", fails_at_once)

        with pytest.raises(OSError, match="full"):
            written.write_package(asked)

    assert _entries(out) == []


def test_a_destination_without_room_gets_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out))
    monkeypatch.setattr(shutil, "disk_usage", lambda _: _Usage(10, 10, 0))

    with (
        _staged(tmp_path, asked) as (written, _),
        pytest.raises(OSError, match=r"has 0\.0 GB free and the package needs 0\.0 GB") as refused,
    ):
        written.write_package(asked)

    assert refused.value.errno == errno.ENOSPC
    assert _entries(out) == []


def test_a_stop_in_the_middle_of_the_copy_leaves_no_package_and_no_hidden_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out))
    copy = shutil.copytree
    copies: list[Path] = []

    def stops_at_the_second(source: Path, target: Path) -> Path:
        copies.append(target)
        if len(copies) == 2:
            Path(target).mkdir()
            raise OSError(errno.EIO, "the drive was pulled out")
        return copy(source, target)

    monkeypatch.setattr(shutil, "copytree", stops_at_the_second)
    designs = (SamplingDesign.SIMPLE_RANDOM, SamplingDesign.OPPORTUNISTIC)

    with _staged(tmp_path, asked, designs) as (written, _), pytest.raises(OSError, match="pulled"):
        written.write_package(asked)

    assert len(copies) == 2
    assert _entries(out) == []


def test_a_package_that_carries_people_is_copied_locked_and_waits_for_its_mark(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out), people_files=True, password=PASSWORD)

    with _staged(tmp_path, asked) as (written, export):
        written.write_package(asked)
        package = export.packages[0]
        waiting = _entries(out)
        copied = sorted(path.name for path in (out / waiting[0]).iterdir())
        written.lock_package(asked)
        staged_names = sorted(path.name for path in package.folder.iterdir())

    assert waiting == [f".{package.name}.partial"]
    assert copied == sorted(f"{name}{LOCKED_SUFFIX}" for name in staged_names)
    (locked,) = _entries(out)
    assert locked == f"{package.name}-interno-personas"
    held = sorted(path.name for path in (out / locked).iterdir())
    assert held == sorted([SIDECAR, *copied])
    sidecar = json.loads((out / locked / SIDECAR).read_text(encoding="utf-8"))
    assert (sidecar["locked"], sidecar["marks"]) == (True, [Mark.PEOPLE.value])


def test_a_locked_file_opens_with_its_password_and_with_no_other(tmp_path: Path) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out), exact_places=True, password=PASSWORD)

    with _staged(tmp_path, asked) as (written, export):
        written.write_package(asked)
        written.lock_package(asked)
        package = export.packages[0]
        plain = (package.folder / "deployments.csv").read_bytes()

    (locked,) = _entries(out)
    assert locked == f"{package.name}-interno-coordenadas-exactas"
    path = out / locked / f"deployments.csv{LOCKED_SUFFIX}"
    key = key_for(path, PASSWORD)
    assert read_locked(path, key) == plain
    assert read_cost(path) == DEFAULT_COST
    assert plain not in path.read_bytes()
    with pytest.raises(ValueError, match="another password"):
        read_locked(path, derive_key("another password", read_salt(path), read_cost(path)))


def test_both_marks_name_the_folder_once_each(tmp_path: Path) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out), people_files=True, exact_places=True, password=PASSWORD)

    with _staged(tmp_path, asked) as (written, export):
        written.write_package(asked)
        written.lock_package(asked)
        package = export.packages[0]

    assert marks_of(asked) == (Mark.PEOPLE, Mark.EXACT_PLACES)
    assert _entries(out) == [f"{package.name}-interno-personas-coordenadas-exactas"]


def test_a_package_that_needs_a_lock_is_refused_without_a_password_before_anything_is_copied(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out), exact_places=True)

    with _staged(tmp_path, asked) as (written, _), pytest.raises(ValueError, match="password"):
        written.write_package(asked)

    assert _entries(out) == []


def test_a_drive_that_fills_while_the_files_are_locked_keeps_no_hidden_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out), people_files=True, password=PASSWORD)
    lock = destination.lock_file
    locked: list[Path] = []

    def fills_at_the_fifth(
        source: Path, target: Path, key: bytes, salt: bytes, *, cost: ScryptCost
    ) -> None:
        locked.append(target)
        if len(locked) == 5:
            raise OSError(errno.ENOSPC, "the drive is full")
        lock(source, target, key, salt, cost=cost)

    monkeypatch.setattr(destination, "lock_file", fills_at_the_fifth)
    designs = (SamplingDesign.SIMPLE_RANDOM, SamplingDesign.OPPORTUNISTIC)

    with _staged(tmp_path, asked, designs) as (written, _), pytest.raises(OSError, match="full"):
        written.write_package(asked)

    assert len(locked) == 5
    assert _entries(out) == []


def test_a_package_that_cannot_take_its_name_removes_the_package_finished_before_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out))
    sidecars: list[Path] = []

    def fills_at_the_second(self: Path, data: str, *_: object, **__: object) -> int:
        if self.name == SIDECAR:
            sidecars.append(self)
            if len(sidecars) == 2:
                raise OSError(errno.ENOSPC, "the drive is full")
        # The destination writes its text as UTF-8, so the stand-in writes the same bytes.
        return self.write_bytes(data.encode())

    monkeypatch.setattr(Path, "write_text", fills_at_the_second)
    designs = (SamplingDesign.SIMPLE_RANDOM, SamplingDesign.OPPORTUNISTIC)

    with _staged(tmp_path, asked, designs) as (written, _), pytest.raises(OSError, match="full"):
        written.write_package(asked)

    assert len(sidecars) == 2
    assert _entries(out) == []


@pytest.mark.parametrize("locked", [False, True])
def test_a_destination_with_exactly_the_room_takes_the_package_and_one_byte_less_does_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, locked: bool
) -> None:
    out = tmp_path / "out"
    extra = {"people_files": True, "password": PASSWORD} if locked else {}
    asked = request(destination=str(out), **extra)
    with _staged(tmp_path, asked) as (written, _):
        # The room that the package takes is what the destination holds after a plain write,
        # whichever way the size check counts it. The sidecar comes after the check.
        written.write_package(asked)
        written.lock_package(asked)
        (folder,) = _entries(out)
        held = sum(
            path.stat().st_size
            for path in (out / folder).iterdir()
            if path.is_file() and path.name != SIDECAR
        )
        shutil.rmtree(out)
        monkeypatch.setattr(shutil, "disk_usage", lambda _: _Usage(0, 0, held))

        written.write_package(asked)

        written.lock_package(asked)
        assert len(_entries(out)) == 1
        shutil.rmtree(out)
        monkeypatch.setattr(shutil, "disk_usage", lambda _: _Usage(0, 0, held - 1))
        with pytest.raises(OSError, match="free"):
            written.write_package(asked)


def test_a_hidden_folder_that_an_earlier_stop_left_is_replaced_not_mixed_in(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out))
    with _staged(tmp_path, asked) as (written, export):
        stale = out / f".{export.packages[0].name}.partial"
        stale.mkdir(parents=True)
        (stale / "left-over.csv").write_text("a,b\n", encoding="utf-8")

        written.write_package(asked)

    (package,) = _entries(out)
    assert not (out / package / "left-over.csv").exists()
    assert (out / package / "datapackage.json").is_file()


def test_the_analysis_files_of_a_folder_are_none_while_no_operation_writes_any(
    tmp_path: Path,
) -> None:
    asked = request(destination=str(tmp_path))

    with _staged(tmp_path, asked) as (written, _):
        assert len(written.analysis_files_at(ExportDestination(str(tmp_path)))) == 0


def _locked(plain: bytes, chunk: int, folder: Path) -> tuple[Path, bytes]:
    """Lock bytes into a file of the folder with a fixed key, and give the file and the key."""
    source, target = folder / "plain", folder / "locked"
    source.write_bytes(plain)
    lock_file(source, target, KEY, SALT, cost=DEFAULT_COST, chunk_size=chunk)
    return target, KEY


@contextmanager
def _folder() -> Iterator[Path]:
    """Give a folder of one example, since Hypothesis runs many examples in one test."""
    with tempfile.TemporaryDirectory() as name:
        yield Path(name)


SIZES = st.integers(min_value=1, max_value=9)
CONTENT = st.binary(max_size=60)


@settings(deadline=None, max_examples=60)
@given(plain=CONTENT, chunk=SIZES)
def test_a_file_of_any_length_reads_back_whatever_the_chunk_boundaries(
    plain: bytes, chunk: int
) -> None:
    with _folder() as folder:
        target, key = _locked(plain, chunk, folder)

        assert read_locked(target, key) == plain


@settings(deadline=None, max_examples=60)
@given(plain=st.binary(min_size=10, max_size=60), chunk=st.integers(min_value=1, max_value=4))
def test_a_file_cut_at_a_chunk_boundary_is_refused(plain: bytes, chunk: int) -> None:
    with _folder() as folder:
        target, key = _locked(plain, chunk, folder)
        content = target.read_bytes()
        # The last chunk holds `len(plain) % chunk` bytes, or a whole chunk when it divides evenly.
        last = (len(plain) % chunk or chunk) + 16
        target.write_bytes(content[:-last])

        with pytest.raises(ValueError, match="cut short"):
            read_locked(target, key)


@settings(deadline=None, max_examples=60)
@given(plain=st.binary(min_size=4, max_size=60), chunk=st.integers(min_value=1, max_value=2))
def test_two_chunks_swapped_are_refused(plain: bytes, chunk: int) -> None:
    with _folder() as folder:
        target, key = _locked(plain, chunk, folder)
        content = bytearray(target.read_bytes())
        # The last chunk may be shorter than the others, so the sealed bytes are the plain bytes
        # and one tag for each chunk.
        header = len(content) - (len(plain) + ((len(plain) + chunk - 1) // chunk) * 16)
        sealed = chunk + 16
        first = bytes(content[header : header + sealed])
        second = bytes(content[header + sealed : header + 2 * sealed])
        if first == second:  # Equal chunks swap into the same file; nothing changed to refuse.
            return
        content[header : header + 2 * sealed] = second + first
        target.write_bytes(bytes(content))

        with pytest.raises(ValueError, match="damaged"):
            read_locked(target, key)


def test_a_file_longer_than_a_header_or_cut_inside_one_is_no_locked_file(tmp_path: Path) -> None:
    long = tmp_path / "long.csv"
    long.write_bytes(b"a,b\n1,2\n" * 40)
    locked, _ = _locked(b"abc", 2, tmp_path)
    cut = tmp_path / "cut"
    # The first bytes are the magic of a locked file, but the header ends before its end.
    cut.write_bytes(locked.read_bytes()[:20])

    with pytest.raises(ValueError, match="no locked file"):
        read_salt(long)
    with pytest.raises(ValueError, match="no locked file"):
        read_salt(cut)


def test_a_file_that_is_no_locked_file_of_pacha_is_refused(tmp_path: Path) -> None:
    plain = tmp_path / "plain.csv"
    plain.write_text("a,b\n1,2\n", encoding="utf-8")

    with pytest.raises(ValueError, match="no locked file"):
        read_salt(plain)
    with pytest.raises(ValueError, match="no locked file"):
        read_locked(plain, derive_key(PASSWORD, SALT, DEFAULT_COST))


def test_an_empty_file_locks_into_one_sealed_chunk_and_reads_back_empty(tmp_path: Path) -> None:
    target, key = _locked(b"", 4, tmp_path)

    assert read_locked(target, key) == b""
    assert read_salt(target) == SALT


def test_each_file_draws_a_nonce_prefix_of_eight_bytes_so_that_a_large_package_shares_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sizes: list[int] = []

    def draw(size: int) -> bytes:
        sizes.append(size)
        return bytes(size)

    monkeypatch.setattr(destination, "os", SimpleNamespace(urandom=draw))

    target, key = _locked(b"abc", 2, tmp_path)

    assert sizes == [8]
    assert read_locked(target, key) == b"abc"


def test_each_package_draws_a_salt_of_its_own_so_that_one_password_gives_each_its_own_key(
    tmp_path: Path,
) -> None:
    out = tmp_path / "out"
    asked = request(destination=str(out), exact_places=True, password=PASSWORD)
    designs = (SamplingDesign.SIMPLE_RANDOM, SamplingDesign.OPPORTUNISTIC)

    with _staged(tmp_path, asked, designs) as (written, _):
        written.write_package(asked)
        written.lock_package(asked)

    first, second = (
        read_salt(path) for path in sorted(out.glob(f"*/deployments.csv{LOCKED_SUFFIX}"))
    )
    assert first != second
    assert len(first) == len(second) == 16


def test_a_locked_file_names_the_cost_of_its_key_so_that_it_stays_readable_when_the_cost_changes(
    tmp_path: Path,
) -> None:
    cheaper = ScryptCost(n=2**4, r=8, p=1)
    source, target = tmp_path / "plain", tmp_path / "locked"
    source.write_bytes(b"an invented table")
    lock_file(source, target, derive_key(PASSWORD, SALT, cheaper), SALT, cost=cheaper)

    assert read_cost(target) == cheaper
    assert read_locked(target, key_for(target, PASSWORD)) == b"an invented table"
    # The key of the default cost is another key, so a reader that ignored the header fails.
    with pytest.raises(ValueError, match="another password"):
        read_locked(target, derive_key(PASSWORD, SALT, DEFAULT_COST))


def _named_cost(target: Path, cost: tuple[int, int, int]) -> None:
    """Write a cost into the header of the file that ``_locked`` made of three bytes in 2 chunks.

    The cost is the header's last twelve bytes, and the sealed chunks follow: three plain bytes
    and one tag of 16 bytes for each of the two chunks.
    """
    content = bytearray(target.read_bytes())
    header_end = len(content) - (3 + 2 * 16)
    content[header_end - 12 : header_end] = struct.pack(">III", *cost)
    target.write_bytes(bytes(content))


def test_a_header_at_the_limit_of_work_is_read(tmp_path: Path) -> None:
    target, _ = _locked(b"abc", 2, tmp_path)
    _named_cost(target, (2**20, 8, 2))

    assert read_cost(target) == ScryptCost(2**20, 8, 2)


def test_a_header_that_asks_for_more_work_than_the_limit_is_refused_before_scrypt_runs(
    tmp_path: Path,
) -> None:
    target, _ = _locked(b"abc", 2, tmp_path)
    _named_cost(target, (2**30, 8, 1))

    with pytest.raises(ValueError, match="never wrote"):
        key_for(target, PASSWORD)


@pytest.mark.parametrize(
    ("n", "r", "p"),
    [
        pytest.param(0, 8, 1, id="no cost"),
        pytest.param(2**15, 0, 1, id="no block size"),
        pytest.param(2**15, 8, 0, id="no parallelism"),
        pytest.param(2**21, 8, 2, id="one step above the limit of work"),
    ],
)
def test_a_cost_that_pacha_never_wrote_is_refused(n: int, r: int, p: int) -> None:
    with pytest.raises(ValueError, match="never wrote"):
        ScryptCost(n, r, p)


@pytest.mark.parametrize(
    ("locks", "failure"),
    # One lock for two packages, and a lock whose key the cipher refuses at the first file.
    [(1, "need a lock each"), (2, "AESGCM key")],
    ids=["too few locks", "a copy that fails with no OSError"],
)
def test_a_locked_write_that_cannot_lock_every_package_leaves_nothing(
    tmp_path: Path, locks: int, failure: str
) -> None:
    out = tmp_path / "out"
    password = "an invented password"  # noqa: S105  # Invented for the locked package.
    asked = request(destination=str(out), exact_places=True, password=password)
    good = PackageLock.of_password(password)
    broken = dataclasses.replace(good, key=b"short")
    passed = (good,) if locks == 1 else (good, broken)
    designs = (SamplingDesign.SIMPLE_RANDOM, SamplingDesign.OPPORTUNISTIC)

    with (
        _staged(tmp_path, asked, designs) as (written, _),
        pytest.raises(ValueError, match=failure),
    ):
        written.write_package(asked, passed)

    assert _entries(out) == []
