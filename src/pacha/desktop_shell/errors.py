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


class ReleaseFolderUnreachableError(Exception):
    """The folder of releases did not answer, so PACHA reads and downloads nothing from it.

    The port that reads the folder raises it when the cloud store does not answer (B1 of
    download_new_version). The shell downloads nothing and looks again at the next opening and
    the next day (D-592); a query lets the error reach the local API, which answers that the
    cloud store is unavailable.
    """


class UnreadableReleaseKeyError(ValueError):
    """The public half of the release key is no Ed25519 key that PACHA can read.

    The build holds the public half as text (C50 of D-1075). The core logs this error and refuses
    every version record, and the release job fails before it signs anything.
    """


class UnreadableVersionRecordError(ValueError):
    """A file of the folder of releases does not follow the form of a version record.

    The folder is shared, so any member may drop a file into it. The folder's reader skips such a
    file instead of stopping at it (D-1074, D-1097).
    """
