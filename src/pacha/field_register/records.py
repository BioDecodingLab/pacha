"""The records of the Field register: how an object becomes a record and a record a row.

The Field register is an active record behind a service layer (D-1050): each object of the module
is one row of its own file. The object never writes that row itself. A command appends the
object's record to the outbox, and the module's subscriber applies the record to the row, so the
rows always follow from the records, on the author's computer and on every other (D-1056).

A record of one of these types carries its object's row as its body: one key per column, named as
the column, in the form that the column keeps (pacha.shared_kernel.files.to_column), except
the columns that the row takes from the record's envelope (ENVELOPE_COLUMNS). The links of
association A2, between surveys and deployments, change one by one: a deployment's record whose
act changes its surveys carries «added_surveys» and «removed_surveys», and a survey's record that
changes its deployments carries «added_deployments» and «removed_deployments». A record therefore
never undoes a link that another computer's act made meanwhile (D-609). Version 1 is the only
version of each type so far, so each type has one reader (D-1093).

Two acts record no row of their own. A reference distance is a value that Media writes into its own
file (D-1088), and the yearly answer on the register's notes has no class in the conceptual model
(UC-51 V6). Their records carry a body of their own, which a Pydantic model below fixes.

Some columns only coordinators may read, such as a station's exact position (D-354, D-874) or the
name of a person typed by hand as a contributor (D-928). The shared folder never holds them, so the
record of such an object leaves them out, and a second record, of the type named with
«ForCoordinators», carries the whole row for the coordinators' folder. Either record may arrive
first, and the row ends the same (see RowHandler).
"""

import dataclasses
import datetime as dt
import json
import sqlite3
import types
import typing
import uuid
from collections.abc import Callable, Mapping, Sequence
from enum import Enum
from typing import Final

import peewee
from pydantic import BaseModel, JsonValue, model_validator

from pacha.field_register import domain
from pacha.field_register.ports import Outbox
from pacha.field_register.tables import (
    CameraEventRow,
    CameraMakeRow,
    CameraModelRow,
    CameraRow,
    CameraSpellingRow,
    ContributorRow,
    DeploymentRow,
    EpicollectEntryRow,
    HabitatRow,
    KeptAnswerRow,
    OwnerRow,
    PeriodWithoutWorkRow,
    StationRow,
    SurveyDeploymentsRow,
    SurveyRow,
    VisitRow,
)
from pacha.shared_kernel.enumerations import (
    CameraEventKind,
    CameraState,
    ContributorKind,
    DeploymentState,
    FileState,
    RegisterNotesAnswer,
    VisitAction,
)
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.frozen import FrozenModel
from pacha.shared_kernel.identifiers import ComputerKeyId, MediaId, PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import ArrivalKey, Interval

RECORD_VERSION: Final = 1
"""The version of every record type that this module writes."""

SURVEYS: Final = "surveys"
"""The attribute of a deployment that names its surveys, the links of association A2."""

SURVEYS_READ: Final = "surveys_read"
"""The attribute of a deployment that names the surveys it held when the act read it (A2)."""

ADDED_SURVEYS: Final = "added_surveys"
"""The key of a deployment's record that lists the surveys its act adds it to (A2)."""

REMOVED_SURVEYS: Final = "removed_surveys"
"""The key of a deployment's record that lists the surveys its act removes it from (A2)."""

ADDED_DEPLOYMENTS: Final = "added_deployments"
"""The key of a survey's record that lists the deployments the change adds to it (A2)."""

REMOVED_DEPLOYMENTS: Final = "removed_deployments"
"""The key of a survey's record that lists the deployments the change removes from it (A2)."""

type Entity = (
    domain.Survey
    | domain.Contributor
    | domain.Camera
    | domain.CameraMake
    | domain.CameraModel
    | domain.Owner
    | domain.CameraSpelling
    | domain.CameraEvent
    | domain.Station
    | domain.Deployment
    | domain.Visit
    | domain.PeriodWithoutWork
    | domain.Habitat
    | domain.KeptAnswer
    | domain.EpicollectEntry
    | Removal
)
"""An object of the module that a record of its own carries, or the removal of one."""

# Each record type is the name of its class, and its row model is the class's table. A new type
# is one line here (C13 of D-1066).
ROW_OF: Final[Mapping[str, type[peewee.Model]]] = types.MappingProxyType(
    {
        "Survey": SurveyRow,
        "Contributor": ContributorRow,
        "Camera": CameraRow,
        "CameraMake": CameraMakeRow,
        "CameraModel": CameraModelRow,
        "Owner": OwnerRow,
        "CameraSpelling": CameraSpellingRow,
        "CameraEvent": CameraEventRow,
        "Station": StationRow,
        "Deployment": DeploymentRow,
        "Visit": VisitRow,
        "PeriodWithoutWork": PeriodWithoutWorkRow,
        "Habitat": HabitatRow,
        "KeptAnswer": KeptAnswerRow,
        "EpicollectEntry": EpicollectEntryRow,
    }
)

REFERENCE_DISTANCE: Final = "ReferenceDistance"
"""The type of the record of a reference distance, which Media applies to its medium (D-1088)."""

NOTES_ANSWER: Final = "RegisterNotesAnswer"
"""The type of the record of the yearly answer on the register's notes (UC-51 V6.3)."""

RECORD: Final = "record"
"""The column of a row that keeps the identifier of the shared record that last wrote the row."""

# The columns that a row takes from the envelope of the record that writes it, never from the
# body: the record itself and the record that it supersedes. A change of the object names the
# first as the record it supersedes, and the undo of a restore reads the second (D-580, D-674).
# A table that keeps them gains the columns, and the handler fills them (the planner's ruling of
# 18 November 2026 under D-1114).
ENVELOPE_COLUMNS: Final = frozenset({RECORD, "superseded_record"})

FOR_COORDINATORS: Final = "ForCoordinators"
"""The end of the name of a record type that carries a whole row for the coordinators' folder."""

# The columns that only coordinators read, by record type. The class diagram keeps a station's
# location name, exact position, exact height and random code, a camera's comment and a survey's
# area for coordinators, and a deployment's field team stays in their folder (D-354, D-874, Q13
# of create_deployment). The name of a person typed by hand as a contributor stays there too
# (D-928), and so does a habitat's name, which members know by its number alone (D-999). The
# answers that the field form keeps as written (D-650) go to the coordinators' folder, which
# only a coordinator reads (UC-13 main step 2, V9.4). A type that gains such a column adds it
# here (C13 of D-1066).
COORDINATORS_ONLY: Final[Mapping[str, frozenset[str]]] = types.MappingProxyType(
    {
        "Station": frozenset({"location_name", "position", "altitude_metres", "random_code"}),
        "Deployment": frozenset({"setup_by"}),
        "Camera": frozenset({"comment"}),
        "Survey": frozenset({"area"}),
        "Contributor": frozenset({"name"}),
        "Habitat": frozenset({"name"}),
        "KeptAnswer": frozenset({"text", "recording"}),
        "EpicollectEntry": frozenset({"station_name", "gps_reading", "altitude_metres"}),
    }
)

# The types whose whole record goes only to the coordinators' folder: an entry's typed station
# name stays there (UC-13 V9.4, D-874), and the class diagram makes it mandatory. Only
# coordinators register entries (UC-13 pre), so whoever checks an entry holds that folder.
ONLY_FOR_COORDINATORS: Final = frozenset({"EpicollectEntry"})

# The rows of a type that share their columns of COORDINATORS_ONLY with every member. Everyone
# sees an institution's name, while a typed person's name stays with the coordinators (D-928). A
# member counts as a person and loses nothing, since lists show a member's display name from the
# membership. A type that shares some rows adds its test here (C13 of D-1066).
type _RowTest = Callable[[Mapping[str, object]], bool]
_SHARED_ROWS: Final[Mapping[str, _RowTest]] = types.MappingProxyType(
    {"Contributor": lambda row: row.get("kind") == ContributorKind.INSTITUTION.value}
)

REMOVAL: Final = "Removal"
"""The end of the name of a record type that removes one object's row (D-228)."""

# The types whose objects a later act may remove: a corrected retrieval and an undone restore
# remove the period without work that a failed retrieval added (D-784, D-674). A removable type
# is one line here (C13 of D-1066).
REMOVABLE: Final = frozenset({"PeriodWithoutWork"})

REMOVAL_RECORD_TYPES: Final = frozenset(f"{kind}{REMOVAL}" for kind in REMOVABLE)
"""The record types that remove a row, such as «PeriodWithoutWorkRemoval»."""


@dataclasses.dataclass(frozen=True)
class Removal:
    """The removal of one object of the module, which its record names by type and identifier.

    The removal is a record of its own, so every computer drops the same row, and the object's
    earlier records stay in the record files as its history (D-228, D-265). Example: the removal
    of the period without work that a retrieval typed as failed added, once the coordinator
    corrects the result to working.

    Attributes:
        kind: The record type of the removed object, one of REMOVABLE.
        id: The removed object's identifier.
    """

    kind: str
    id: uuid.UUID

    def __post_init__(self) -> None:
        """Refuse a removal of a type that no act removes.

        Raises:
            ValueError: The type is not in REMOVABLE.
        """
        if self.kind not in REMOVABLE:
            message = f"no act of the Field register removes a {self.kind}"
            raise ValueError(message)


COORDINATOR_RECORD_TYPES: Final = frozenset(
    f"{kind}{FOR_COORDINATORS}" for kind in COORDINATORS_ONLY
)
"""The record types that the outbox's folder rule must send to the coordinators' folder."""

# The state that a camera's latest event leaves (Camera.state, D-612). Only the events that this
# module records so far have a row; the task that records another kind adds its row.
_STATE_AFTER: Final[Mapping[CameraEventKind, CameraState]] = types.MappingProxyType(
    {
        CameraEventKind.REGISTERED: CameraState.REGISTERED,
        CameraEventKind.RETRIEVED_AND_WORKING: CameraState.REGISTERED,
        CameraEventKind.RETRIEVED_AND_FAILED: CameraState.FAULTY,
    }
)

_COLUMN_TYPES: Final[Mapping[type[peewee.Field], tuple[type, ...]]] = types.MappingProxyType(
    {
        peewee.TextField: (str,),
        peewee.IntegerField: (int,),
        peewee.FloatField: (float, int),
        peewee.BooleanField: (int,),
    }
)


def type_of(entity: Entity) -> str:
    """Give the record type of an object, which is the name of its class.

    Args:
        entity: The object.

    Returns:
        The type, such as «Deployment».
    """
    return type(entity).__name__


def body_of(entity: Entity) -> dict[str, JsonValue]:
    """Give the body of an object's record: its row without the columns that only coordinators read.

    Args:
        entity: The object.

    Returns:
        One key per column of the object's table that every member may read, and the links of
        association A2 that the act adds and removes.
    """
    whole = whole_body_of(entity)
    hidden = hidden_columns(type_of(entity), whole)
    body = {name: value for name, value in whole.items() if name not in hidden}
    if isinstance(entity, domain.Deployment):
        joined, left = entity.surveys - entity.surveys_read, entity.surveys_read - entity.surveys
        body.update(_link_change(ADDED_SURVEYS, joined, REMOVED_SURVEYS, left))
    if isinstance(entity, domain.Survey):
        added, removed = entity.regrouping.added, entity.regrouping.removed
        body.update(_link_change(ADDED_DEPLOYMENTS, added, REMOVED_DEPLOYMENTS, removed))
    return body


def _link_change(
    added_key: str, added: frozenset[uuid.UUID], removed_key: str, removed: frozenset[uuid.UUID]
) -> dict[str, JsonValue]:
    """Give the keys of a change of links, or none when the act changes no link."""
    if not added and not removed:
        return {}
    return {
        added_key: [str(item) for item in sorted(added)],
        removed_key: [str(item) for item in sorted(removed)],
    }


def hidden_columns(record_type: str, row: Mapping[str, object]) -> frozenset[str]:
    """Name the columns of one row that only coordinators read.

    Args:
        record_type: The type of the row's record, without «ForCoordinators».
        row: The row's columns, as a record's body gives them.

    Returns:
        The columns that the shared record leaves out, such as a typed person's name; none for an
        institution that contributes to a survey.
    """
    shared = _SHARED_ROWS.get(record_type)
    if shared is not None and shared(row):
        return frozenset()
    return COORDINATORS_ONLY.get(record_type, frozenset())


def whole_body_of(entity: Entity) -> dict[str, JsonValue]:
    """Give an object's whole row, column by column: the body of its record for coordinators.

    Args:
        entity: The object.

    Returns:
        One key per column of the object's table.
    """
    model = ROW_OF[type_of(entity)]
    # pylint: disable-next=protected-access  # Peewee keeps the columns in _meta.
    columns = model._meta.sorted_field_names  # noqa: SLF001  # Peewee keeps the columns in _meta.
    body: dict[str, JsonValue] = {}
    for name in columns:
        if name in ENVELOPE_COLUMNS:
            continue
        value = to_column(getattr(entity, name))
        # No column of this module keeps bytes, so every value is a JSON value.
        if isinstance(value, bytes):
            message = f"the column {name} of {type_of(entity)} would keep bytes"
            raise TypeError(message)
        body[name] = value
    return body


def entity_of[E: Entity](kind: type[E], row: peewee.Model) -> E:
    """Read an object from its row: the inverse of body_of.

    Args:
        kind: The object's class.
        row: Its row, as Peewee read it.

    Returns:
        The object; a deployment takes its surveys from the link table, as the ones it read.
    """
    hints = typing.get_type_hints(kind)
    values: dict[str, object] = {}
    linked: frozenset[uuid.UUID] | None = None
    for item in dataclasses.fields(kind):
        if item.name in {SURVEYS, SURVEYS_READ}:
            # Both start as the row's links, so the act's record names only what it changes (D-609).
            if linked is None:
                linked = _surveys_of(str(getattr(row, "id")))  # noqa: B009  # Peewee's Model declares no id.
            values[item.name] = linked
        elif not item.metadata.get(domain.NO_COLUMN):
            values[item.name] = from_column(hints[item.name], getattr(row, item.name))
    # The values come from the row by the attribute types, which mypy cannot follow through a
    # dictionary, so the cast states what the loop above built.
    return typing.cast("Callable[..., E]", kind)(**values)


def from_column(hint: object, value: object) -> object:  # One return per form.
    """Read a column's value back into the type that the class diagram gives the attribute.

    Args:
        hint: The attribute's type, as typing.get_type_hints resolves it.
        value: The column's value.

    Returns:
        The value in that type.

    Raises:
        TypeError: When the type has a form that no column of the module keeps.
    """
    if value is None:
        return None
    arguments = typing.get_args(hint)
    if typing.get_origin(hint) in {typing.Union, types.UnionType}:
        return from_column(next(a for a in arguments if a is not types.NoneType), value)
    if isinstance(hint, typing.NewType):
        return from_column(hint.__supertype__, value)
    if typing.get_origin(hint) is Interval:
        plain = json.loads(str(value))
        start, end = (_from_json(arguments[0], plain[key]) for key in ("start", "end"))
        return Interval(start, end)
    return _from_json(hint, value)


def _from_json(hint: object, value: object) -> object:
    """Read one plain value, as a column or a JSON text holds it, into its type."""
    if value is None:
        return None
    readers: dict[object, Callable[[typing.Any], object]] = {
        uuid.UUID: lambda text: uuid.UUID(str(text)),
        dt.datetime: lambda text: dt.datetime.fromisoformat(str(text)),
        dt.date: lambda text: dt.date.fromisoformat(str(text)),
        dt.timedelta: lambda number: dt.timedelta(microseconds=int(number)),
        bool: bool,
        int: int,
        float: float,
        str: str,
    }
    if hint in readers:
        return readers[hint](value)
    if isinstance(hint, type) and issubclass(hint, Enum):
        return hint(value)
    if isinstance(hint, type) and issubclass(hint, BaseModel):
        return hint.model_validate_json(str(value))
    message = f"no column of the Field register keeps a value of type {hint!r}"
    raise TypeError(message)


def _surveys_of(deployment: str) -> frozenset[uuid.UUID]:
    """Read the surveys of a deployment from the link table of association A2."""
    links = SurveyDeploymentsRow.select().where(SurveyDeploymentsRow.deployment == deployment)
    # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
    return frozenset(uuid.UUID(link.survey) for link in links)


@dataclasses.dataclass(frozen=True)
class RecordWriter:
    """Turns the objects of one act into records and appends them to the outbox together.

    Attributes:
        outbox: The outbox of Synchronisation and membership.
        clock: The trusted clock, which dates each record (D-371).
        key: This computer's key, by its full fingerprint (D-580).
    """

    outbox: Outbox
    clock: TrustedClock
    key: ComputerKeyId

    def append(self, author: PersonId, *entities: Entity) -> list[Record]:
        """Append the records of one act, in the order of its objects.

        An object's links point only to objects earlier in the order or already recorded, so a
        computer that applies the records in that order never meets a link to a missing row. An
        object that a shared record already wrote names that record as the one its new shared
        record supersedes (D-580).

        Args:
            author: The person who made the act.
            *entities: The objects that the act creates or changes.

        Returns:
            The records appended, in their order.
        """
        bodies: list[tuple[str, dict[str, JsonValue], RecordId | None]] = []
        for entity in entities:
            if isinstance(entity, Removal):
                bodies.append((f"{entity.kind}{REMOVAL}", {"id": str(entity.id)}, None))
                continue
            kind, whole = type_of(entity), whole_body_of(entity)
            if kind not in ONLY_FOR_COORDINATORS:
                bodies.append((kind, body_of(entity), superseded_by(entity)))
            if hidden_columns(kind, whole):
                bodies.append((f"{kind}{FOR_COORDINATORS}", whole, None))
        return self._append_all(author, bodies)

    def append_bodies(
        self, author: PersonId, *bodies: tuple[str, dict[str, JsonValue]]
    ) -> list[Record]:
        """Append the records of one act from their types and bodies, in the order given.

        An act whose record carries no row of the module, such as a reference distance, gives its
        body here; append gives the bodies of the module's objects. Such a record supersedes none.

        Args:
            author: The person who made the act.
            *bodies: The type and the body of each record.

        Returns:
            The records appended, in their order.
        """
        return self._append_all(author, [(kind, body, None) for kind, body in bodies])

    def _append_all(
        self,
        author: PersonId,
        bodies: Sequence[tuple[str, dict[str, JsonValue], RecordId | None]],
    ) -> list[Record]:
        records = [
            make_record(
                self.clock,
                record_type=kind,
                version=RECORD_VERSION,
                author=author,
                key=self.key,
                body=body,
                superseded_record=superseded,
            )
            for kind, body, superseded in bodies
        ]
        self.outbox.append(*records)
        return records


def superseded_by(entity: Entity) -> RecordId | None:
    """Name the record that a new shared record of an object supersedes.

    Args:
        entity: The object, as the act changes it.

    Returns:
        The shared record that last wrote the object's row, or None for an object that keeps no
        such record, such as a new one.
    """
    written = getattr(entity, RECORD, None)
    return RecordId(written) if isinstance(written, uuid.UUID) else None


class RowHandler:
    """Applies a record of one of the module's own types to its row (D-1056, D-1057).

    The handler writes the record's body as the row with the body's identifier, so a second
    handing of the record leaves the same row (C52 of D-1079). A record that the arrival check
    refuses changes nothing. A record that touches a camera derives the camera's state again.

    The record for coordinators and the shared record of one object may arrive in either order,
    since they travel in two folders. The shared record writes only its own columns over a row,
    and the record for coordinators fills a missing row whole but otherwise writes only the
    columns that the shared record leaves out. Both orders therefore leave the same row, and a
    computer without the coordinators' folder keeps those columns empty.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Apply one record to its row.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.

        Raises:
            ValueError: When the record's version or body does not fit its type.
        """
        del arrival  # The row follows from the body alone, so the position changes nothing.
        if record.verdict is Verdict.NOT_COUNTED:
            return
        if record.version != RECORD_VERSION:
            message = f"the Field register reads version 1 of {record.type}, not {record.version}"
            raise ValueError(message)
        if record.type in REMOVAL_RECORD_TYPES:
            _remove(record)
            return
        kind = record.type.removesuffix(FOR_COORDINATORS)
        whole = kind != record.type
        model = ROW_OF[kind]
        body = dict(record.body)
        hidden = hidden_columns(kind, body)
        # RecordWriter writes a record for coordinators only for a row with hidden columns, such
        # as a typed person's, so one for an institution does not fit its type.
        if whole and not hidden:
            message = f"{record.type} record {record.identifier} hides no column of its row"
            raise ValueError(message)
        if not whole and kind in ONLY_FOR_COORDINATORS:
            message = f"a {kind} record travels only to the coordinators' folder"
            raise ValueError(message)
        change = _link_change_of(record, body)
        # pylint: disable-next=protected-access  # Peewee keeps a model's fields in _meta.
        fields: Mapping[str, peewee.Field] = model._meta.fields  # noqa: SLF001  # Peewee keeps them there.
        keys = set(fields) - ENVELOPE_COLUMNS
        _check_columns(record, fields, keys if whole else keys - hidden, body)
        if not whole:
            body.update(_envelope_columns(record, fields))
        over = hidden if whole else set(body) - {"id"}
        # update_deployment may correct a deployment's station or camera (its Q2 and Q1). The
        # station loses the deployment's sightings (D-949), and the camera is free again, which
        # it must show to take a new placement (D-612). Both are derived again below, so the
        # handler reads them before the row changes.
        before = _named_before(kind, body)
        model.insert(**body).on_conflict(
            conflict_target=[fields["id"]], preserve=[fields[name] for name in sorted(over)]
        ).execute()
        if change is not None:
            _change_links(kind, str(body["id"]), *change)
        _derive_again(self._own.database, kind, body, before)


def _derive_again(
    database: peewee.Database,
    kind: str,
    body: Mapping[str, object],
    before: tuple[set[str], set[str]],
) -> None:
    """Derive again the states and protections that a record's new row may change elsewhere."""
    stations_before, cameras_before = before
    for camera in sorted({*cameras_before, *_cameras_touched(kind, body)}):
        refresh_camera_state(camera)
    # A deployment's or a station's record carries the state and the protection that its
    # author's computer derived, which may lag the records here, so both are derived again. A
    # visit's record may change its deployment's state too, through the retrieval's card (D-679).
    if kind in {"Visit", "Deployment"}:
        deployment = str(body["deployment" if kind == "Visit" else "id"])
        derive_ingested(deployment)
        refresh_deployment_state(database, deployment)
    if kind == "Deployment":
        for station in sorted({str(body["station"]), *stations_before}):
            refresh_station_protection(database, station)
    elif kind == "Station":
        refresh_station_protection(database, str(body["id"]))


def _named_before(record_type: str, body: Mapping[str, object]) -> tuple[set[str], set[str]]:
    """Give the station and the camera that a deployment's row names before its record.

    A record of another type, or a deployment's first record, finds no row and names neither.
    """
    if record_type != "Deployment":
        return set(), set()
    row = DeploymentRow.get_or_none(DeploymentRow.id == str(body["id"]))
    return (set(), set()) if row is None else ({str(row.station)}, {str(row.camera)})


def _remove(record: Record) -> None:
    """Drop the row that a removal record names; a second handing finds no row to drop."""
    identifier = record.body.get("id")
    if set(record.body) != {"id"} or not isinstance(identifier, str):
        message = f"the body of {record.type} record {record.identifier} names no single row"
        raise ValueError(message)
    model = ROW_OF[record.type.removesuffix(REMOVAL)]
    # pylint: disable-next=protected-access  # Peewee keeps a model's fields in _meta.
    key: peewee.Field = model._meta.fields["id"]  # noqa: SLF001  # Peewee keeps them there.
    peewee.ModelDelete(model).where(key == identifier).execute()


def _envelope_columns(record: Record, fields: Mapping[str, peewee.Field]) -> dict[str, JsonValue]:
    """Give the envelope's columns of a row that keeps them, from its shared record."""
    links: dict[str, JsonValue] = {
        RECORD: str(record.identifier),
        "superseded_record": None
        if record.superseded_record is None
        else str(record.superseded_record),
    }
    return {name: value for name, value in links.items() if name in fields}


def _check_columns(
    record: Record, fields: Mapping[str, peewee.Field], keys: set[str], body: Mapping[str, object]
) -> None:
    """Refuse a body whose keys or values do not fit its record type."""
    if set(body) != keys:
        message = f"the body of {record.type} record {record.identifier} has other keys"
        raise ValueError(message)
    for name, value in body.items():
        allowed = _COLUMN_TYPES[type(fields[name])]
        if value is None and fields[name].null:
            continue
        if not isinstance(value, allowed):
            message = f"{record.type} record {record.identifier} holds a wrong value for {name}"
            raise ValueError(message)  # noqa: TRY004  # The body is data, so the fault is a value.


# Only a shared record changes links of association A2 (D-609). A record for coordinators
# repeats its row's columns alone, so its type has no keys here.
_LINK_KEYS: Final[Mapping[str, tuple[str, str]]] = types.MappingProxyType(
    {
        "Deployment": (ADDED_SURVEYS, REMOVED_SURVEYS),
        "Survey": (ADDED_DEPLOYMENTS, REMOVED_DEPLOYMENTS),
    }
)
"""The keys under which a shared record of each end of association A2 carries its change."""


def _link_change_of(
    record: Record, body: dict[str, JsonValue]
) -> tuple[list[str], list[str]] | None:
    """Take a change of links out of a record's body, if the body has one.

    Raises:
        ValueError: The body holds one key of the change without the other, or a key whose value
            is no list of texts.
    """
    keys = _LINK_KEYS.get(record.type)
    if keys is None:
        return None
    found = [key in body for key in keys]
    if not any(found):
        return None
    lists = [body.pop(key, None) for key in keys]
    if not all(found) or not all(
        isinstance(items, list) and all(isinstance(item, str) for item in items) for items in lists
    ):
        linked = keys[0].removeprefix("added_")
        message = f"{record.type} record {record.identifier} holds a wrong change of its {linked}"
        raise ValueError(message)
    added, removed = ([str(item) for item in items] for items in lists if isinstance(items, list))
    return added, removed


def _change_links(kind: str, owner: str, added: Sequence[str], removed: Sequence[str]) -> None:
    """Add and remove single links of association A2; a second handing changes nothing.

    The record's object is one end of each link, a survey or a deployment, and the change touches
    only that object's links. Each deployment therefore keeps its other surveys and each survey
    its other deployments, whichever record arrives last (D-609).
    """
    own, other = SurveyDeploymentsRow.deployment, SurveyDeploymentsRow.survey
    if kind == "Survey":
        own, other = other, own
    for item in added:
        link = {own.name: owner, other.name: item}
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills the database.
        SurveyDeploymentsRow.insert(**link).on_conflict_ignore().execute()
    if removed:
        # The published Peewee stubs declare Model.delete through Self, which mypy refuses to read
        # on the class; ModelDelete builds the same DELETE query and passes mypy strict (D-1105).
        gone = (own == owner) & other.in_(list(removed))
        peewee.ModelDelete(SurveyDeploymentsRow).where(gone).execute()


def _cameras_touched(record_type: str, body: Mapping[str, object]) -> list[str]:
    """Name the camera whose state a record may change, if the record touches one."""
    if record_type == "Camera":
        return [str(body["id"])]
    if record_type in {"CameraEvent", "Deployment"}:
        return [str(body["camera"])]
    return []


def refresh_camera_state(camera: str) -> None:
    """Derive a camera's state again from its deployments and its events (Camera.state, D-612).

    The camera is Deployed while one of its deployments that is not deleted is Active; otherwise
    its latest event decides. The registration is always the camera's first event, whatever its
    date, since a camera may be registered today for field work of an earlier season (Q20 of
    create_camera). The order reads only the events themselves, so every computer derives the
    same state whatever order the records arrived in.

    Args:
        camera: The camera's identifier, as its row keeps it.
    """
    active = DeploymentRow.select().where(
        (DeploymentRow.camera == camera)
        & DeploymentRow.deleted_at.is_null()
        & (DeploymentRow.state == DeploymentState.ACTIVE.value)
    )
    state: CameraState | None = CameraState.DEPLOYED if active.exists() else None
    if state is None:
        events = list(CameraEventRow.select().where(CameraEventRow.camera == camera))
        # A correcting event undoes the event it names, which then leaves no state; both stay in
        # the camera's history (D-612, Q5 of undo_deployment_restore).
        corrected = {event.corrected for event in events if event.corrected is not None}
        known = [
            event
            for event in events
            if CameraEventKind(event.kind) in _STATE_AFTER and event.id not in corrected
        ]
        latest = max(
            known,
            key=lambda e: (e.kind != CameraEventKind.REGISTERED.value, e.date, e.id),
            default=None,
        )
        state = None if latest is None else _STATE_AFTER[CameraEventKind(latest.kind)]
    if state is not None:
        CameraRow.update(state=state.value).where(CameraRow.id == camera).execute()


class ReferenceDistanceBody(FrozenModel):
    """The body of a reference distance's record, which Media reads to set its medium (D-1088).

    Attributes:
        medium: The photo that was taken at the known distance.
        distance_metres: The distance, in metres, above zero.
    """

    medium: MediaId
    distance_metres: float

    @classmethod
    def of(cls, reference: domain.ReferenceDistance) -> "ReferenceDistanceBody":
        """Give the body of a reference distance.

        Args:
            reference: The value that the coordinator recorded.

        Returns:
            The body.
        """
        return cls(medium=reference.medium, distance_metres=reference.distance_metres)


class NotesAnswerBody(FrozenModel):
    """The body of a coordinator's answer to the yearly question on the register's notes.

    An answer of Erase names the kept answers that it sends to «Papelera» and the time that they
    entered it, from the trusted clock (D-371, D-968). Every computer therefore bins the same
    answers, which the author's computer held, at the same time. An answer that the notes are
    still needed changes nothing and closes the yearly line alone (UC-51 V6.3).

    Attributes:
        answer: The coordinator's answer.
        binned_at: The time that the kept answers entered the bin; None for StillNeeded.
        kept_answers: The kept answers that went to the bin; none for StillNeeded.
    """

    answer: RegisterNotesAnswer
    binned_at: dt.datetime | None
    kept_answers: tuple[domain.KeptAnswerId, ...]

    @model_validator(mode="after")
    def _erase_names_its_time(self) -> "NotesAnswerBody":
        """Refuse an Erase without its time, and a StillNeeded that bins anything.

        Raises:
            ValueError: When the body breaks that rule.
        """
        erase = self.answer is RegisterNotesAnswer.ERASE
        if erase != (self.binned_at is not None) or (not erase and self.kept_answers):
            message = "only an answer of Erase bins kept answers, and it names their time"
            raise ValueError(message)
        return self


def plain_body(model: FrozenModel) -> dict[str, JsonValue]:
    """Give a body model as the JSON values that a record carries.

    Args:
        model: The body.

    Returns:
        Its fields as JSON values: identifiers and instants as text.
    """
    plain: dict[str, JsonValue] = json.loads(model.model_dump_json())
    return plain


class NotesAnswerHandler:
    """Sends to «Papelera» the kept answers that a coordinator's yearly answer names (UC-51 V6.3).

    The handler writes the state and the time that the record names, so a second handing leaves
    the same rows (C52 of D-1079). A record that the arrival check refuses changes nothing.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file, inside whose transaction the subscriber calls handle.

        Args:
            own: The module's own file.
        """
        self._own = own

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Apply one answer to the kept answers that it names.

        Args:
            record: The record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.

        Raises:
            ValueError: When the record's version or body does not fit its type.
        """
        del arrival  # The rows follow from the body alone, so the position changes nothing.
        if record.verdict is Verdict.NOT_COUNTED:
            return
        if record.version != RECORD_VERSION:
            message = f"the Field register reads version 1 of {record.type}, not {record.version}"
            raise ValueError(message)
        body = NotesAnswerBody.model_validate_json(json.dumps(record.body))
        if body.binned_at is None:
            return
        named = [str(kept) for kept in body.kept_answers]
        KeptAnswerRow.update(
            file_state=FileState.IN_THE_RECYCLE_BIN.value,
            file_state_since=to_column(body.binned_at),
        ).where(KeptAnswerRow.id.in_(named)).execute()


# A placement is one CardMedium record's word on where a medium sits. A later placement, by
# trusted time and then by record, replaces it (D-371), and the two queries below read a medium's
# place that way.

# The media that an Ingested deployment's backup must hold: those whose latest placement is in the
# deployment and whose file still exists, each with whether a copy that counts holds it.
_HELD_MEDIA: Final = """
SELECT stay.medium,
       EXISTS (
         SELECT 1 FROM medium_copy AS copy
         WHERE copy.medium = stay.medium AND copy.counts
           AND copy.backup_place NOT IN (SELECT backup_place FROM lost_backup_place)
       ) AS held
FROM medium_placement AS stay
WHERE stay.deployment = ? AND stay.needs_copy
  AND NOT EXISTS (
    SELECT 1 FROM medium_placement AS later
    WHERE later.medium = stay.medium
      AND (later.since > stay.since OR (later.since = stay.since AND later.record > stay.record))
  )
"""

# The first moment from which a station holds a sighting of a sensitive species. A sighting names
# a sequence. Each medium in that sequence when the sighting was made carries the sighting to the
# deployment it sat in then, and to every deployment it moves to later from the moment it arrives.
_FIRST_SIGHTING: Final = """
SELECT MIN(MAX(sighting.since, stay.since))
FROM sensitive_sighting AS sighting
JOIN medium_placement AS member ON member.sequence = sighting.sequence
JOIN medium_placement AS stay
  ON stay.medium = member.medium
 AND (stay.since > member.since OR (stay.since = member.since AND stay.record >= member.record))
JOIN deployment ON deployment.id = stay.deployment
WHERE deployment.station = ?
  AND NOT EXISTS (
    SELECT 1 FROM medium_placement AS later
    WHERE later.medium = member.medium AND later.since <= sighting.since
      AND (later.since > member.since
           OR (later.since = member.since AND later.record > member.record))
  )
"""


def refresh_deployment_state(database: peewee.Database, deployment: str) -> None:
    """Derive again whether an Ingested deployment is Archived (D-863, D-913).

    The deployment is Archived while every medium whose file exists has a verified copy on a
    backup place not recorded lost, and Ingested once one of them lacks such a copy. A
    deployment with no such medium stays Ingested, since no backup holds anything of it. Only
    an Ingested or Archived deployment changes: an Active or Ended one keeps its state, because
    its cards may still come in (D-913).

    Args:
        database: The module's own file, inside the subscriber's transaction.
        deployment: The deployment's identifier, as its row keeps it.
    """
    row = DeploymentRow.get_or_none(DeploymentRow.id == deployment)
    after_import = {DeploymentState.INGESTED.value, DeploymentState.ARCHIVED.value}
    if row is None or row.state not in after_import:
        return
    held = [bool(flag) for _, flag in _connection(database).execute(_HELD_MEDIA, (deployment,))]
    state = DeploymentState.ARCHIVED if held and all(held) else DeploymentState.INGESTED
    if row.state != state.value:
        DeploymentRow.update(state=state.value).where(DeploymentRow.id == deployment).execute()


def refresh_station_protection(database: peewee.Database, station: str) -> None:
    """Derive again since when a station counts as protected (D-949).

    The station counts as protected from the first answer or model guess that names a
    sensitive species in a sequence of its deployments. A medium that moves to another station
    carries its sighting there from the moment of the move (UC-14 V3.2). The station that the
    medium left stays protected, since no placement or sighting is ever removed. A correction of
    a deployment's station differs: it says the deployment never stood at the station it named
    before (Q2 of update_deployment). That station then keeps only the sightings of its other
    deployments, and the corrected station holds the deployment's sightings from their own
    moments.

    Args:
        database: The module's own file, inside the subscriber's transaction.
        station: The station's identifier, as its row keeps it.
    """
    (since,) = _connection(database).execute(_FIRST_SIGHTING, (station,)).fetchone()
    StationRow.update(protected_since=since).where(StationRow.id == station).execute()


def _connection(database: peewee.Database) -> sqlite3.Connection:
    """Give the connection of the subscriber's transaction, which the two queries above read."""
    # Peewee's stubs leave connection() untyped, so the cast names what it returns.
    return typing.cast("Callable[[], sqlite3.Connection]", database.connection)()


def derive_ingested(deployment: str) -> None:
    """Derive again whether an ended deployment is Ingested (Deployment.state, D-679).

    The retrieval's card makes an Ended deployment Ingested, and its move makes it Ended again. A
    record that arrives after the card therefore keeps the state that the card gives (UC-14 main.4).
    An Active or Archived deployment keeps its state, as does one whose retrieval is on its way.

    Args:
        deployment: The deployment's identifier, as its row keeps it.
    """
    visits = VisitRow.select().where(VisitRow.deployment == deployment)
    retrieval = visits.where(VisitRow.action == VisitAction.RETRIEVAL.value)
    if not retrieval.exists():
        return
    carded = retrieval.where(VisitRow.card_taken_out.is_null(is_null=False)).exists()
    ingested, ended = DeploymentState.INGESTED.value, DeploymentState.ENDED.value
    after, before = (ingested, ended) if carded else (ended, ingested)
    DeploymentRow.update(state=after).where(
        (DeploymentRow.id == deployment) & (DeploymentRow.state == before)
    ).execute()
