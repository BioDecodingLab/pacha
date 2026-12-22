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
