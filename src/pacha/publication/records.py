"""The records that Publication and analysis writes, and the body of each type.

A command never writes the module's rows itself. It appends its records to the outbox, and the
subscriber of the module that owns the rows applies each record when the bus hands it over, on the
author's computer and on every other (D-1056, D-1057). Synchronisation and membership owns the
organisation, so it sets the default licences from the licence record; it reads the body by the
names of its fields and never imports this file (C14 of D-1066). Publication owns the published
packages and the release records, so its own handlers below keep one row for each record. A second
handing of a record changes nothing, and a record that the arrival check refuses removes only its
own row (C52 of D-1079, D-370). Version 1 is the only version of each type so far, so each type has
one reader (D-1093).
"""

import enum
import json
import uuid
from typing import Any, Final

from pydantic import JsonValue

from pacha.publication.domain import LicenceRecord, PublishedPackage, ReleaseRecord
from pacha.shared_kernel.enumerations import SamplingDesign
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    PublishedPackageId,
    RuleVersionNumber,
    SurveyId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

RECORD_VERSION: Final = 1
"""The version of every record type that this module writes. A change of a body raises it, and
each reader keeps one adapter for each older version (D-1093)."""


class RecordType(enum.StrEnum):
    """The record types that Publication and analysis writes."""

    LICENCE = "LicenceRecord"
    PACKAGE = "PublishedPackage"
    RELEASE = "ReleaseRecord"


class LicenceBody(FrozenModel):
    """The body of a LicenceRecord: the two licences that every later export starts with.

    Attributes:
        default_data_licence: The licence of the data, such as «CC BY 4.0»; empty while the
            organisation has set none (C20 of the conceptual model).
        default_media_licence: The licence of the media files, such as «CC BY-NC 4.0»; empty
            while the organisation has set none.
    """

    default_data_licence: str | None
    default_media_licence: str | None


class PublishedPackageBody(FrozenModel):
    """The body of a PublishedPackage record: one package published from PACHA (C78).

    Attributes:
        id: The package, which a later version names as the one it replaces.
        version_number: Its version number, such as «1.1».
        title: Its title.
        sampling_design: Its sampling design.
        surveys: The surveys of its design.
        observation_tags: The observation fields that it carries as tags.
        new_version_of: The package it is a new version of (A176), or None for a first version.
    """

    id: PublishedPackageId
    version_number: str
    title: str
    sampling_design: SamplingDesign
    surveys: frozenset[SurveyId]
    observation_tags: frozenset[ObservationFieldId]
    new_version_of: PublishedPackageId | None


class ReleaseBody(FrozenModel):
    """The body of a ReleaseRecord: the rule version and the record files that an export read.

    Attributes:
        id: The record's object, so a second handing writes no second row.
        consensus_rule_version: The version of the consensus rule that weighed the answers.
        record_files_read: The fingerprint of each record file that the export read.
    """

    id: uuid.UUID
    consensus_rule_version: RuleVersionNumber
    record_files_read: list[str]


def licence_body(licence: LicenceRecord) -> dict[str, JsonValue]:
    """Give a licence record's body as the JSON values that the record carries.

    Args:
        licence: The licence record.

    Returns:
        The body, with both licences.
    """
    body = LicenceBody(
        default_data_licence=licence.default_data_licence,
        default_media_licence=licence.default_media_licence,
    )
    return _as_json(body)


def package_body(package: PublishedPackage) -> dict[str, JsonValue]:
    """Give a published package's body as the JSON values that the record carries.

    Args:
        package: The package.

    Returns:
        The body. The surveys and the tags are sorted, so two computers write one text for the
        same package.
    """
    body = PublishedPackageBody(
        id=package.id,
        version_number=package.version_number,
        title=package.title,
        sampling_design=package.sampling_design,
        surveys=package.surveys,
        observation_tags=package.observation_tags,
        new_version_of=package.new_version_of,
    )
    return _as_json(body, "surveys", "observation_tags")


def release_body(release: ReleaseRecord) -> dict[str, JsonValue]:
    """Give a release record's body as the JSON values that the record carries.

    Args:
        release: The release record.

    Returns:
        The body.
    """
    body = ReleaseBody(
        id=release.id,
        consensus_rule_version=release.consensus_rule_version,
        record_files_read=release.record_files_read,
    )
    return _as_json(body)


def _as_json(body: FrozenModel, *sets: str) -> dict[str, JsonValue]:
    """Write a body as JSON values, sorting each named set, which JSON has no type for."""
    plain: dict[str, Any] = json.loads(body.model_dump_json())
    for name in sets:
        plain[name] = sorted(plain[name])
    return plain


def read_body[B: FrozenModel](kind: type[B], record: Record) -> B:
    """Read a record's body into its model, after checking the record's version.

    Args:
        kind: The body's class.
        record: The record.

    Returns:
        The body, checked by Pydantic in strict mode (D-1047).

    Raises:
        ValueError: When the version is not 1 or the body does not fit its type.
    """
    if record.version != RECORD_VERSION:
        message = f"Publication reads version 1 of {record.type}, not {record.version}"
        raise ValueError(message)
    return kind.model_validate_json(json.dumps(record.body))


class PackageHandler:
    """Keeps one row for each PublishedPackage record, which the next version number reads."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, whose transaction the subscriber opens around each handing.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the record's row, or drop it when the arrival check refused the record.

        A record that still waits keeps its row, so an export made before the arrival already
        offers the next number after it (UC-11 V2.2).

        Args:
            record: The PublishedPackage record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The row follows the record, never its place in the arrival order.
        body = read_body(PublishedPackageBody, record)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute("DELETE FROM published_package WHERE id = ?", (str(body.id),))
            return
        self._connection.execute(
            "INSERT OR REPLACE INTO published_package (id, version_number, title, sampling_design,"
            " surveys, observation_tags, new_version_of) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                str(body.id),
                body.version_number,
                body.title,
                to_column(body.sampling_design),
                to_column(body.surveys),
                to_column(body.observation_tags),
                to_column(body.new_version_of),
            ),
        )


class ReleaseHandler:
    """Keeps one row for each ReleaseRecord: the rule version and the files that an export read."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, whose transaction the subscriber opens around each handing.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the record's row, or drop it when the arrival check refused the record.

        Args:
            record: The ReleaseRecord; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The row follows the record, never its place in the arrival order.
        body = read_body(ReleaseBody, record)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute("DELETE FROM release_record WHERE id = ?", (str(body.id),))
            return
        self._connection.execute(
            "INSERT OR REPLACE INTO release_record (id, consensus_rule_version, record_files_read)"
            " VALUES (?, ?, ?)",
            (str(body.id), int(body.consensus_rule_version), to_column(body.record_files_read)),
        )
