"""The services outside PACHA that the running core reaches, with the values of a release.

``serve`` takes them as one argument: rclone's program, the notaries with their trust roots, the
sources of the time and the network drives. ``main`` reads the release's values. A test hands
``serve`` services of its own, and a journey names replacements in a file, because the
pull-request checks reach no network (D-1119).

Only a core that runs from the source reads that file. The installers carry the packed core
alone (C46 to C48 of D-1075), and the packed core never reads the variable, so no setting of an
installed PACHA can replace a notary or a time source.
"""

import hashlib
import shutil
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

from cryptography import x509
from cryptography.hazmat.primitives.serialization import Encoding
from pydantic import ValidationError

from pacha.shared_kernel.enumerations import StorageKind
from pacha.shared_kernel.frozen import FrozenModel
from pacha.synchronisation.adapters.clock import SntpServer, TimeSources, sources_for
from pacha.synchronisation.adapters.network_drives import SystemNetworkDrives
from pacha.synchronisation.adapters.notaries import PACHA_NOTARIES, ListedNotary, RootSource
from pacha.synchronisation.ports import NetworkDrives

RCLONE_VARIABLE: Final = "PACHA_RCLONE"
"""The variable in which an installed window names the rclone that PACHA bundles (D-263)."""

RCLONE_PROGRAM: Final = "rclone"
"""The name of rclone's program on the PATH, where a core that runs from the source finds it."""

REPLACED_SERVICES_VARIABLE: Final = "PACHA_TEST_SERVICES"
"""The variable that names a journey's file of replaced services; the packed core ignores it."""


@dataclass(frozen=True, slots=True)
class OutsideServices:
    """The services outside PACHA that the running core reaches.

    Attributes:
        rclone: rclone's program, PACHA's one connection to the cloud store (D-263); None when
            the computer has none, and every call to the store then fails.
        notaries: The notaries in their order of preference, each with its trust root (D-371).
        time: The sources of the time of a network drive, the one storage whose folders PACHA
            reaches before issue #1024 opens those of a web storage (D-371).
        drives: The network drives of this computer (D-812).
    """

    rclone: Path | None
    notaries: tuple[ListedNotary, ...]
    time: TimeSources
    drives: NetworkDrives


class ReplacedNotary(FrozenModel):
    """A notary that a journey runs on the loopback address, with its own trust root.

    Attributes:
        name: The name under which its stamps travel in record files.
        address: The URL to which PACHA posts each request.
        root: The PEM file of the certificate that the notary's certificate chains to.
    """

    name: str
    address: str
    root: str


class ReplacedServices(FrozenModel):
    """The services that a journey replaces, each left out to keep the release's value.

    Attributes:
        notaries: The notaries that stamp the journey's record files.
        time_servers: The time servers, each as «host:port», that answer the queries of RFC 4330.
    """

    notaries: tuple[ReplacedNotary, ...] = ()
    time_servers: tuple[str, ...] = ()


class ReplacedServicesError(ValueError):
    """The file of replaced services cannot be read or does not hold what PACHA expects."""


def rclone_program(environment: Mapping[str, str]) -> Path | None:
    """Name rclone's program: the one that the window names, or the one on the PATH.

    Args:
        environment: The core's environment variables.

    Returns:
        The program, or None when neither names one.
    """
    named = environment.get(RCLONE_VARIABLE, "")
    if named:
        return Path(named)
    found = shutil.which(RCLONE_PROGRAM, path=environment.get("PATH"))
    return None if found is None else Path(found)


def release_services(environment: Mapping[str, str]) -> OutsideServices:
    """Give the services of a release: PACHA's notaries, the three time servers and the drives.

    Args:
        environment: The core's environment variables, which name rclone's program.

    Returns:
        The services.
    """
    return OutsideServices(
        rclone=rclone_program(environment),
        notaries=PACHA_NOTARIES,
        time=sources_for(StorageKind.NETWORK_DRIVE),
        drives=SystemNetworkDrives(environment),
    )


def outside_services(environment: Mapping[str, str], *, packed: bool) -> OutsideServices:
    """Give the release's services, with the replacements of a journey's file where one is named.

    Args:
        environment: The core's environment variables.
        packed: Whether this core is the packed program of an installation, which reads no file
            of replaced services.

    Returns:
        The services.

    Raises:
        ReplacedServicesError: When the named file cannot be read or holds an unknown field.
    """
    release = release_services(environment)
    named = environment.get(REPLACED_SERVICES_VARIABLE, "")
    if packed or not named:
        return release
    try:
        replaced = ReplacedServices.model_validate_json(Path(named).read_bytes())
        notaries = tuple(_listed(notary) for notary in replaced.notaries)
    except (OSError, ValueError, ValidationError) as error:
        message = f"{REPLACED_SERVICES_VARIABLE} names a file that PACHA cannot read: {error}"
        raise ReplacedServicesError(message) from error
    servers = tuple(_time_server(server) for server in replaced.time_servers)
    return replace(
        release,
        notaries=notaries or release.notaries,
        time=TimeSources(servers) if servers else release.time,
    )


def _listed(notary: ReplacedNotary) -> ListedNotary:
    root = x509.load_pem_x509_certificate(Path(notary.root).read_bytes())
    return ListedNotary(
        name=notary.name,
        address=notary.address,
        root=root,
        root_sha256=hashlib.sha256(root.public_bytes(Encoding.DER)).hexdigest(),
        source=RootSource.NOTARY_SITE,
    )


def _time_server(server: str) -> SntpServer:
    host, _, port = server.rpartition(":")
    if not host or not port.isdigit():
        message = f"the time server {server!r} is not written as «host:port»"
        raise ReplacedServicesError(message)
    return SntpServer(host, int(port))
