"""``AnnouncedExchange`` hands the weekly bundles to the exchange that it wraps (UC-10 V4).

The running core puts the wrapper between the service and the exchange. A wrapper that kept
either call of the bundles to itself would therefore stop this computer from packing the past
weeks (D-596), and nothing would say so.
"""

import uuid
from typing import Final

import pytest

from pacha.local_api.exchange_announcements import AnnouncedExchange
from pacha.shared_kernel.identifiers import PersonId
from tests.support.founding import NoExchange

_COORDINATOR: Final = PersonId(uuid.UUID(int=1))


class _PackingExchange(NoExchange):
    """Answers ``packs_for`` as the test sets it, and notes each coordinator who packs."""

    def __init__(self, *, packs: bool) -> None:
        self._packs = packs
        self.packed: list[PersonId] = []

    def packs_for(self, member: PersonId) -> bool:
        del member  # One answer serves every person.
        return self._packs

    def pack_bundles(self, coordinator: PersonId) -> None:
        self.packed.append(coordinator)


@pytest.mark.parametrize("packs", [True, False])
def test_the_wrapper_says_what_the_exchange_says_about_packing(*, packs: bool) -> None:
    wrapper = AnnouncedExchange(_PackingExchange(packs=packs), lambda: None)

    assert wrapper.packs_for(_COORDINATOR) is packs


def test_the_wrapper_hands_the_packing_to_the_exchange() -> None:
    exchange = _PackingExchange(packs=True)

    AnnouncedExchange(exchange, lambda: None).pack_bundles(_COORDINATOR)

    assert exchange.packed == [_COORDINATOR]
