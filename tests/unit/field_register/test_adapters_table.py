"""The Field register's table of adapters makes one adapter for each outside port it serves.

The core's start-up composes the register from this table, so a missing line would leave the
import without Epicollect5 or the client app without its places (C12 and C13 of D-1066).
"""

from pathlib import Path

import keyring
import pytest

from pacha.field_register.adapters import ADAPTERS, EpicollectParts
from pacha.field_register.epicollect import EPICOLLECT_SERVER
from pacha.field_register.ports import EpicollectPort, SecretStore
from pacha.field_register.tables import open_own_file
from tests.support.epicollect_server import FakeFolderFiles
from tests.support.synchronisation import InMemoryKeyring


def test_the_table_makes_the_adapter_of_each_port_at_epicollect_s_address(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The secure store's adapter opens this computer's store, which no test may touch.
    monkeypatch.setattr(keyring, "get_keyring", InMemoryKeyring)
    store = ADAPTERS.secret_store()
    folder = ADAPTERS.coordinators_folder(FakeFolderFiles())
    with open_own_file(tmp_path) as own:
        epicollect = ADAPTERS.epicollect(EpicollectParts(own, store, folder), ADAPTERS.address)

    # The protocols are not checkable at run time, so the test reads each adapter's bases.
    served = (EpicollectPort in type(epicollect).__mro__, SecretStore in type(store).__mro__)
    assert (served, ADAPTERS.address) == ((True, True), EPICOLLECT_SERVER)
