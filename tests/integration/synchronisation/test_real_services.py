"""The adapters against the real web storages, time servers and a public notary, nightly only.

These tests reach the network, so they carry the «network» marker and stay out of the
pull-request checks (D-1119). Their answers depend on outside services, so a failure here opens
an issue rather than blocking a merge.
"""

import datetime as dt
import hashlib
import warnings

import certifi
import pytest
from cryptography import x509

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.services import TimeMark
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.clock import (
    STORAGE_TIME_ADDRESSES,
    TIME_SERVERS,
    MonotonicStopwatch,
    SntpServer,
    StoreClock,
    SystemClock,
    WebStorageTime,
    sources_for,
)
from pacha.synchronisation.adapters.notaries import Rfc3161Notary
from tests.support.synchronisation import FakeClockErrors

pytestmark = pytest.mark.network


@pytest.mark.parametrize("storage", sorted(STORAGE_TIME_ADDRESSES))
def test_a_web_storage_states_a_time_near_the_test_computer(storage: StorageKind) -> None:
    stated = WebStorageTime(STORAGE_TIME_ADDRESSES[storage]).server_time()

    # The test may read the computer's clock: it checks the reading, and decides nothing.
    assert abs(stated - dt.datetime.now(dt.UTC)) < dt.timedelta(minutes=5)


@pytest.mark.parametrize("server", TIME_SERVERS)
def test_a_time_server_states_a_time_near_the_test_computer(server: str) -> None:
    stated = SntpServer(server).server_time()

    # The test may read the computer's clock: it checks the reading, and decides nothing.
    assert abs(stated - dt.datetime.now(dt.UTC)) < dt.timedelta(minutes=5)


@pytest.mark.parametrize("storage", sorted(STORAGE_TIME_ADDRESSES))
def test_a_web_storage_and_the_three_time_servers_agree(storage: StorageKind) -> None:
    errors = FakeClockErrors()
    clock = StoreClock(sources_for(storage), MonotonicStopwatch(), SystemClock(), errors)

    checked = clock.check()

    assert checked.mark is TimeMark.CHECKED
    assert errors.kept is not None


def test_a_public_notary_stamps_a_fingerprint_under_a_public_root() -> None:
    with warnings.catch_warnings():
        # Mozilla's list holds an old root with a serial number that cryptography warns about.
        warnings.simplefilter("ignore")
        roots = x509.load_pem_x509_certificates(certifi.contents().encode())
    fingerprint = Fingerprint(hashlib.sha256(b"PACHA nightly probe").hexdigest())
    notary = Rfc3161Notary("SSL.com", "http://ts.ssl.com", roots)

    answer = notary.stamp_fingerprint(fingerprint)

    assert abs(answer.stamped_at - dt.datetime.now(dt.UTC)) < dt.timedelta(minutes=5)
