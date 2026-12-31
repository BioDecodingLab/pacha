"""The weights of each model, as the records of Models and datasets give them (D-1056).

Models and datasets writes a record when a practitioner registers a model, deletes its weights
or deletes the model, and when a PACHA deletes a retired weights file for good (UC-27, UC-28).
Synchronisation and membership reads those records to know which weights every computer should
hold, and ``weight_files`` moves the files accordingly (S6 of D-1061).

Every computer judges a deletion when its record arrives, against the roles that its author
held at the record's arrival stamp, and a deletion outside those roles counts for nothing here
(D-370). A deletion that a coordinator's decision counts needs a role that its author had held by
the arrival of the decision (CE-7). A deletion that still waits for its arrival removes nothing,
because a weights file disappears only after the cloud store accepts the deletion (D-853).
"""

import sqlite3
import uuid
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from pacha.shared_kernel.bus import AnyHandlerFactory
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import ModelId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey
from pacha.synchronisation.role_matrix import ROLE_MATRIX
from pacha.synchronisation.store import MembershipRows

# The record types that Models and datasets writes. This module may not import that module
# (C14 of D-1066), so it names the types by the text that their records carry.
MODEL: Final = "Model"
WEIGHTS_DELETION: Final = "WeightsDeletion"
MODEL_REMOVAL: Final = "ModelRemoval"
FILE_DELETED_FOR_GOOD: Final = "FileDeletedForGood"

# Version 1 is the only version of each type so far, so each type has one reader (D-1093).
_READ_VERSION: Final = 1


class WeightsFlag(StrEnum):
    """The four flags of a model's row in ``model_weights``, each named as its column."""

    REGISTERED = "registered"
    RETIRED = "retired"
    REMOVED = "removed"
    GONE = "gone"


@dataclass(frozen=True, slots=True)
class ModelWeights:
    """What the records say of one model's weights.

    Attributes:
        model: The model.
        registered: A Model record of it counts.
        retired: A deletion of its weights counts (D-853).
        removed: A removal of the model counts (D-228).
        gone: A record says that its file left the cloud store for good (D-895).
    """

    model: ModelId
    registered: bool
    retired: bool
    removed: bool
    gone: bool

    @property
    def wanted(self) -> bool:
        """Whether every computer should hold the weights: registered, and neither deleted."""
        return self.registered and not (self.retired or self.removed)


@dataclass(frozen=True, slots=True)
class _Reaction:
    """What one record type changes in a model's row.

    Attributes:
        field: The body's field that names the model.
        flag: The column that a counted record sets.
        operation: The operation whose row of the role matrix judges the author at arrival; None
            for a record that the role matrix does not judge here.
    """

    field: str
    flag: WeightsFlag
    operation: str | None


_REACTIONS: Final = MappingProxyType(
    {
        MODEL: _Reaction("id", WeightsFlag.REGISTERED, None),
        WEIGHTS_DELETION: _Reaction("model", WeightsFlag.RETIRED, "delete_model_weights"),
        MODEL_REMOVAL: _Reaction("model", WeightsFlag.REMOVED, "delete_model"),
        FILE_DELETED_FOR_GOOD: _Reaction("model", WeightsFlag.GONE, None),
    }
)

# One fixed statement per flag, so no text of a record ever reaches the SQL.
_SET_FLAG: Final = MappingProxyType(
    {
        WeightsFlag.REGISTERED: 'UPDATE "model_weights" SET "registered" = 1 WHERE "model" = ?',
        WeightsFlag.RETIRED: 'UPDATE "model_weights" SET "retired" = 1 WHERE "model" = ?',
        WeightsFlag.REMOVED: 'UPDATE "model_weights" SET "removed" = 1 WHERE "model" = ?',
        WeightsFlag.GONE: 'UPDATE "model_weights" SET "gone" = 1 WHERE "model" = ?',
    }
)
_ADD_MODEL: Final = (
    'INSERT INTO "model_weights" ("model", "registered", "retired", "removed", "gone")'
    " VALUES (?, 0, 0, 0, 0) ON CONFLICT DO NOTHING"
)
_READ_MODELS: Final = (
    'SELECT "model", "registered", "retired", "removed", "gone" FROM "model_weights"'
    ' ORDER BY "model"'
)


class WeightsRows:
    """Reads and writes the rows of models' weights on one connection of the module's file."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Use a connection of the module's own file.

        Args:
            connection: The connection of the module's ``OwnFile``.
        """
        self._connection = connection

    def mark(self, model: ModelId, flag: WeightsFlag) -> None:
        """Set one flag of a model's row, and create the row first when the model has none.

        Setting a flag twice leaves the same row, so a record handled twice changes nothing
        (C52 of D-1079).

        Args:
            model: The model.
            flag: The flag that the record sets, such as ``WeightsFlag.RETIRED`` for a counted
                deletion of the weights.
        """
        self._connection.execute(_ADD_MODEL, (to_column(model),))
        self._connection.execute(_SET_FLAG[flag], (to_column(model),))

    def models(self) -> list[ModelWeights]:
        """List every model that a record names, in the order of its identifier.

        Returns:
            Each model with its flags.
        """
        rows = self._connection.execute(_READ_MODELS).fetchall()
        return [
            ModelWeights(ModelId(uuid.UUID(model)), *(bool(flag) for flag in flags))
            for model, *flags in rows
        ]


class WeightsHandler:
    """Sets a model's flag when a record of one type arrives and counts here.

    One class serves the four types, each with the field that names the model, the flag it sets
    and the operation whose row of the role matrix judges the author.
    """

    def __init__(self, own: OwnFile, reaction: _Reaction) -> None:
        """Make the handler of one type over the module's file.

        Args:
            own: The module's own file, open for writing.
            reaction: What the type changes.
        """
        self._own = own
        self._reaction = reaction

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Set the flag of a record that arrived and counts; leave the same row on a repeat.

        A waiting record changes nothing, since the cloud store has not accepted it yet (D-853).
        A record that failed the arrival check, whose author held none of the operation's roles
        at the arrival stamp, or whose body does not read changes nothing either (D-370). A record
        that a coordinator's decision counts needs a role that its author had held by then (CE-7).

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        # The bus hands a waiting record with neither an arrival key nor a verdict, so either
        # test alone finds it; the key's test stays because the role check reads its stamp.
        if arrival is None or record.verdict is not Verdict.COUNTS:
            return
        model = _model_named(record, self._reaction.field)
        if model is None:
            return
        operation = self._reaction.operation
        if operation is not None:
            rows = MembershipRows(self._own.connection)
            # A decision counts an act that came after its author's role had ended, so a role that
            # she had held is enough (CE-7).
            read = rows.roles_given_by if record.counted_by_decision else rows.roles_in_force
            if not ROLE_MATRIX.admits(operation, read(record.author, arrival.stamp)):
                return
        WeightsRows(self._own.connection).mark(model, self._reaction.flag)


def _model_named(record: Record, field: str) -> ModelId | None:
    """Read the model that a record names, or None when the record does not read.

    A handler that raised on a body it cannot read would hold every later record of the
    subscriber back for good, so such a record changes nothing.
    """
    named = record.body.get(field)
    if record.version != _READ_VERSION or not isinstance(named, str):
        return None
    try:
        return ModelId(uuid.UUID(named))
    except ValueError:
        return None


def _factory(reaction: _Reaction) -> AnyHandlerFactory[OwnFile]:
    """Make the factory of a handler, which the bus calls with the module's file."""
    return lambda own: WeightsHandler(own, reaction)


HANDLERS: Final = MappingProxyType(
    {record_type: _factory(reaction) for record_type, reaction in _REACTIONS.items()}
)
"""The handler of each record type of Models and datasets that moves or deletes weights."""
