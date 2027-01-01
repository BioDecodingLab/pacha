"""The adapters against the real web storages, time servers and listed notaries, nightly only.

These tests reach the network, so they carry the «network» marker and stay out of the
pull-request checks (D-1119). Their answers depend on outside services, so a failure here opens
an issue rather than blocking a merge.
"""

import datetime as dt
import hashlib

import pytest
import requests
from cryptography import x509

from pacha.shared_kernel.enumerations import ClientProblem, StorageKind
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
from pacha.synchronisation.adapters.notaries import (
    PACHA_NOTARIES,
    ListedNotary,
    Rfc3161Notary,
    Rfc3161StampChecker,
    RootSource,
)
from pacha.synchronisation.adapters.web_accounts import WebAccounts, status_of
from pacha.synchronisation.adapters.web_storages import WEB_STORAGES
from tests.support.synchronisation import FakeClockErrors
from tests.support.web_sign_in import WEB_CLIENT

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


@pytest.mark.parametrize("storage", sorted(WEB_STORAGES))
def test_a_web_storage_refuses_a_request_without_a_token_and_so_answers(
    storage: StorageKind,
) -> None:
    assert status_of(WEB_STORAGES[storage].account_address) == 401


@pytest.mark.parametrize("storage", sorted(WEB_STORAGES))
def test_a_web_storage_does_not_recognise_an_invented_client(storage: StorageKind) -> None:
    check = WebAccounts(None).client_check(storage, WEB_CLIENT)

    assert check.problems == {ClientProblem.CLIENT_NOT_RECOGNISED}


ROOT_PAGES = {"FreeTSA": "https://freetsa.org/files/cacert.pem"}
"""Where each notary whose root Mozilla's list lacks publishes that root."""


@pytest.mark.parametrize("notary", PACHA_NOTARIES, ids=lambda notary: notary.name)
def test_each_listed_notary_stamps_a_fingerprint_that_its_root_checks(
    notary: ListedNotary,
) -> None:
    fingerprint = Fingerprint(hashlib.sha256(b"PACHA nightly probe").hexdigest())
    asking = Rfc3161Notary(notary.name, notary.address, [notary.root])

    answer = asking.stamp_fingerprint(fingerprint)

    checker = Rfc3161StampChecker.from_table(PACHA_NOTARIES)
    assert checker.certified_time(fingerprint, answer) == answer.stamped_at
    assert abs(answer.stamped_at - dt.datetime.now(dt.UTC)) < dt.timedelta(minutes=5)


def test_each_root_from_a_notarys_site_is_the_one_the_site_publishes() -> None:
    from_sites = [notary for notary in PACHA_NOTARIES if notary.source is RootSource.NOTARY_SITE]

    assert sorted(notary.name for notary in from_sites) == sorted(ROOT_PAGES)
    for notary in from_sites:
        page = requests.get(ROOT_PAGES[notary.name], timeout=30.0)
        page.raise_for_status()
        assert x509.load_pem_x509_certificate(page.content) == notary.root, notary.name
