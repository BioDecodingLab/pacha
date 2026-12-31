"""The folder's two pure rules hold for any records in any order: the offer and the requirement."""

import random
import uuid
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from pacha.desktop_shell.domain import Version
from pacha.desktop_shell.releases import EVERY_PACKAGE, ReleaseFolder
from pacha.shared_kernel.enumerations import TaskKind
from pacha.shared_kernel.identifiers import PersonId, StorageAccountId, TaskId
from pacha.shared_kernel.work import HardwareUse, TaskProgress
from tests.support.releases import FakeReleaseFiles, InventedReleaseKey, release

_ACCOUNT = StorageAccountId("alba.ferrer@example.org")
_SMALL = st.integers(min_value=0, max_value=12)
_VERSIONS = st.builds(Version, _SMALL, _SMALL, _SMALL)
_PAIRS = st.lists(st.tuples(_VERSIONS, _VERSIONS), max_size=6)


class _NoWork:
    """Background work that the two rules never reach, since only a download starts a report."""

    def start(
        self,
        kind: TaskKind,
        person: PersonId,
        units_total: int | None,
        hardware: HardwareUse = HardwareUse.NONE,
        *,
        works_on: uuid.UUID | None = None,
    ) -> TaskProgress:
        raise AssertionError(kind, person, units_total, hardware, works_on)

    def resume(self, task: TaskId, *, waits: bool = False) -> TaskProgress:
        raise AssertionError(task, waits)

    def retried(self, kind: TaskKind) -> list[TaskId]:
        raise AssertionError(kind)

    def holds(self, task: TaskId) -> bool:
        raise AssertionError(task)

    def is_stopping(self, task: TaskId) -> bool:
        raise AssertionError(task)

    def is_cancelled(self, task: TaskId) -> bool:
        raise AssertionError(task)

    def is_failed(self, task: TaskId) -> bool:
        raise AssertionError(task)


def _folder(files: FakeReleaseFiles, running: Version) -> ReleaseFolder:
    return ReleaseFolder(
        files,
        InventedReleaseKey(),
        _NoWork(),
        Path("unused"),
        running,
        package_suffix=EVERY_PACKAGE,
    )


def _files_of(pairs: list[tuple[Version, Version]]) -> FakeReleaseFiles:
    files = FakeReleaseFiles()
    for version, needs in pairs:
        made = release(str(version), store_needs=str(needs))
        files.records.append(made.file)
        files.accounts.setdefault(_ACCOUNT, []).append(made.file)
    return files


@settings(deadline=None)
@given(pairs=_PAIRS, running=_VERSIONS)
def test_the_offer_is_the_newest_record_when_it_is_newer_than_the_running_version(
    pairs: list[tuple[Version, Version]], running: Version
) -> None:
    offered = _folder(_files_of(pairs), running).newer_version()

    newest = max((version for version, _ in pairs), default=None)
    if newest is None or newest <= running:
        assert offered is None
    else:
        assert offered is not None
        assert offered.version == newest


@settings(deadline=None)
@given(pairs=_PAIRS, running=_VERSIONS, seed=st.randoms(use_true_random=False))
def test_the_offer_and_the_requirement_do_not_depend_on_the_order_of_the_files(
    pairs: list[tuple[Version, Version]], running: Version, seed: random.Random
) -> None:
    files = _files_of(pairs)
    shuffled = _files_of(pairs)
    seed.shuffle(shuffled.records)
    seed.shuffle(shuffled.accounts.get(_ACCOUNT, []))

    first, second = _folder(files, running), _folder(shuffled, running)

    assert first.newer_version() == second.newer_version()
    assert first.required_version(_ACCOUNT) == second.required_version(_ACCOUNT)


@settings(deadline=None)
@given(pairs=_PAIRS, running=_VERSIONS)
def test_the_requirement_is_the_highest_version_that_a_record_names_or_the_running_one(
    pairs: list[tuple[Version, Version]], running: Version
) -> None:
    required = _folder(_files_of(pairs), running).required_version(_ACCOUNT)

    expected = max((needs for _, needs in pairs), default=running)
    assert Version.parse(required) == expected
