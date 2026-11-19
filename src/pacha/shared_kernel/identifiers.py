"""The typed identifiers of the catalog: one type of its own for each kind.

Each kind of identifier has a type of its own, so mypy refuses a PersonId where a TaskId belongs (C7
of D-1066). An identifier that PACHA creates is a UUID version 7, made by the computer that creates
the record (D-580); an identifier from outside PACHA keeps the form its source gives it.

tools/skeletons writes this file from the operations catalog.
"""

from typing import NewType
from uuid import UUID

AssignmentId = NewType("AssignmentId", UUID)
"""Identifies one assignment."""

BackupPlaceId = NewType("BackupPlaceId", UUID)
"""Identifies one backup place."""

BatchCode = NewType("BatchCode", str)
"""The readable code of a batch, such as ST26-0625-a71f (D-348).

The code joins the survey's code, the month and day of the batch and four hexadecimal characters of
the batch's identifier.
"""

BatchId = NewType("BatchId", UUID)
"""Identifies one batch."""

BoundingBoxId = NewType("BoundingBoxId", UUID)
"""Identifies one bounding box."""

CalibrationId = NewType("CalibrationId", UUID)
"""Identifies one calibration."""

CameraEventId = NewType("CameraEventId", UUID)
"""Identifies one camera event."""

CameraId = NewType("CameraId", UUID)
"""Identifies one camera."""

CardId = NewType("CardId", UUID)
"""Identifies one card."""

CharacteristicId = NewType("CharacteristicId", UUID)
"""Identifies one characteristic."""

ClientId = NewType("ClientId", str)
"""Identifies a client registered at a storage provider, in the provider's form."""

ComputerId = NewType("ComputerId", UUID)
"""Identifies one computer."""

ComputerKeyId = NewType("ComputerKeyId", str)
"""Identifies a computer's key by its full fingerprint (D-580)."""

DatasetVersionId = NewType("DatasetVersionId", UUID)
"""Identifies one dataset version."""

DeploymentGroupId = NewType("DeploymentGroupId", UUID)
"""Identifies one deployment group."""

DeploymentId = NewType("DeploymentId", UUID)
"""Identifies one deployment."""

DetectorId = NewType("DetectorId", UUID)
"""Identifies one detector."""

EpicollectEntryId = NewType("EpicollectEntryId", str)
"""Identifies an entry of Epicollect5, in Epicollect5's form."""

EvaluationId = NewType("EvaluationId", UUID)
"""Identifies one evaluation."""

FieldOfASequenceId = NewType("FieldOfASequenceId", UUID)
"""Identifies one field of a sequence."""

FieldValueId = NewType("FieldValueId", UUID)
"""Identifies one field value."""

ImportDoubtId = NewType("ImportDoubtId", UUID)
"""Identifies one import doubt."""

IndividualId = NewType("IndividualId", UUID)
"""Identifies one individual."""

InferenceRunId = NewType("InferenceRunId", UUID)
"""Identifies one inference run."""

MediaId = NewType("MediaId", UUID)
"""Identifies one media."""

MemoryCardId = NewType("MemoryCardId", UUID)
"""Identifies one memory card."""

MergeId = NewType("MergeId", UUID)
"""Identifies one merge."""

MessageId = NewType("MessageId", UUID)
"""Identifies one message."""

ModelId = NewType("ModelId", UUID)
"""Identifies one model."""

NoticeId = NewType("NoticeId", UUID)
"""Identifies one notice."""

ObservationFieldId = NewType("ObservationFieldId", UUID)
"""Identifies one observation field."""

ObservationId = NewType("ObservationId", UUID)
"""Identifies one observation."""

OrganisationId = NewType("OrganisationId", UUID)
"""Identifies one organisation."""

OwnerId = NewType("OwnerId", UUID)
"""Identifies one owner."""

PartitionLockId = NewType("PartitionLockId", UUID)
"""Identifies one partition lock."""

PersonId = NewType("PersonId", UUID)
"""Identifies one person."""

PredictionId = NewType("PredictionId", UUID)
"""Identifies one prediction."""

PrioritisedSetId = NewType("PrioritisedSetId", UUID)
"""Identifies one prioritised set."""

PublishedPackageId = NewType("PublishedPackageId", UUID)
"""Identifies one published package."""

PurposeId = NewType("PurposeId", UUID)
"""Identifies one purpose."""

RecordId = NewType("RecordId", UUID)
"""Identifies one record."""

RetrainingRequestId = NewType("RetrainingRequestId", UUID)
"""Identifies one retraining request."""

RuleVersionNumber = NewType("RuleVersionNumber", int)
"""The number that identifies one consensus rule version."""

RunId = NewType("RunId", UUID)
"""Identifies one run."""

SequenceId = NewType("SequenceId", UUID)
"""Identifies one sequence."""

SpeciesGroupId = NewType("SpeciesGroupId", UUID)
"""Identifies one species group."""

SpeciesId = NewType("SpeciesId", UUID)
"""Identifies one species."""

StationId = NewType("StationId", UUID)
"""Identifies one station."""

StorageAccountId = NewType("StorageAccountId", str)
"""Identifies an account at a storage provider, in the provider's form."""

StoragePlaceId = NewType("StoragePlaceId", str)
"""Identifies a place of a storage provider, in the provider's form."""

SurveyId = NewType("SurveyId", UUID)
"""Identifies one survey."""

TaskId = NewType("TaskId", UUID)
"""Identifies one task."""

TaxonomicGroupId = NewType("TaxonomicGroupId", UUID)
"""Identifies one taxonomic group."""

ThreatCategoryProposalId = NewType("ThreatCategoryProposalId", UUID)
"""Identifies one threat category proposal."""

TrackId = NewType("TrackId", UUID)
"""Identifies one track."""

TrainingRunId = NewType("TrainingRunId", UUID)
"""Identifies one training run."""

VerifiedCopyId = NewType("VerifiedCopyId", UUID)
"""Identifies one verified copy, which Media makes of a medium on a backup place."""

VisitId = NewType("VisitId", UUID)
"""Identifies one visit."""

AcceptanceTargetId = NewType("AcceptanceTargetId", UUID)
"""Identifies one acceptance target."""
