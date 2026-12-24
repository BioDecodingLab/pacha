"""Tests of tools/silent_store, which writes the table of a silent cloud store from the contracts.

The contracts stay outside the repository, so the committed table is checked against the extract
of their failure texts that the command keeps beside it.
"""

import json
import runpy
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest

from pacha.synchronisation.store_silence import ActWhileStoreSilent
from tools.silent_store import (
    ACTS_FILE,
    EXTRACT,
    failures_of,
    kind_of,
    kinds_of,
    read_extract,
    render,
)
from tools.silent_store import __main__ as command
from tools.skeletons.output import formatted

if TYPE_CHECKING:
    from collections.abc import Mapping

ROOT: Final = Path(__file__).parents[3]
CANNOT_RECORD: Final = "The cloud store does not answer, so the act cannot be recorded."


def _contract(operation: str, *failures: str) -> dict[str, object]:
    listed = [{"id": f"B{n}", "text": text} for n, text in enumerate(failures, start=1)]
    return {"op": operation, "boundary_failures": listed}


def test_the_committed_table_is_what_the_command_writes_from_the_contracts() -> None:
    written = formatted(str(ACTS_FILE), render(kinds_of(read_extract(ROOT))))

    assert (ROOT / ACTS_FILE).read_text(encoding="utf-8") == written


def test_only_the_failures_that_name_no_kind_leave_their_operation_without_a_row() -> None:
    failures = read_extract(ROOT)

    # The pull request of task S-OFFLINE names these six, whose services keep their own answer.
    assert set(failures) - set(kinds_of(failures)) == {
        "download_new_version",
        "recompute_proposals",
        "record_hpc_inference_run",
        "restart_photo_transfer",
        "start_inference_run",
        "update_consensus_rule",
    }


@pytest.mark.parametrize(
    ("ending", "kind"),
    [
        (", so the act cannot be recorded.", ActWhileStoreSilent.REFUSES),
        (
            (
                "; an escalation needs it, so nothing is saved and her doubt does not wait in the"
                " outbox."
            ),
            ActWhileStoreSilent.REFUSES,
        ),
        (", so the records wait in the outbox.", ActWhileStoreSilent.WAITS),
        (", so PACHA cannot tell whether the move counted.", ActWhileStoreSilent.ANSWERS),
        (" when PACHA reads the model's state.", None),
        # Two kinds in one text leave the choice to a person.
        (", so the act cannot be recorded and the records wait in the outbox.", None),
    ],
)
def test_the_words_of_a_failure_give_its_kind(
    ending: str, kind: ActWhileStoreSilent | None
) -> None:
    assert kind_of(f"The cloud store does not answer{ending}") is kind


def test_only_the_failure_of_a_silent_store_enters_the_extract() -> None:
    contracts: list[Mapping[str, object]] = [
        _contract("take_batch", "The secure store refuses the key.", CANNOT_RECORD),
        _contract("create_person", "The cloud store refuses the write, so nothing is saved."),
        {"op": "close_guide"},
    ]

    assert failures_of(contracts) == {"take_batch": CANNOT_RECORD}


def test_the_command_refuses_a_folder_without_contracts_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SystemExit) as ended:
        command.main(["--design", str(tmp_path / "mistyped")])

    assert ended.value.code == 2
    assert "mistyped holds no contract" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("home_given_by_shell", [True, False], ids=["path", "tilde"])
def test_the_command_writes_the_extract_and_the_table_from_a_design_folder(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *,
    home_given_by_shell: bool,
) -> None:
    design = tmp_path / "design" / "p4" / "design"
    design.mkdir(parents=True)
    unclear = "The cloud store does not answer when PACHA reads the state."
    contracts = [_contract("take_batch", CANNOT_RECORD), _contract("start_run", unclear)]
    (design / "contracts_BC1a.json").write_text(
        json.dumps({"contracts": contracts}), encoding="utf-8"
    )
    for written in (EXTRACT, ACTS_FILE):
        (tmp_path / written).parent.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)

    # Python reads the home folder from HOME, and on Windows from USERPROFILE.
    for variable in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(tmp_path))
    home = str(tmp_path) if home_given_by_shell else "~"

    status = command.main([f"--design={home}/design"])

    built = runpy.run_path(str(tmp_path / ACTS_FILE))
    assert status == 0
    assert list(read_extract(tmp_path).items()) == [
        ("start_run", unclear),
        ("take_batch", CANNOT_RECORD),
    ]
    assert built["SILENT_STORE_ACTS"] == {"take_batch": ActWhileStoreSilent.REFUSES}
    assert capsys.readouterr().out.splitlines()[-2:] == [
        "Operations whose failure names no single kind: 1",
        f"  start_run: {unclear}",
    ]


def test_the_command_writes_the_table_from_the_extract_without_a_design_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    extract = json.dumps({"take_batch": CANNOT_RECORD})
    for written in (EXTRACT, ACTS_FILE):
        (tmp_path / written).parent.mkdir(parents=True)
    (tmp_path / EXTRACT).write_text(extract, encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    status = command.main(["--extract"])

    built = runpy.run_path(str(tmp_path / ACTS_FILE))
    assert status == 0
    assert built["SILENT_STORE_ACTS"] == {"take_batch": ActWhileStoreSilent.REFUSES}
    assert (tmp_path / EXTRACT).read_text(encoding="utf-8") == extract
