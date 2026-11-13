"""The exceptions that the contracts of the Field register name.

Each exception keeps the contract's name, which the local API sends to the window with its status
code.
"""

from pacha.shared_kernel.errors import ContractError


class CameraIdentifierInUse(ContractError):
    """Another camera that is not deleted already holds the identifier (UC-12 E1, I-03, D-789)."""


class CameraEventNotAllowedFromState(ContractError):
    """The event is not one that the camera's current state allows next (UC-12 E2, D-612)."""


class EventDateOutsideAllowedDates(ContractError):
    """The date of the event falls outside the dates the camera allows.

    The date is earlier than the camera's last event or the start of its current deployment, or
    later than today (UC-12 E4, D-622, D-637).
    """


class LastVerifiedWorkingTooEarly(ContractError):
    """The last date verified working falls too early.

    The date is before the deployment's start or before its last photo or video with a confirmed
    time (UC-12 E10, UC-13 E2, UC-13 E6, D-664).
    """


class WarningNotConfirmed(ContractError):
    """The coordinator has not confirmed a warning that the use case shows before the change.

    Sources: UC-12 E3, D-617, D-228.
    """


class RestoreConflictUnresolved(ContractError):
    """The restore meets a conflict that none of the fixes given resolves.

    Sources: UC-12 V4.2, D-674, D-789.
    """


class RestoreUndoBlocked(ContractError):
    """Something recorded after the restore depends on it, so PACHA refuses to undo the restore.

    Sources: UC-12 V4.undo.2, D-674, D-711.
    """


class LastEventChanged(ContractError):
    """The camera's last event is no longer the one that the coordinator's window named.

    Sources: UC-12 E5, D-612.
    """


class CameraHasLaterDeployment(ContractError):
    """The camera has a deployment later than the event.

    PACHA therefore refuses to undo the event or to change its result (UC-12 E9, D-625, D-910).
    """


class NewerDeploymentHoldsMedia(ContractError):
    """A newer deployment at the same station already holds photos or videos.

    The newer deployment uses another camera, so PACHA refuses the undo (UC-12 E8, D-625).
    """


class CameraNotAvailable(ContractError):
    """The camera is deployed elsewhere, faulty, lost or retired, so it cannot be placed.

    Sources: UC-13 E1, D-612.
    """


class DatesConflict(ContractError):
    """A date of a deployment or a visit contradicts another date.

    The end comes before the start, a date is later than today, the period overlaps another
    deployment of the same camera, or a visit falls before its deployment's placement or after its
    end (UC-13 E2, I-06).
    """


class CoordinatesInvalid(ContractError):
    """The coordinates of a station are missing or invalid (UC-13 E4)."""


class DeploymentAlreadyRegistered(ContractError):
    """A deployment with the same camera, station and start is already registered.

    Sources: UC-13 E15, D-654.
    """


class DatesExcludeImportedMedia(ContractError):
    """The new dates leave out media already imported for the deployment.

    The start comes after, or the end before, photos or videos already imported (UC-13 E6, D-664).
    """


class PeriodWithoutWorkNotAllowed(ContractError):
    """The period without work does not fit its deployment.

    The period falls outside its deployment, overlaps another deployment of its camera, or overlaps
    another period without work of the deployment (UC-13 E12, D-667, I-09).
    """


class VisitAlreadyRegistered(ContractError):
    """The visit, or its Epicollect entry, is already registered.

    A registered visit has the same camera, station, day and action (UC-13 E15, D-654, D-678).
    """


class EntryAlreadyRegistered(ContractError):
    """An Epicollect entry of the confirmation was already confirmed.

    The earlier confirmation came from this computer or from another (UC-13 E11, D-647, D-654).
    """


class SurveyNameInUse(ContractError):
    """Another survey that is not deleted already carries the name (UC-35 E1, I-82)."""


class PeriodEndsBeforeStart(ContractError):
    """The end of a survey's period comes before its start (UC-35 E4)."""


class CameraEditedMeanwhile(ContractError):
    """Someone else changed the camera after the version the actor read (UC-12 E5, CE-5)."""


class DeploymentEditedMeanwhile(ContractError):
    """Someone else changed the deployment after the version the actor read (UC-13 E7, CE-5)."""


class SurveyEditedMeanwhile(ContractError):
    """Someone else changed the survey after the version the actor read (UC-35 E5, CE-5)."""
