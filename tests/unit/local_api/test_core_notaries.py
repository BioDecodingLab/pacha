"""The core's exchange services ask PACHA's notaries in their order, each under its own root.

Every exchange of the process stamps its record files through ``NO_STORE_SIGNED_IN.notary``,
one list for the whole process, so the pause of 15 seconds covers every exchange (D-371). An
empty list sends every file stamp pending (UC-10 E11). The test only reads the list's notaries,
so it reaches no network and leaves the list's pauses as they were.
"""

from cryptography import x509

from pacha.local_api.core import NO_STORE_SIGNED_IN
from pacha.synchronisation.adapters.notaries import PACHA_NOTARIES, NotaryList, Rfc3161Notary
from pacha.synchronisation.ports import TimeStampAuthority

type Described = tuple[str, str, tuple[x509.Certificate, ...]]


def _described(notary: TimeStampAuthority) -> Described:
    assert isinstance(notary, Rfc3161Notary)
    return notary.name, notary.address, notary.roots


def test_the_core_asks_the_listed_notaries_in_their_order_each_under_its_own_root() -> None:
    listed = [(notary.name, notary.address, (notary.root,)) for notary in PACHA_NOTARIES]
    notary_list = NO_STORE_SIGNED_IN.notary
    assert isinstance(notary_list, NotaryList)

    # pylint: disable-next=no-member  # Pylint reads the field's port type, not the assert.
    asked = [_described(notary) for notary in notary_list.notaries]

    assert asked == listed
