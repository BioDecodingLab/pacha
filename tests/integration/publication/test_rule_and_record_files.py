"""The views that an export's release record reads: the rule in force and the files accepted.

The record names what the packages were built from, so a rule that a newer one replaced and a
file that the arrival check refused must not appear in it (D-587, D-1098, D-601).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import ConsensusRuleView, OwnerFile, RecordFileView
from tests.support.module_files import ModuleFiles

ORGANISATION = uuid.UUID(int=900)
SIGNED = dt.datetime(2025, 1, 1, tzinfo=dt.UTC)


def _rule(files: ModuleFiles, number: int, *, in_force: bool) -> None:
    files.arrange(
        Module.ANNOTATION,
        "consensus_rule",
        {
            "number": number,
            "organisation": ORGANISATION,
            "organisation_ruled": ORGANISATION if in_force else None,
            "in_force": Interval(SIGNED, None if in_force else SIGNED),
        },
    )


def test_the_version_in_force_is_the_one_that_no_newer_version_replaced(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    _rule(files, 6, in_force=False)
    _rule(files, 7, in_force=True)

    assert ConsensusRuleView(OwnerFile.of(tmp_path, Module.ANNOTATION)).version() == 7


def test_a_file_without_a_rule_in_force_has_no_version(tmp_path: Path) -> None:
    files = ModuleFiles(tmp_path)
    _rule(files, 6, in_force=False)

    with pytest.raises(UnknownIdentifierError):
        ConsensusRuleView(OwnerFile.of(tmp_path, Module.ANNOTATION)).version()


def test_only_the_accepted_files_count_each_once_in_the_order_of_their_fingerprints(
    tmp_path: Path,
) -> None:
    files = ModuleFiles(tmp_path)
    for path, fingerprint, state in (
        ("a/2", "bb", "accepted"),
        ("a/1", "aa", "accepted"),
        ("b/1", "aa", "repeated"),
        ("a/3", "cc", "rejected"),
        ("a/4", None, "waiting for stamps"),
    ):
        row = {"path": path, "state": state, "seen_at": SIGNED, "fingerprint": fingerprint}
        files.arrange(Module.SYNCHRONISATION, "received_file", row)

    assert RecordFileView(OwnerFile.of(tmp_path, Module.SYNCHRONISATION)).used() == ["aa", "bb"]
