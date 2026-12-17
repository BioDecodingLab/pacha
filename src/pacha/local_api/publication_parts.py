"""Compose the service of Publication and analysis from the parts that the start-up gives it.

Each module's service is composed in a file of its own beside ``core.py``. A later task of the
export adds here the parts that only the export needs, such as DuckDB's files and the destination,
and changes no other module's composition.
"""

from pathlib import Path
from typing import Protocol

from pacha.local_api.handing_outbox import HandingOutbox
from pacha.publication.ports import PublicationPorts
from pacha.publication.service import Publication
from pacha.shared_kernel.bus import RecordBus
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import ComputerKeyId
from pacha.shared_kernel.services import RecordOutbox, TrustedClock
from pacha.shared_kernel.views import OrganisationView, OwnerFile


class PublicationParts(Protocol):
    """The parts of the start-up's composition that Publication's service reads.

    The start-up's ``ComposedModule`` offers them. The protocol names the five parts that
    Publication reads, so the builder's signature shows what the service needs and none of the
    parts that only the other modules take.
    """

    @property
    def folder(self) -> Path:
        """PACHA's data folder, which holds one file per module."""

    @property
    def outbox(self) -> RecordOutbox:
        """The outbox, where every new record waits until it is sent (D-577)."""

    @property
    def bus(self) -> RecordBus:
        """The bus that hands each record to its subscribers (D-1056)."""

    @property
    def clock(self) -> TrustedClock:
        """The time that PACHA trusts (D-371)."""

    @property
    def key(self) -> ComputerKeyId:
        """This computer's key, which names the author's computer in every record (D-580)."""


def publication_wiring(parts: PublicationParts) -> Publication:
    """Make the service of Publication and analysis from the start-up's parts.

    Args:
        parts: What the start-up gives every module's service.

    Returns:
        The service, whose records reach the bus as soon as the outbox keeps them.
    """
    ports = PublicationPorts(
        # A module that writes a record does not know which modules react to it, so each append
        # hands the records to the bus, as the other modules' appends do (D-1056). Each handler
        # decides what a waiting record changes; the licence handler waits for its arrival (D-370).
        outbox=HandingOutbox(parts.outbox, parts.bus),
        clock=parts.clock,
        key=parts.key,
        # Only Synchronisation and membership writes the organisation, so Publication reads it
        # from that module's file, opened read-only (D-1057).
        organisations=OrganisationView(OwnerFile.of(parts.folder, Module.SYNCHRONISATION)),
    )
    return Publication(ports)
