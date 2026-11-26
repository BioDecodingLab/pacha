"""PACHA_NOTARIES lists D-371's notaries in order, each with a root that the release carries.

Each file takes two stamps from two notaries, so the list keeps at least two (D-371). Each root
must be the certificate that its source publishes: five come from Mozilla's list of roots, as
certifi carries it, and FreeTSA's comes from FreeTSA's own site. The nightly run compares that
root with the site itself (tests/integration/synchronisation/test_real_services.py).
"""

import hashlib
import warnings

import certifi
from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding

from pacha.synchronisation.adapters.notaries import (
    PACHA_NOTARIES,
    STAMPS_PER_FILE,
    RootSource,
)


def _der(certificate: x509.Certificate) -> bytes:
    return certificate.public_bytes(Encoding.DER)


def test_the_list_holds_the_notaries_of_d_371_in_their_order() -> None:
    names = [notary.name for notary in PACHA_NOTARIES]

    assert names == ["Sectigo", "Certum", "DigiCert", "GlobalSign", "SSL.com", "FreeTSA"]
    assert len(names) >= STAMPS_PER_FILE


def test_each_root_has_the_sha256_that_its_row_states() -> None:
    for notary in PACHA_NOTARIES:
        assert hashlib.sha256(_der(notary.root)).hexdigest() == notary.root_sha256, notary.name


def test_each_root_is_a_certificate_authority_that_signs_itself() -> None:
    for notary in PACHA_NOTARIES:
        constraints = notary.root.extensions.get_extension_for_class(x509.BasicConstraints)
        assert constraints.value.ca, notary.name
        assert notary.root.issuer == notary.root.subject, notary.name
        notary.root.verify_directly_issued_by(notary.root)


def test_a_root_from_mozillas_list_is_in_certifis_copy_and_no_other_is() -> None:
    with warnings.catch_warnings():
        # Mozilla's list holds an old root with a serial number that cryptography warns about.
        warnings.simplefilter("ignore")
        mozilla = {
            _der(root) for root in x509.load_pem_x509_certificates(certifi.contents().encode())
        }

    for notary in PACHA_NOTARIES:
        in_list = _der(notary.root) in mozilla
        assert in_list == (notary.source is RootSource.MOZILLA_LIST), notary.name


def test_each_notary_has_its_own_name_and_a_web_address() -> None:
    names = {notary.name for notary in PACHA_NOTARIES}

    assert len(names) == len(PACHA_NOTARIES)
    for notary in PACHA_NOTARIES:
        assert notary.address.startswith(("http://", "https://")), notary.name
