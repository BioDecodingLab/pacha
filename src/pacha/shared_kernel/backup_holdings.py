"""What a backup place holds, as Media's service and the kernel's view of the backups both read it.

A coordinator reads what a place holds in two lists: the backups that a person keeps (UC-36
V9.1) and the backups that still hold a person's files (UC-36 main-delete.2, D-958). Media
answers the first over its own file, and ``BackupView`` serves the second to Synchronisation and
membership. The kernel may not import Media (C14 of D-1066), so the one rule of what a place
holds stands here, and both reads use it.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Final
from uuid import UUID

from pacha.shared_kernel.identifiers import BackupPlaceId, DeploymentId

DEPLOYMENTS_HELD: Final = (
    "SELECT DISTINCT c.backup_place, m.deployment FROM verified_copy c"
    " JOIN card_medium m ON m.id = c.media"
    " JOIN media f ON f.id = c.media"
    " JOIN backup_place p ON p.id = c.backup_place"
    " WHERE c.counts_as_verified = 1 AND p.lost = 0 AND f.file_state != ?"
    " AND c.backup_place IN (SELECT value FROM json_each(?))"
)
"""The statement that lists the deployments with a copy that counts on some backup places.

A copy counts only when it matched the SHA-256 of the import (D-584), its file was not erased
(D-956) and its place is not recorded lost (D-913). The statement takes the state of an erased
file, then the places as one JSON list, and gives one pair of a place and a deployment per row.
"""


def deployments_by_place(
    rows: Iterable[Sequence[object]],
) -> Mapping[BackupPlaceId, frozenset[DeploymentId]]:
    """Group the pairs that ``DEPLOYMENTS_HELD`` gives by their place.

    Args:
        rows: Each pair of a backup place and a deployment.

    Returns:
        The deployments of each place that holds any; a place without any is absent.
    """
    held: defaultdict[BackupPlaceId, set[DeploymentId]] = defaultdict(set)
    for place, deployment in rows:
        held[BackupPlaceId(UUID(str(place)))].add(DeploymentId(UUID(str(deployment))))
    return {place: frozenset(deployments) for place, deployments in held.items()}


def holdings_text(codes: Iterable[str]) -> str:
    """Say what a backup place holds, as the codes of the deployments with a copy on it.

    Args:
        codes: The code of each such deployment, such as «CAM03».

    Returns:
        The codes in order, each once, separated by a comma and a space; empty when none.
    """
    return ", ".join(sorted(set(codes)))
