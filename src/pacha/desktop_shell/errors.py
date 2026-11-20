"""The exceptions that the contracts of the Desktop shell name.

Each exception keeps the contract's name, which the local API sends to the window with its status
code.
"""

from pacha.shared_kernel.errors import ContractError


class UpdateSignatureInvalid(ContractError):
    """The signature of the downloaded version of PACHA fails PACHA's own check.

    PACHA therefore does not install the version (D-592).
    """


class TrainingPackUnavailableError(Exception):
    """The training pack could not be downloaded, so the run that needs it cannot start.

    The source of the pack raises it, and the shell ends its download task Failed (D-1096). No
    contract names it, so the local API never sends it.
    """
