"""The records of the Field register: how an object becomes a record and a record a row.

The Field register is an active record behind a service layer (D-1050): each object of the module
is one row of its own file. The object never writes that row itself. A command appends the
object's record to the outbox, and the module's subscriber applies the record to the row, so the
rows always follow from the records, on the author's computer and on every other (D-1056).

A record of one of these types carries its object's row as its body: one key per column, named as
the column, in the form that the column keeps (pacha.shared_kernel.files.to_column). A
deployment's record also carries the identifiers of its surveys under «surveys». Version 1 is the
only version of each type so far, so each type has one reader (D-1093).

Some columns only coordinators may read, such as a station's exact position (D-354, D-874) or the
name of a person typed by hand as a contributor (D-928). The shared folder never holds them, so the
record of such an object leaves them out, and a second record, of the type named with
«ForCoordinators», carries the whole row for the coordinators' folder. Either record may arrive
first, and the row ends the same (see RowHandler).
"""

import dataclasses
import datetime as dt
import json
import types
import typing
import uuid
from collections.abc import Callable, Mapping, Sequence
from enum import Enum
from typing import Final

import peewee
from pydantic import BaseModel, JsonValue

from pacha.field_register import domain
from pacha.field_register.ports import Outbox
from pacha.field_register.tables import (
    CameraEventRow,
    CameraMakeRow,
    CameraModelRow,
    CameraRow,
    ContributorRow,
    DeploymentRow,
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
)
from pacha.shared_kernel.files import OwnRows, to_column
from pacha.shared_kernel.identifiers import ComputerKeyId, PersonId
from pacha.shared_kernel.records import Record, Verdict, make_record
from pacha.shared_kernel.services import TrustedClock
from pacha.shared_kernel.values import ArrivalKey, Interval

RECORD_VERSION: Final = 1
"""The version of every record type that this module writes."""

SURVEYS: Final = "surveys"
"""The key of a deployment's record that lists its surveys, the links of association A2."""

type Entity = (
    domain.Survey
    | domain.Contributor
    | domain.Camera
    | domain.CameraMake
    | domain.CameraModel
    | domain.Owner
    | domain.CameraEvent
    | domain.Station
    | domain.Deployment
    | domain.Visit
    | domain.PeriodWithoutWork
)
"""An object of the module that a record of its own carries."""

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
        "CameraEvent": CameraEventRow,
        "Station": StationRow,
        "Deployment": DeploymentRow,
        "Visit": VisitRow,
        "PeriodWithoutWork": PeriodWithoutWorkRow,
    }
)

FOR_COORDINATORS: Final = "ForCoordinators"
"""The end of the name of a record type that carries a whole row for the coordinators' folder."""

# The columns that only coordinators read, by record type. The class diagram keeps a station's
# location name, exact position, exact height and random code, a camera's comment and a survey's
# area for coordinators, and a deployment's field team stays in their folder (D-354, D-874, Q13
# of create_deployment). The name of a person typed by hand as a contributor stays there too
# (D-928). A type that gains such a column adds it here (C13 of D-1066).
COORDINATORS_ONLY: Final[Mapping[str, frozenset[str]]] = types.MappingProxyType(
    {
        "Station": frozenset({"location_name", "position", "altitude_metres", "random_code"}),
        "Deployment": frozenset({"setup_by"}),
        "Camera": frozenset({"comment"}),
        "Survey": frozenset({"area"}),
        "Contributor": frozenset({"name"}),
    }
)

# The rows of a type that share their columns of COORDINATORS_ONLY with every member. Everyone
# sees an institution's name, while a typed person's name stays with the coordinators (D-928). A
# member counts as a person and loses nothing, since lists show a member's display name from the
# membership. A type that shares some rows adds its test here (C13 of D-1066).
type _RowTest = Callable[[Mapping[str, object]], bool]
_SHARED_ROWS: Final[Mapping[str, _RowTest]] = types.MappingProxyType(
    {"Contributor": lambda row: row.get("kind") == ContributorKind.INSTITUTION.value}
)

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
        One key per column of the object's table that every member may read, and the surveys of a
        deployment.
    """
    whole = whole_body_of(entity)
    hidden = hidden_columns(type_of(entity), whole)
    body = {name: value for name, value in whole.items() if name not in hidden}
    if isinstance(entity, domain.Deployment):
        surveys: list[JsonValue] = [str(survey) for survey in sorted(entity.surveys)]
        body[SURVEYS] = surveys
    return body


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
        The object; a deployment takes its surveys from the link table.
    """
    hints = typing.get_type_hints(kind)
    values: dict[str, object] = {}
    for item in dataclasses.fields(kind):
        if item.name == SURVEYS:
            values[item.name] = _surveys_of(str(getattr(row, "id")))  # noqa: B009  # Peewee's Model declares no id.
        else:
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

    def append(self, author: PersonId, *entities: Entity) -> None:
        """Append the records of one act, in the order of its objects.

        An object's links point only to objects earlier in the order or already recorded, so a
        computer that applies the records in that order never meets a link to a missing row.

        Args:
            author: The person who made the act.
            *entities: The objects that the act creates or changes.
        """
        bodies: list[tuple[str, dict[str, JsonValue]]] = []
        for entity in entities:
            kind, whole = type_of(entity), whole_body_of(entity)
            bodies.append((kind, body_of(entity)))
            if hidden_columns(kind, whole):
                bodies.append((f"{kind}{FOR_COORDINATORS}", whole))
        records = [
            make_record(
                self.clock,
                record_type=kind,
                version=RECORD_VERSION,
                author=author,
                key=self.key,
                body=body,
            )
            for kind, body in bodies
        ]
        self.outbox.append(*records)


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
        surveys = body.pop(SURVEYS, None) if model is DeploymentRow and not whole else None
        # pylint: disable-next=protected-access  # Peewee keeps a model's fields in _meta.
        fields: Mapping[str, peewee.Field] = model._meta.fields  # noqa: SLF001  # Peewee keeps them there.
        _check_columns(record, fields, set(fields) if whole else set(fields) - hidden, body)
        over = hidden if whole else set(body) - {"id"}
        model.insert(**body).on_conflict(
            conflict_target=[fields["id"]], preserve=[fields[name] for name in sorted(over)]
        ).execute()
        if isinstance(surveys, list):
            _link_surveys(str(body["id"]), surveys)
        for camera in _cameras_touched(kind, body):
            refresh_camera_state(camera)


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


def _link_surveys(deployment: str, surveys: Sequence[object]) -> None:
    """Make the deployment's links to its surveys those of its latest record."""
    # The published Peewee stubs declare Model.delete through Self, which mypy refuses to read on
    # the class; ModelDelete builds the same DELETE query and passes mypy strict (D-1105).
    links = SurveyDeploymentsRow.deployment == deployment
    peewee.ModelDelete(SurveyDeploymentsRow).where(links).execute()
    for survey in surveys:
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills the database.
        SurveyDeploymentsRow.insert(survey=str(survey), deployment=deployment).execute()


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
        events = CameraEventRow.select().where(CameraEventRow.camera == camera)
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        known = [event for event in events if CameraEventKind(event.kind) in _STATE_AFTER]
        latest = max(
            known,
            key=lambda e: (e.kind != CameraEventKind.REGISTERED.value, e.date, e.id),
            default=None,
        )
        state = None if latest is None else _STATE_AFTER[CameraEventKind(latest.kind)]
    if state is not None:
        CameraRow.update(state=state.value).where(CameraRow.id == camera).execute()
