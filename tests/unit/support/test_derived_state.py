"""The comparison of two computers leaves out each computer's own parts and nothing else."""

from pathlib import Path

from pacha.shared_kernel.files import Module
from pacha.shared_kernel.values import Fingerprint
from tests.support.derived_state import derived_digest
from tests.support.module_files import ModuleFiles


def _computer(folder: Path, display_name: str, full_name: str | None, error: int) -> Fingerprint:
    """Digest a computer that holds one person and the error of its own clock."""
    folder.mkdir()
    files = ModuleFiles(folder)
    files.create(Module.SYNCHRONISATION)
    files.arrange(
        Module.SYNCHRONISATION,
        "person",
        {
            "id": "person-1",
            "display_name": display_name,
            "full_name": full_name,
            "contact": None,
            "status": "Active",
            "anonymised": 0,
            "language": "es",
            "awaiting_role": 0,
            "specialties": "[]",
            "organisation": "organisation-1",
        },
    )
    files.arrange(
        Module.SYNCHRONISATION,
        "clock_error",
        {"id": 1, "error": error, "measured_at": "2030-01-07T10:00:00+00:00"},
    )
    return derived_digest(files.owner_file(Module.SYNCHRONISATION), Module.SYNCHRONISATION)


def test_computers_that_differ_in_their_own_parts_alone_derive_the_same_state(
    tmp_path: Path,
) -> None:
    office = _computer(tmp_path / "office", "Nadia I.", "Nadia Invented", error=40)
    laptop = _computer(tmp_path / "laptop", "Nadia I.", None, error=-7)

    assert office == laptop


def test_a_difference_beside_a_column_left_out_still_shows(tmp_path: Path) -> None:
    office = _computer(tmp_path / "office", "Nadia I.", "Nadia Invented", error=40)
    laptop = _computer(tmp_path / "laptop", "Iker I.", "Nadia Invented", error=40)

    assert office != laptop


def _computer_that_received(folder: Path, *shared_folders: str) -> Fingerprint:
    """Digest a computer that received one refused act from each of the shared folders given."""
    folder.mkdir()
    files = ModuleFiles(folder)
    files.create(Module.SYNCHRONISATION)
    for name in shared_folders:
        records = f"{folder}/drive/{name}/records"
        rows = {
            "listed_item": {"folder": records, "item": "2030-01-07/a-0001.jsonl"},
            "received_file": {
                "path": f"{records}/2030-01-07/a-0001.jsonl",
                "fingerprint": f"file of {name}",
            },
            "record": {
                "id": f"record of {name}",
                "identifier": f"act of {name}",
                "file": f"file of {name}",
            },
            "refused_act": {"id": f"refusal of {name}", "record": f"act of {name}"},
        }
        for table, row in rows.items():
            files.arrange(Module.SYNCHRONISATION, table, row)
    files.arrange(
        Module.SYNCHRONISATION,
        "subscriber_checkpoint",
        {"subscriber": "synchronisation", "arrived": len(shared_folders)},
    )
    return derived_digest(files.owner_file(Module.SYNCHRONISATION), Module.SYNCHRONISATION)


def test_what_came_through_the_coordinators_folder_is_left_out(tmp_path: Path) -> None:
    coordinator = _computer_that_received(tmp_path / "office", "coordinators")
    member = _computer_that_received(tmp_path / "laptop")

    assert coordinator == member


def test_what_came_through_another_folder_still_shows(tmp_path: Path) -> None:
    reader = _computer_that_received(tmp_path / "office", "third")
    member = _computer_that_received(tmp_path / "laptop")

    assert reader != member
