"""The exceptions that the contracts of Synchronisation and membership name.

Each exception keeps the contract's name, which the local API sends to the window with its status
code.
"""

from pacha.shared_kernel.errors import ContractError


class ContactAlreadyRegistered(ContractError):
    """A person with the same storage account already exists in the organisation.

    The check ignores the person's name (UC-36 E1).
    """


class PersonHoldsOpenAssignment(ContractError):
    """The person to set inactive holds an assignment that is still Issued or Being worked.

    Sources: UC-36 E3.
    """


class OwnChangeNeedsAnotherCoordinator(ContractError):
    """A coordinator selected herself for an act that another active coordinator must do.

    The acts are deleting her, setting her inactive and removing her coordinator role; while another
    active coordinator exists, that coordinator must do them (UC-36 E6).
    """


class PersonChangedMeanwhile(ContractError):
    """Another coordinator changed the person after the version this coordinator read (UC-36 E8)."""


class LastActiveCoordinator(ContractError):
    """The change would leave the organisation without an active coordinator (UC-36 E9)."""


class AnonymisedStaysInactive(ContractError):
    """The person to set active again is anonymised, and an anonymised record stays inactive.

    Sources: UC-36 E13.
    """


class PersonHoldsRecords(ContractError):
    """Something points at the person, so she can only be set inactive.

    Examples: an assignment, an answer, an import, a training run, an accepted model or a record she
    signed beyond her own sign-up and her computers' keys (UC-36 E2).
    """


class ComputerLoginInUse(ContractError):
    """The computer login already holds another person or another storage account of PACHA.

    Each person needs her own login, and a login holds one storage account (UC-44 E7, UC-46 E13).
    """


class DisplayNameInUse(ContractError):
    """Another member of the organisation already uses the display name (UC-44 E6)."""


class KeyFilesNotRemembered(ContractError):
    """This computer does not remember sending a record file of its key.

    The cloud store holds the file, so PACHA was restored from a backup or copied to another
    computer (UC-10 E12).
    """


class RecoveryCodeNotRecognised(ContractError):
    """The recovery code does not spell the spare key of the coordinator (UC-10 E30)."""
