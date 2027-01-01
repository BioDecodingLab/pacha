"""The record types that the modules write under names of their own.

The contracts name some record types in words, such as «Model removal», while the module that
writes the type names it after its class, such as «ModelRemoval». A module may also write one
contract type as two: the Field register sends the coordinators' columns of a station as
«StationForCoordinators» beside «Station» (D-354). The arrival check judges a record of such a
type by the operations that write the contract types it stands for, so an act that PACHA itself
writes never reads as a type that no version writes (D-370, UC-10 E23).

A new type of this kind is one line here (C13 of D-1066) and one row of the expected matrix by
record type, which ``python -m tools.role_matrix`` writes. The test of threat RF-6 compares every
verdict with that matrix, so it fails until both name the same roles.

That command reads this table and also writes ``act_writers.py``. This module therefore imports no
file that the command writes, so the command still runs while such a file is missing or holds the
markers of a merge conflict. ``writers.py`` joins this table with ``act_writers.py``.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

# Each type that a module writes under its own name, with the contract types it stands for. A
# removal that a module writes as one type for several kinds of object stands for the contract
# type of each kind; the subscriber of that module still judges which kind the record removes.
WRITTEN_AS: Final[Mapping[str, tuple[str, ...]]] = MappingProxyType(
    {
        # A coordinator's computer writes the copies of a field's earlier answers when she changes
        # who may read the field, and no contract writes their record. The copy therefore keeps
        # the writers of the consensus setting that a restriction writes, so it counts only from
        # a coordinator (UC-43 V7.4, D-190).
        "AnswerCopy": ("FieldConsensusSetting",),
        "BatchMembership": ("AnnotationBatch", "Batch"),
        "BegunVersionRemoval": ("BegunVersion removal",),
        "BroughtPhoto": ("ReferencePhoto",),
        "CameraForCoordinators": ("Camera",),
        "ContributorForCoordinators": ("Contributor",),
        # A coordinator's computer signs its day at an exchange, and no contract writes the record.
        # It keeps the writers of the copy removal, so it counts only from a coordinator in force:
        # a member's record must not end the notice that none synchronised (D-190, D-908).
        "CoordinatorDay": ("MisplacedCopyRemoval",),
        "DatasetVersionRemoval": ("DatasetVersion removal",),
        "DeploymentForCoordinators": ("Deployment",),
        "DiscardedCard": ("Card",),
        "EpicollectEntryForCoordinators": ("EpicollectEntry",),
        # The holder of an escalation, a specialist too, opens it by answering or setting aside a
        # field, which the contracts write as an «Assignment». Only an expert issues an escalation,
        # so the issuing type keeps the writers of escalate_fields alone (UC-19, D-190).
        "EscalationChange": ("Assignment",),
        # A review partition and a change of batch write one HeldField for each doubtful field,
        # which their contracts list as the ReviewBatch alone. The coordinator's holdings must
        # count, or the review batch holds no field on any computer (UC-06 main.3, D-190).
        "HeldField": ("HeldField", "ReviewBatch"),
        # The access check runs at an exchange of a coordinator's computer, as the removal of a
        # misplaced copy does, and no contract writes its record. The record therefore keeps the
        # writers of that removal, so it counts only from a coordinator in force (D-190, D-877).
        "FolderAccessRemoval": ("MisplacedCopyRemoval",),
        # The exchange of a coordinator's computer signs the blanking too, and no contract writes
        # its record, so it also counts only from a coordinator in force (D-190, D-998).
        "RecordBlanking": ("MisplacedCopyRemoval",),
        "HabitatForCoordinators": ("Habitat",),
        "KeptAnswerForCoordinators": ("KeptAnswer",),
        # Publication's record of the default licences changes the organisation (UC-11 V4).
        "LicenceRecord": ("Organisation",),
        "MappedQuestionRemoval": ("MappedQuestion",),
        # The holder's computer reports the media of an assignment that do not fit, and no
        # contract writes the record. It keeps the writers of the assignment's own record, which
        # ``record_acts`` narrows to the holder (D-190, D-1114).
        "MediaShortfall": ("BatchAssignment",),
        "ModelRemoval": ("Model removal",),
        "PeriodWithoutWorkRemoval": ("PeriodWithoutWork",),
        "Proposal": ("InferenceRun",),
        "RemovalRecord": (
            "Answer",
            "Answer removal",
            "BehaviourSpan removal",
            "BoundingBox removal",
            "PartitionLock removal",
            "ReferencePhoto",
            "Track removal",
        ),
        "SequenceRemoval": ("Sequence",),
        # The refill of a stretch is one act of fill_stretch, which the contract records through
        # the removals of the boxes inside, and a stretch with none inside writes only this one.
        "StretchRefill": ("BoundingBox removal",),
        "StationForCoordinators": ("Station",),
        "SurveyForCoordinators": ("Survey",),
        "TrainingRunRemoval": ("TrainingRun removal",),
        # The computer of any member may stop sending a file that failed its check, and no contract
        # writes that record. It keeps the writers of the upload's own record (D-190, D-971).
        "UploadFailure": ("CardUpload",),
        "VisitRemoval": ("Visit",),
    }
)
