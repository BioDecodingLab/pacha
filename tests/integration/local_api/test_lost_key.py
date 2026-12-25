"""A computer whose files lost their key, over running cores (D-880, S2 of D-1061, QA-4)."""

from pathlib import Path
from typing import Final

from pacha.local_api.data_folder_lock import SET_ASIDE_FOLDER, data_folder_unlocked
from pacha.shared_kernel import enumerations
from pacha.shared_kernel.files import Module
from pacha.synchronisation.tables import open_own_file
from tests.support.main_journey import converge, register_a_visit
from tests.support.organisation_members import (
    NOTARY_LISTINGS,
    found_organisation,
    sign_up_members,
)
from tests.support.running_cores import playing
from tests.support.secret_stores import FakeComputerKeyStore

NADIA: Final = "nadia"
"""The name of the computer whose key is gone."""


def test_the_record_files_fill_again_a_computer_whose_key_is_gone(tmp_path: Path) -> None:
    data = tmp_path / NADIA
    data.mkdir()
    # An earlier run of PACHA made these files with a key that this computer's store lost.
    with data_folder_unlocked(data, FakeComputerKeyStore()), open_own_file(data):
        pass
    locked = {path.name for path in data.glob("*.sqlite3")}

    with playing(tmp_path, listings=NOTARY_LISTINGS) as computers:
        founder = found_organisation(computers)
        members = sign_up_members(
            computers, founder, tmp_path, {NADIA: enumerations.Role.COORDINATOR}
        )
        register_a_visit(founder)
        converge(founder, list(members.values()))
        differing = [
            module
            for module in Module
            if members[NADIA].computer.derived_digest_of(module)
            != founder.computer.derived_digest_of(module)
        ]

    assert differing == []
    assert locked <= {path.name for path in (data / SET_ASIDE_FOLDER / "1").iterdir()}
