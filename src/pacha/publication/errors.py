"""The exceptions that the contracts of Publication and analysis name.

Each exception keeps the contract's name, which the local API sends to the window with its status
code.
"""

from pacha.shared_kernel.errors import ContractError


class FewerThanTwoStationsWithEffort(ContractError):
    """The survey has fewer than two stations with effort.

    PACHA therefore computes no detection rate over it (UC-23 E1).
    """


class ViewNameTaken(ContractError):
    """The person already keeps a view of that name on this computer (UC-21 E6)."""


class PackageFailsValidation(ContractError):
    """The package fails Camtrap DP validation, so nothing leaves PACHA (UC-11 E3)."""


class ExactCoordinateFound(ContractError):
    """The scan finds an exact coordinate in a package meant to leave them out.

    The coordinator chose a package without the exact places, so nothing leaves PACHA (UC-11 E8).
    """


class CloudStoreNotSynchronised(ConnectionError):
    """A package for publication needs this computer synchronised with the cloud store (UC-11 E7).

    It is a boundary failure and no exception of the contract, so the local API answers it as a
    cloud store that is unavailable (B2 of ``export_package``).
    """
