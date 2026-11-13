"""The exceptions that the contracts of Media name.

Each exception keeps the contract's name, which the local API sends to the window with its status
code.
"""

from pacha.shared_kernel.errors import ContractError


class DeploymentChangedMeanwhile(ContractError):
    """Another computer deleted or changed the deployment while the coordinator imported.

    A change of its dates counts when the deployment no longer holds the card (UC-14 E17).
    """


class NoRoomForCard(ContractError):
    """The card's files would leave the local store less than 2 GB free.

    The local store holds 2 GB free (UC-14 E8).
    """


class NoRoomOnDestination(ContractError):
    """The target lacks the room that the copy needs.

    The target is the backup place, or the cloud store for a restore (UC-15 E1).
    """


class SequencesBlockRegroup(ContractError):
    """The card can no longer be regrouped.

    Some sequences of the card carry answers or sit in open batches (UC-14 E12).
    """


class BackupPlaceNameTaken(ContractError):
    """Another backup place of the organisation already holds the name, which is unique (C39)."""
