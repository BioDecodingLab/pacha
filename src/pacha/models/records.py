"""The records of Models and datasets: what each act writes, and how a record becomes rows.

A command never writes its own rows. It appends records to the outbox, and the module's
subscriber applies each record to the module's file when the bus hands it over, on the author's
computer and on every other (D-1056, D-1057). Every handler keeps the record as a row of its own
and derives the model's row from the rows that remain. A second handing therefore changes nothing
(C52 of D-1079), and a record refused on arrival removes only its own row (D-370). Version 1 is
the only version of each type so far, so each type has one reader (D-1093).
"""

import enum
import json
import sqlite3
import uuid
from dataclasses import dataclass
from typing import Final

from pydantic import Field, JsonValue

from pacha.models.rules import declared_facts, is_local_use_only
from pacha.models.setting_rows import refresh_settings_of
from pacha.shared_kernel.dtos import ModelImportDeclaration
from pacha.shared_kernel.enumerations import DeclaredPart, ModelKind, ModelState
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    FieldValueId,
    ModelId,
    ObservationFieldId,
    OrganisationId,
    StationId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

RECORD_VERSION: Final = 1
"""The version of every record type that this module writes."""


class RecordType(enum.StrEnum):
    """The record types that Models and datasets writes for UC-08, UC-26, UC-27 and UC-28."""

    MODEL = "Model"
    MODEL_REMOVAL = "ModelRemoval"
    WEIGHTS_DELETION = "WeightsDeletion"
    FILE_DELETED_FOR_GOOD = "FileDeletedForGood"
    LINE_OF_VERSIONS = "LineOfVersions"
    DATASET_VERSION = "DatasetVersion"
    DATASET_VERSION_REMOVAL = "DatasetVersionRemoval"
    BEGUN_VERSION = "BegunVersion"
    BEGUN_VERSION_REMOVAL = "BegunVersionRemoval"
    # The acts of UC-26 keep the names that the contracts give their records, which the arrival
    # check reads to find the operation that may write each one (D-190).
    CURRENT_MODEL = "CurrentModel link of the job"
    COMPARISON_MODEL = "ComparisonModel link of the species job"
    DETECTOR_THRESHOLD = "Detector threshold"
    CHOICE_NOTICE = "ChoiceNotice"
    MODEL_TIMING = "ModelTiming"


class ModelBody(FrozenModel):
    """The body of a Model record: every attribute that the practitioner declares (C13).

    The attributes that PACHA derives stay out of the body: the state, whether the model is
    untested and whether its weights are retired (D-235). A change of the mapping writes a new
    Model record with the whole body, which supersedes the model's latest record (D-265).

    Attributes:
        id: The model.
        kind: Detector or classifier.
        name: The model's name, such as «MegaDetector».
        version: The model's version, such as «v6».
        model_size: Its size; each size is a model of its own (D-818).
        provenance: Where it comes from, as she stated it.
        public_source: The public source it downloads from; None for a file.
        licence: Its licence, as she gave it.
        local_use_only: Whether it stays on the organisation's computers (D-849).
        learned_from_own_photos: Whether it learned from the organisation's photos; None when
            nobody knows (D-922).
        declared_part: The part of the declared version it learned from.
        declared_version: The dataset version it learned from.
        stations_may_have_seen: The stations that an evaluation shows apart (UC-28 V3.2).
        organisation: The organisation that owns it (A188).
        jobs: The fields whose values its categories map to (A132).
        mapped_value: The value of its job that each of its categories stands for (A134).
        reads_detector: The detector whose boxes a classifier reads (A133); None for a detector.
    """

    id: ModelId
    kind: ModelKind
    name: str
    version: str
    model_size: str
    provenance: str
    public_source: str | None
    licence: str
    local_use_only: bool
    learned_from_own_photos: bool | None
    declared_part: DeclaredPart | None
    declared_version: DatasetVersionId | None
    stations_may_have_seen: frozenset[StationId]
    organisation: OrganisationId
    jobs: frozenset[ObservationFieldId]
    mapped_value: dict[str, FieldValueId]
    reads_detector: ModelId | None

    def as_json(self) -> dict[str, JsonValue]:
        """Give the body as JSON values, with each set sorted so the record reads the same.

        Returns:
            The body of the record.
        """
        plain = json.loads(self.model_dump_json())
        for name in ("stations_may_have_seen", "jobs"):
            plain[name] = sorted(plain[name])
        body: dict[str, JsonValue] = plain
        return body


def new_model_body(declaration: ModelImportDeclaration, organisation: OrganisationId) -> ModelBody:
    """Build the body of a new model's record from the practitioner's declaration (Q1 to Q15).

    Args:
        declaration: What she declared at the import.
        organisation: The organisation of the data folder, which owns the model (A188).

    Returns:
        The body, with a new identifier.
    """
    facts = declared_facts(declaration.declared_training)
    to_import = declaration.model_to_import
    detector = declaration.detector
    return ModelBody(
        id=ModelId(uuid.uuid4()),
        kind=declaration.model_kind,
        name=to_import.model_name,
        version=to_import.model_version,
        model_size=to_import.model_size,
        provenance=declaration.provenance,
        public_source=to_import.public_source,
        licence=declaration.licence,
        local_use_only=is_local_use_only(declaration.licence),
        learned_from_own_photos=facts.learned_from_own_photos,
        declared_part=facts.declared_part,
        declared_version=facts.declared_version,
        stations_may_have_seen=facts.stations_may_have_seen,
        organisation=organisation,
        # The mapped values belong to the one job she named, so the jobs follow from it (A132).
        jobs=frozenset({declaration.job}),
        mapped_value={line.model_category: line.mapped_value for line in declaration.mapping},
        reads_detector=None if detector is None else ModelId(detector),
    )


class ModelNamed(FrozenModel):
    """The body of a removal of a model, or of a deletion of its weights.

    Attributes:
        model: The model that the act names.
    """

    model: ModelId


class FileGoneBody(FrozenModel):
    """The body of a FileDeletedForGood record: the weights file is gone from the cloud store.

    Attributes:
        id: The record's object, so a second handing writes no second row.
        model: The model whose weights file is gone.
        space_freed: The bytes that the file had when its author deleted it, the size that the
            design calls spaceFreed and the Desktop shell reads (UC-27 V2.2). The record keeps
            it because the listing of the cloud store reads 0 once a record says the file left
            (D-895), and the screen of a removal still shows the size (UC-28 V1.2).
    """

    id: uuid.UUID
    model: ModelId
    space_freed: int = Field(ge=0)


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
        message = f"Models and datasets reads version 1 of {record.type}, not {record.version}"
        raise ValueError(message)
    return kind.model_validate_json(json.dumps(record.body))


# The model's row takes these columns from its latest record. The other columns are derived:
# the state, the untested mark and the retired weights change only through other acts (D-235).
_DECLARED: Final = (
    "name",
    "version",
    "model_size",
    "licence",
    "public_source",
    "local_use_only",
    "imported_public",
    "learned_from_own_photos",
    "declared_part",
    "provenance",
    "jobs",
    "mapped_value",
    "stations_may_have_seen",
    "organisation",
    "declared_version",
)

_UPSERT_MODEL: Final = """
INSERT INTO model (
  id, name, version, model_size, licence, public_source, local_use_only, imported_public,
  learned_from_own_photos, declared_part, provenance, jobs, mapped_value,
  stations_may_have_seen, organisation, declared_version, weights_retired, untested, state
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (id) DO UPDATE SET
  name = excluded.name,
  version = excluded.version,
  model_size = excluded.model_size,
  licence = excluded.licence,
  public_source = excluded.public_source,
  local_use_only = excluded.local_use_only,
  imported_public = excluded.imported_public,
  learned_from_own_photos = excluded.learned_from_own_photos,
  declared_part = excluded.declared_part,
  provenance = excluded.provenance,
  jobs = excluded.jobs,
  mapped_value = excluded.mapped_value,
  stations_may_have_seen = excluded.stations_may_have_seen,
  organisation = excluded.organisation,
  declared_version = excluded.declared_version
"""

# The latest record of a model by trusted time, the record's identifier breaking a tie, the
# order that every computer shares (D-371, D-1091).
_LATEST_BODY: Final = (
    "SELECT body FROM model_record WHERE model = ? ORDER BY recorded_at DESC, record DESC LIMIT 1"
)

# A model's weights are retired once a deletion of them or a removal of the model counts on
# arrival (D-853, UC-28 V1.2).
_RETIRED: Final = (
    "UPDATE model SET weights_retired = ("
    "EXISTS (SELECT 1 FROM weights_deletion WHERE model = :model AND counted) OR "
    "EXISTS (SELECT 1 FROM model_removal WHERE model = :model AND counted)"
    ") WHERE id = :model"
)

_FORGET_MODEL: Final = (
    "DELETE FROM classifier WHERE id = ?",
    "DELETE FROM detector WHERE id = ?",
    "DELETE FROM model WHERE id = ?",
)


def refresh_model(connection: sqlite3.Connection, model: ModelId) -> None:
    """Derive a model's rows from its latest Model record that is not refused.

    A new model starts Registered and untested, with its weights in place (s12.6.2; D-851). A
    later record changes only what the practitioner declares. A model whose every record was
    refused loses its rows.

    Args:
        connection: The module's file, inside the subscriber's transaction.
        model: The model.
    """
    found = connection.execute(_LATEST_BODY, (str(model),)).fetchone()
    if found is None:
        for statement in _FORGET_MODEL:
            connection.execute(statement, (str(model),))
        return
    body = ModelBody.model_validate_json(str(found[0]))
    declared = {name: getattr(body, name, None) for name in _DECLARED}
    declared["imported_public"] = body.public_source is not None
    values = [to_column(body.id), *(to_column(declared[name]) for name in _DECLARED)]
    connection.execute(_UPSERT_MODEL, (*values, 0, 1, ModelState.REGISTERED.value))
    if body.kind is ModelKind.DETECTOR:
        connection.execute("INSERT OR IGNORE INTO detector (id) VALUES (?)", (str(body.id),))
    else:
        connection.execute(
            "INSERT INTO classifier (id, reads_detector) VALUES (?, ?)"
            " ON CONFLICT (id) DO UPDATE SET reads_detector = excluded.reads_detector",
            (str(body.id), str(body.reads_detector)),
        )
    connection.execute(_RETIRED, {"model": str(model)})
    # A change of a setting may have arrived before the record that registers the model.
    refresh_settings_of(connection, model)


class _Handler:
    """What every handler of the module holds: the connection of the subscriber's file."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's file, whose transaction the subscriber opens around each handing.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection


class ModelHandler(_Handler):
    """Keeps each Model record and derives the model's row from its latest one (UC-28)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the record, or drop it when refused, then derive the model's row again.

        Args:
            record: The Model record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The record's own time orders it, so its arrival position changes nothing.
        body = read_body(ModelBody, record)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM model_record WHERE record = ?", (str(record.identifier),)
            )
        else:
            self._connection.execute(
                "INSERT OR IGNORE INTO model_record (record, model, recorded_at, body)"
                " VALUES (?, ?, ?, ?)",
                (
                    str(record.identifier),
                    str(body.id),
                    to_column(record.time),
                    body.model_dump_json(),
                ),
            )
        refresh_model(self._connection, body.id)


@dataclass(frozen=True)
class ActTable:
    """The statements of one kind of act on a model that waits for its arrival.

    Attributes:
        keep: Keeps an act, or marks it counted when it arrives; its parameters are the record,
            the model, the person, the trusted time (D-371) and the counted flag.
        drop: Drops an act refused on arrival; its parameter is the record.
    """

    keep: str
    drop: str


REMOVALS: Final = ActTable(
    keep="INSERT INTO model_removal (record, model, removed_by, removed_at, counted)"
    " VALUES (?, ?, ?, ?, ?) ON CONFLICT (record) DO UPDATE SET counted = excluded.counted",
    drop="DELETE FROM model_removal WHERE record = ?",
)
"""The removals of models, which remove a model once they count (UC-28 V1, D-228)."""

DELETIONS: Final = ActTable(
    keep="INSERT INTO weights_deletion (record, model, asked_by, asked_at, counted)"
    " VALUES (?, ?, ?, ?, ?) ON CONFLICT (record) DO UPDATE SET counted = excluded.counted",
    drop="DELETE FROM weights_deletion WHERE record = ?",
)
"""The deletions of weights, which retire a model's weights once they count (UC-27, D-853)."""


class ActHandler(_Handler):
    """Keeps an act on a model that waits for its arrival, and retires its weights once it counts.

    A waiting act shows at once, so a second deletion of the same weights is refused (UC-27 E3).
    The act counts only once its record arrives and passes the check; a refused act removes
    nothing and leaves no row (D-370, D-853).
    """

    def __init__(self, own: OwnFile, table: ActTable) -> None:
        """Keep the module's file and the table of the act.

        Args:
            own: The module's own file.
            table: The statements of this kind of act.
        """
        super().__init__(own)
        self._table = table

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep, mark counted or drop the act's row, then derive the model's weights again.

        Args:
            record: The act's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        model = read_body(ModelNamed, record).model
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(self._table.drop, (str(record.identifier),))
        else:
            act = (str(record.identifier), str(model), str(record.author), to_column(record.time))
            self._connection.execute(self._table.keep, (*act, int(arrival is not None)))
        self._connection.execute(_RETIRED, {"model": str(model)})


class FileGoneWithSizeHandler(_Handler):
    """Keeps the record that a retired weights file is gone from the cloud store, with its size.

    This handler replaces the one that kept no size, so the module's file finds its declaration
    changed and derives the rows again (C13 of D-1066, D-895).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the row of the record, or drop it when refused.

        Args:
            record: The FileDeletedForGood record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The file is gone once its author deleted it, whatever the arrival.
        body = read_body(FileGoneBody, record)
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM file_deleted_for_good WHERE id = ?", (str(body.id),)
            )
            return
        self._connection.execute(
            "INSERT OR IGNORE INTO file_deleted_for_good"
            " (id, model, deleted_by, deleted_at, space_freed) VALUES (?, ?, ?, ?, ?)",
            (
                str(body.id),
                str(body.model),
                str(record.author),
                to_column(record.time),
                body.space_freed,
            ),
        )
