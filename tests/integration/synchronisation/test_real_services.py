"""The adapters against the real web storages and a public notary, in the nightly run only.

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
from pacha.shared_kernel.values import Fingerprint
from pacha.synchronisation.adapters.clock import STORAGE_TIME_ADDRESSES, WebStorageTime
from pacha.synchronisation.adapters.notaries import Rfc3161Notary

pytestmark = pytest.mark.network


@pytest.mark.parametrize("storage", sorted(STORAGE_TIME_ADDRESSES))
def test_a_web_storage_states_a_time_near_the_test_computer(storage: StorageKind) -> None:
    stated = WebStorageTime(STORAGE_TIME_ADDRESSES[storage]).server_time()

    # The test may read the computer's clock: it checks the reading, and decides nothing.
    assert abs(stated - dt.datetime.now(dt.UTC)) < dt.timedelta(minutes=5)


def test_a_public_notary_stamps_a_fingerprint_under_a_public_root() -> None:
    with warnings.catch_warnings():
        # Mozilla's list holds an old root with a serial number that cryptography warns about.
        warnings.simplefilter("ignore")
        roots = x509.load_pem_x509_certificates(certifi.contents().encode())
    fingerprint = Fingerprint(hashlib.sha256(b"PACHA nightly probe").hexdigest())
    notary = Rfc3161Notary("SSL.com", "http://ts.ssl.com", roots)

    answer = notary.stamp_fingerprint(fingerprint)

    assert abs(answer.stamped_at - dt.datetime.now(dt.UTC)) < dt.timedelta(minutes=5)
