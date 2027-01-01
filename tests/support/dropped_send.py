"""The send of an act whose connection drops before the act's file leaves the computer (UC-01 E6).

Annotation's world holds no exchange of its own. ``send_without_connection`` therefore ends the
send as an exchange does when the store does not answer, with the real outbox, the real rule of the
acts that never left and the world's own bus. Tests of the exchange itself lose the connection of a
real one (tests/unit/synchronisation/test_unsent_acts.py).
"""

from collections.abc import Callable

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from pacha.shared_kernel.bus import NeverReached
from pacha.shared_kernel.record_files import Ed25519Signer
from pacha.synchronisation.adapters.notaries import NotaryList
from pacha.synchronisation.exchange_parts import ThisComputer
from pacha.synchronisation.exchange_sources import FolderList
from pacha.synchronisation.exchange_store import ExchangeStore
from pacha.synchronisation.outgoing import Outgoing
from pacha.synchronisation.ports import CloudStoreUnreachableError
from pacha.synchronisation.tables import open_own_file
from pacha.synchronisation.unsent_acts import ActSends, UnsentActs
from tests.support.annotation import SHARED_FOLDER, PartitionWorld
from tests.support.exchange_world import ORGANISATION, HalfWritingStore, Signers
from tests.support.store_acts import send_held
from tests.support.synchronisation import FakeStopwatch


def send_without_connection(world: PartitionWorld, operation: str, act: Callable[[], None]) -> bool:
    """Make an act whose connection drops before its send, as the core makes it.

    Args:
        world: Annotation on the person's computer.
        operation: The catalog's name of the act's operation.
        act: Calls the service.

    Returns:
        True when PACHA took the act back, so the local API answers that the store is silent.
    """
    outbox = world.outbox.real
    # The world's list of waiting records follows the outbox, as the core's list does.
    world.outbox.follow_the_outbox()
    with open_own_file(world.folder) as own:
        outgoing = Outgoing(
            computer=ThisComputer(organisation=ORGANISATION, key=world.key),
            outbox=outbox,
            store=ExchangeStore(own),
            folders=FolderList((SHARED_FOLDER,)),
            signers=Signers(Ed25519Signer(Ed25519PrivateKey.generate())),
            cloud=HalfWritingStore(),
            notary=NotaryList((), FakeStopwatch()),
            clock=world.clock,
            outgoing=world.folder / "outgoing",
        )
        outgoing.remembers()
        unsent = UnsentActs(outbox=outbox, outgoing=outgoing, bus=world.bus)

        def exchange() -> None:
            unsent.decide(CloudStoreUnreachableError("the connection dropped before the send"))

        sends = ActSends(outbox)
        world.bus.listen_to_sends(sends)
        told: list[NeverReached | None] = []
        with sends.act_of(operation, {}):
            act()
        send_held(sends, exchange, told.append)
    return told == [NeverReached(writes=None)]


__all__ = ["send_without_connection"]
