"""The Field register reacts to records of Media, Annotation and Models and datasets (D-1056).

Four facts of the Field register follow from other modules' acts:

- A station counts as protected from the first answer or model guess that names a species there
  while the consensus rule marks it as sensitive, or from the start of the mark when the mark comes
  later, and it stays protected (D-949, pacha.field_register.station_protection). A mapping of a
  model names the guesses of its categories too (UC-28 V4.2).
- An Ingested deployment becomes Archived once verified copies hold every file of it, and it
  returns to Ingested when a file lacks one, for example after a backup place is lost (D-863,
  D-913).
- An Ended deployment becomes Ingested once the card of its retrieval is imported, and Ended
  again when that card moves to another visit (D-679).
- Only a lost or unreadable card's period, from the visit that put the card in to the visit that
  took it out, counts as worked without data, and the effort leaves those nights out (D-668).

Each reaction reads the keys it needs from a record's body and keeps them in the module's own
file. The records hold every fact that these derivations need, so a replay of this module alone
rebuilds its rows, whatever state another module's file is in (S2 of D-1061). The bodies follow
their writers' rule of one key per column, named as the column, with flags as 0 or 1. The
readers set the keys of the following types:

- A BackupPlace carries ``act`` and ``backup_place``, which the shell reads too.
- A Proposal may carry ``names_sensitive_species``, whose 1 protects whatever the rule marks.

A reaction skips a record that the arrival check refused and applies a waiting one, as the
module's own records do (pacha.field_register.records). A version of the consensus rule and a
merge or a split count from their arrival instead, so their reactions skip a waiting one (D-698,
D-370).
A mapping names guesses at once, and ends the namings of the mappings before it from its arrival.
A record handled twice, or first waiting and then arrived, leaves the same rows (C52 of D-1079).
"""

import datetime as dt
import json
import typing
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Annotated, Final, Literal

import peewee
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pacha.field_register.records import derive_ingested, refresh_deployment_state
from pacha.field_register.rules import nights_in
from pacha.field_register.station_protection import (
    ProtectionRows,
    SpeciesVersion,
    carries_a_naming,
    refresh_station_protection,
)
from pacha.field_register.tables import (
    CardPlaceRow,
    DeploymentRow,
    FailedCardRow,
    LostBackupPlaceRow,
    MediumCopyRow,
    MediumPlacementRow,
    VisitRow,
)
from pacha.shared_kernel.bus import HandlerFactory
from pacha.shared_kernel.enumerations import CardProblem, FileState
from pacha.shared_kernel.files import OwnRows, from_column, to_column
from pacha.shared_kernel.identifiers import (
    BackupPlaceId,
    CardId,
    DeploymentId,
    FieldValueId,
    MediaId,
    ModelId,
    ObservationFieldId,
    RuleVersionNumber,
    SequenceId,
    SpeciesId,
    VerifiedCopyId,
    VisitId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Interval

type Flag = Annotated[int, Field(ge=0, le=1)]
"""A flag as a record's body keeps it: 1 for true and 0 for false (pacha.shared_kernel.files)."""

# A file that is erased, or lost with no copy left, can never be copied again, so a backup holds
# the deployment without it (D-956, D-302).
_NO_FILE: Final = frozenset({FileState.ERASED, FileState.LOST})

# The tables that only these reactions write. A replay clears them with the module's own tables
# and rebuilds them from the records (pacha.field_register.subscriber).
REACTION_TABLES: Final = (
    "medium_placement",
    "sensitive_sighting",
    "medium_copy",
    "lost_backup_place",
    "card_place",
    "failed_card",
    "known_species",
    "species_naming",
    "rule_version",
    "species_mark",
    "species_version",
    "model_mapping",
    "species_guess",
)


class _Reading(BaseModel):
    """The keys that a reaction reads of another module's record, and no others.

    The writing module owns the whole body, so a body that gains keys never breaks a reaction.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="ignore")


class MediumBody(_Reading):
    """The keys of a CardMedium that place a medium (UC-14 main.3, V3.2; UC-15 V5.4).

    import_card, move_media, correct_clock and restore_from_backup write this type. The body
    holds the columns of Media's tables «media» and «card_medium», whose «id» is the medium's.
    """

    id: MediaId
    deployment: DeploymentId
    sequence: SequenceId | None = None
    file_state: FileState


class CopyBody(_Reading):
    """The keys of a VerifiedCopy that back_up_media writes (UC-15 main.4, V1.3)."""

    id: VerifiedCopyId
    media: MediaId
    backup_place: BackupPlaceId
    counts_as_verified: Flag


class PlaceLostBody(_Reading):
    """The keys of a BackupPlace that records the place lost (UC-15 V6.2).

    Four commands write a BackupPlace, and only ``record_backup_place_lost`` changes a
    deployment's state; the shell reads the same two keys (pacha.desktop_shell.reactions).
    """

    act: Literal["record_backup_place_lost"]
    backup_place: BackupPlaceId


class SpeciesBody(_Reading):
    """The keys of a Species, by which the values of answers are told apart (D-949)."""

    value: SpeciesId
    field: ObservationFieldId


class AnswerBody(_Reading):
    """The keys of an Answer that give a sequence its values, the species among them (D-949)."""

    sequence: SequenceId
    field: ObservationFieldId | None = None
    values: tuple[FieldValueId, ...]


class ProposalBody(_Reading):
    """The keys of a Proposal that give a sequence a model's guess (D-949).

    A guess names a species by its value, as an answer does, or by the model's category, which a
    mapping of the model gives a species (UC-28 V4.2). The flag protects from the guess's own time,
    for a writer that knows the guess to be sensitive (pacha.models.run_bodies). A guess without the
    model or its category is named by its value and flag alone.
    """

    sequence: SequenceId
    field: ObservationFieldId | None = None
    value: FieldValueId | None = None
    proposed_by: ModelId | None = None
    model_category: str | None = None
    names_sensitive_species: Flag = 0


class ModelMappingBody(_Reading):
    """The keys of a Model that map each of its categories to a value of its job (UC-28 V4.1)."""

    id: ModelId
    mapped_value: dict[str, FieldValueId]


class SpeciesOfVersion(_Reading):
    """One species of a version's list, and whether the version marks it sensitive (D-696)."""

    species: SpeciesId
    sensitive: bool


class RuleVersionBody(_Reading):
    """The keys of a ConsensusRule that mark species while the version rules (D-698, D-949)."""

    replaces: RuleVersionNumber
    species: tuple[SpeciesOfVersion, ...]


class ReplacedValueBody(_Reading):
    """The keys of a value's version that name what replaced the value (UC-43 V3).

    The key ``replaced_by`` appears only once a merge or a split replaced the value.
    """

    value: SpeciesId
    field: ObservationFieldId | None = None
    replaced_by: tuple[SpeciesId, ...] = ()


class CardBody(_Reading):
    """The keys of a Card that give its deployment and its period (UC-13 V12.2).

    The period runs from the visit that put the card in to the visit that took it out, as
    Media's column «period» keeps it, in JSON.
    """

    id: CardId
    deployment: DeploymentId
    period: str


class TakenOutBody(_Reading):
    """The keys of a Card that name the visit that took the card out (UC-14 main.4, A56).

    Media's record carries the card's whole row, one key per column (pacha.media.tables.CardRow).
    A body without «taken_out_at» links nothing and unlinks nothing.
    """

    id: CardId
    taken_out_at: VisitId | None


class FailureBody(_Reading):
    """The keys of a CardFailure that record_card_problem writes (UC-13 V12.2, D-668)."""

    card: CardId
    kind: CardProblem


@dataclass(frozen=True)
class WorkedWithoutData:
    """The period of a lost or unreadable card, whose nights the camera worked without data.

    Attributes:
        card: The card.
        kind: Whether it was lost or unreadable.
        period: From the visit that put the card in to the visit that took it out.
        nights: The local midnights inside the period, which the effort leaves out (D-668).
    """

    card: CardId
    kind: CardProblem
    period: Interval[dt.datetime]
    nights: int


def read_body[B: _Reading](reading: type[B], record: Record) -> B | None:
    """Read the keys that a reaction needs from a record's body.

    A computer judges a record by its signature and its author's right to write it, not by its
    body. A body without the keys changes nothing and stops no other record, since one wrong
    body must not keep every computer from handling the records behind it (D-370).

    Args:
        reading: The model of the keys that the reaction needs.
        record: The record.

    Returns:
        The keys, or None when the body does not hold them or the record was refused.
    """
    if record.verdict is Verdict.NOT_COUNTED:
        return None
    try:
        return reading.model_validate_json(json.dumps(record.body))
    except ValidationError:
        return None


def _time(record: Record) -> str:
    """Give a record's trusted time in the form that the columns keep (D-371)."""
    return str(to_column(record.time))


def _stamp(arrival: ArrivalKey) -> str:
    """Give a record's arrival in the form that the columns keep (D-1091)."""
    return str(to_column(arrival.stamp))


def _deployments_of(media: peewee.Expression) -> list[tuple[str, str]]:
    """Name each deployment, with its station, in which a chosen medium sat by any placement.

    The media come as a condition on the placements, which SQLite runs as a subquery. A list of
    identifiers would fail beyond 32,766 bound values, and a lost disk can hold a season of
    390,000 files (QA-6, D-913).

    Args:
        media: The condition on ``medium_placement`` that chooses the media.

    Returns:
        The deployments whose rows the module holds, each with its station, in the order of
        their identifiers.
    """
    stays = MediumPlacementRow.select(MediumPlacementRow.deployment).where(media)
    rows = (
        DeploymentRow.select(DeploymentRow.id, DeploymentRow.station)
        .where(DeploymentRow.id.in_(stays))
        .order_by(DeploymentRow.id)
        .tuples()
    )
    # Peewee's stubs type a query of tuples as one of rows, so the cast names what it yields.
    return list(typing.cast("Iterable[tuple[str, str]]", rows))


class _Reaction:
    """Keeps the module's own file, inside whose transaction the subscriber calls handle."""

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file.

        Args:
            own: The module's own file, open for writing.
        """
        self._own = own

    def _refresh(self, deployments: Iterable[tuple[str, str]]) -> None:
        """Derive again the states of the deployments."""
        for deployment, _ in deployments:
            refresh_deployment_state(self._own.database, deployment)


class MediumPlaced(_Reaction):
    """Keeps where a CardMedium record places a medium, then derives what the place decides.

    A move gives the medium another deployment, and a restore makes its file available again,
    so the states of every deployment in which the medium sat, and the protection of their
    stations, are derived again (UC-14 V3.2, UC-15 V5.4).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the medium's placement and derive the states and the protection again.

        Args:
            record: A CardMedium record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The placement takes the record's time, which never changes.
        body = read_body(MediumBody, record)
        if body is None:
            return
        medium = str(body.id)
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        MediumPlacementRow.insert(
            record=str(record.identifier),
            medium=medium,
            sequence=None if body.sequence is None else str(body.sequence),
            deployment=str(body.deployment),
            needs_copy=body.file_state not in _NO_FILE,
            since=_time(record),
        ).on_conflict_ignore().execute()
        deployments = _deployments_of(MediumPlacementRow.medium == medium)
        self._refresh(deployments)
        if carries_a_naming(self._own.database, medium):
            for station in sorted({station for _, station in deployments}):
                refresh_station_protection(self._own.database, station)


class CopyVerified(_Reaction):
    """Keeps a verified copy of a medium, then derives its deployments' states (UC-15 main.4).

    A copy checked again keeps its identifier with a later record, and the latest record of a
    copy decides whether it counts (UC-15 V1.3).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the copy and derive the states of the medium's deployments again.

        Args:
            record: A VerifiedCopy record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The copy takes the record's time, which never changes.
        body = read_body(CopyBody, record)
        if body is None:
            return
        _keep_latest(
            MediumCopyRow,
            MediumCopyRow.id,
            record,
            {
                "id": str(body.id),
                "medium": str(body.media),
                "backup_place": str(body.backup_place),
                "counts": bool(body.counts_as_verified),
            },
        )
        self._refresh(_deployments_of(MediumPlacementRow.medium == str(body.media)))


class PlaceLost(_Reaction):
    """Keeps a backup place recorded lost, then derives the states of the deployments it held.

    A place stays lost once a record says so, since no act finds a lost place again, so the
    order in which its records arrive changes nothing (D-913).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the lost place and derive the states of its media's deployments again.

        Args:
            record: A BackupPlace record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The loss takes the record's time, which never changes.
        body = read_body(PlaceLostBody, record)
        if body is None:
            return
        place = str(body.backup_place)
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        LostBackupPlaceRow.insert(backup_place=place, lost_at=_time(record)).on_conflict(
            conflict_target=[LostBackupPlaceRow.backup_place],
            update={
                LostBackupPlaceRow.lost_at: peewee.fn.MIN(
                    LostBackupPlaceRow.lost_at, peewee.EXCLUDED.lost_at
                )
            },
        ).execute()
        copies = MediumCopyRow.select(MediumCopyRow.medium).where(
            MediumCopyRow.backup_place == place
        )
        self._refresh(_deployments_of(MediumPlacementRow.medium.in_(copies)))


class _ProtectionReaction(_Reaction):
    """Keeps the rows that protect stations, for the reactions to what names or marks a species."""

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file and the rows that protect stations.

        Args:
            own: The module's own file, open for writing.
        """
        super().__init__(own)
        self._rows = ProtectionRows(own.database)


class SpeciesListed(_ProtectionReaction):
    """Keeps a species of the organisation's list, which answers and mappings name (D-949).

    PACHA writes each later version of a species as a FieldValue. Annotation also counts one that a
    changed copy of PACHA sends as a Species, so this reaction reads what replaces the species too.
    A new species would otherwise show in Annotation and protect no station (UC-43 V3.2, D-1114).
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file and the reaction to a species that another replaces.

        Args:
            own: The module's own file, open for writing.
        """
        super().__init__(own)
        self._replaced = SpeciesReplaced(own)

    @property
    def reaction(self) -> str:
        """The name of the reaction, with the arrival of the species and with what replaces it.

        A file that read a split only from a FieldValue, or that marked no species at the arrival
        of its own record, replays once (C52 of D-1079).
        """
        kind = type(self)
        return f"{kind.__module__}.{kind.__qualname__} with its arrival and with what replaces it"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the species, then what replaces it once the record arrives.

        Args:
            record: A Species record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = read_body(SpeciesBody, record)
        if body is None:
            return
        # An expert may add a species and answer with it before either arrives, so the list needs
        # no arrival. Only the species' own record carries the species' identifier.
        own_arrival = arrival if record.identifier == body.value else None
        self._rows.keep_species(
            body.value, body.field, None if own_arrival is None else _stamp(own_arrival)
        )
        self._replaced.handle(record, arrival)


class _NamingReaction(_ProtectionReaction):
    """Keeps the species that a record gives its sequence, for the reactions to such records."""

    @property
    def reaction(self) -> str:
        """The name of the reaction, with the species whose own record has not arrived.

        A file that dropped such a species from an answer or a guess replays once (C52 of D-1079).
        """
        kind = type(self)
        return f"{kind.__module__}.{kind.__qualname__} with each value of the species field"


class SpeciesAnswered(_NamingReaction):
    """Keeps the species that an answer gives its sequence, then what they protect (D-949)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the answer's species and derive the protection of the sequence's stations.

        Args:
            record: An Answer record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The naming takes the record's time, which never changes.
        body = read_body(AnswerBody, record)
        if body is not None:
            self._rows.keep_namings(body.sequence, body.field, body.values, _time(record))


class SpeciesGuessed(_NamingReaction):
    """Keeps the species that a model's guess gives its sequence, then what it protects (D-949)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the guess and derive the protection of the sequence's stations.

        Args:
            record: A Proposal record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The guess takes the record's time, which never changes.
        body = read_body(ProposalBody, record)
        if body is None:
            return
        if body.value is not None:
            self._rows.keep_namings(body.sequence, body.field, (body.value,), _time(record))
        if body.proposed_by is not None and body.model_category is not None:
            self._rows.keep_guess(
                body.proposed_by, body.model_category, body.sequence, _time(record)
            )
        if body.names_sensitive_species:
            self._rows.keep_marked_guess(body.sequence, _time(record))


class ModelMapped(_ProtectionReaction):
    """Keeps the values that a model's categories map to, then what they name (UC-28 V4.2).

    An import and a change of the mapping write a Model record, which carries the whole mapping.
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the mapping and name the model's guesses with its species.

        Args:
            record: A Model record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = read_body(ModelMappingBody, record)
        if body is not None:
            self._rows.keep_mapping(
                record.identifier,
                body.id,
                body.mapped_value,
                since=_time(record),
                arrived_at=None if arrival is None else _stamp(arrival),
            )


class RuleVersionArrived(_ProtectionReaction):
    """Marks the sensitive species of a version of the rule, then protects their stations."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Put the version's marks in force once its record arrives and counts (D-698, D-1095).

        Args:
            record: A ConsensusRule record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = read_body(RuleVersionBody, record)
        if arrival is None or body is None:
            return
        sensitive = {each.species for each in body.species if each.sensitive}
        self._rows.put_in_force(record.identifier, body.replaces, sensitive, _stamp(arrival))


class SpeciesReplaced(_ProtectionReaction):
    """Keeps the species into which a merge turned another, whose answers now name both.

    A species that replaces a marked one takes its mark. The register reads no
    SpeciesConsensusSetting, which an expert signs beside her split or merge. Only a coordinator
    marks a species, and a protection never ends, so a forged setting would hide stations for good
    (UC-37, D-949, D-1114). A FieldValue of another field changes nothing, since its value is no
    species.
    """

    @property
    def reaction(self) -> str:
        """The name of the reaction, with the mark that a new species takes in any order.

        A file that marked a new species only from the record of its setting, or that left out a
        version which arrived before the one that it replaces, replays once (C52 of D-1079).
        """
        kind = type(self)
        rule = "with the mark of what a species replaces, in any order of arrival"
        return f"{kind.__module__}.{kind.__qualname__} {rule}"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version once its record arrives and counts (UC-43 V3.2, D-370).

        Args:
            record: A version of the species; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = read_body(ReplacedValueBody, record)
        if arrival is None or body is None:
            return
        self._rows.keep_version(
            SpeciesVersion(
                record=record.identifier,
                species=body.value,
                field=body.field,
                supersedes=record.superseded_record,
                replaced_by=body.replaced_by,
                arrived_at=_stamp(arrival),
            )
        )


class CardPlaced(_Reaction):
    """Keeps a card's deployment and period, which a failure of the card marks (D-668).

    A move gives the card another deployment, so the latest record of the card decides
    (UC-14 V3.2).
    """

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the card's deployment and period.

        Args:
            record: A Card record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The card's place takes the record's time, which never changes.
        body = read_body(CardBody, record)
        if body is None:
            return
        _keep_latest(
            CardPlaceRow,
            CardPlaceRow.card,
            record,
            {"card": str(body.id), "deployment": str(body.deployment), "period": body.period},
        )


class CardTakenOut(_Reaction):
    """Keeps a card's place, then links the card to the visit that took it out (UC-14 main.4).

    Media records a card at the visit that took it out, one card to one visit (D-647, D-651,
    D-683). The visit then names its card (A56), and a deployment whose retrieval names its card
    becomes Ingested (D-679). A later Card record that moves the card to another visit takes the
    link from the first visit, whose deployment becomes Ended again. A Card record that arrives
    before the visit it names links nothing, since the visit's own record carries no card.
    """

    def __init__(self, own: OwnRows) -> None:
        """Keep the module's own file and the reaction that keeps the card's place.

        Args:
            own: The module's own file, open for writing.
        """
        super().__init__(own)
        # The bus hands each record type to one handler, so this reaction also keeps the card's
        # place, which a failure of the card marks (D-668).
        self._placed = CardPlaced(own)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the card's place, move its link to the visit its record names, derive the states.

        Args:
            record: A Card record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        self._placed.handle(record, arrival)
        body = read_body(TakenOutBody, record)
        if body is None:
            return
        card = str(body.id)
        visits = set() if body.taken_out_at is None else {str(body.taken_out_at)}
        held = VisitRow.select().where(VisitRow.card_taken_out == card)
        named = VisitRow.select().where(VisitRow.id.in_(visits))
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        touched = {row.deployment for row in [*held, *named]}
        VisitRow.update(card_taken_out=None).where(
            (VisitRow.card_taken_out == card) & VisitRow.id.not_in(visits)
        ).execute()
        VisitRow.update(card_taken_out=card).where(VisitRow.id.in_(visits)).execute()
        # The card's link decides Ingested (D-679), and a full backup of an Ingested deployment
        # then makes it Archived (D-863), so both states are derived again in that order.
        for deployment in sorted(touched):
            derive_ingested(deployment)
            refresh_deployment_state(self._own.database, deployment)


class CardFailed(_Reaction):
    """Keeps a card recorded lost or unreadable, whose period is worked without data (D-668)."""

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the card's failure.

        Args:
            record: A CardFailure record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The failure holds no time that the arrival would change.
        body = read_body(FailureBody, record)
        if body is None:
            return
        # A card takes one failure (P3 of record_card_problem), but two computers could record
        # one at once. Either kind leaves the same nights out, and the smaller value keeps every
        # computer's label alike whatever order the two records arrive in.
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        FailedCardRow.insert(card=str(body.card), kind=body.kind.value).on_conflict(
            conflict_target=[FailedCardRow.card],
            update={FailedCardRow.kind: peewee.fn.MIN(FailedCardRow.kind, peewee.EXCLUDED.kind)},
        ).execute()


def _keep_latest(
    model: type[peewee.Model], key: peewee.Field, record: Record, values: Mapping[str, object]
) -> None:
    """Write a row from a record unless the row already holds a later record (D-371).

    Records compare by their trusted time, then by their identifier, so two computers that
    receive them in either order keep the same row.
    """
    recorded_at, identifier = _time(record), str(record.identifier)
    columns = {**values, "recorded_at": recorded_at, "record": identifier}
    # pylint: disable-next=protected-access  # Peewee keeps a model's fields in _meta.
    fields: Mapping[str, peewee.Field] = model._meta.fields  # noqa: SLF001  # Peewee keeps them there.
    later = peewee.Tuple(fields["recorded_at"], fields["record"]) < peewee.Tuple(
        peewee.EXCLUDED.recorded_at, peewee.EXCLUDED.record
    )
    # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
    model.insert(**columns).on_conflict(
        conflict_target=[key],
        preserve=[fields[name] for name in sorted(columns) if fields[name] is not key],
        where=later,
    ).execute()


def worked_without_data(deployment: DeploymentId) -> tuple[WorkedWithoutData, ...]:
    """List a deployment's periods worked without data: its lost or unreadable cards (D-668).

    One lost card among several marks only its own period. The nights count at the
    deployment's offset from UTC, as its other nights do, and the effort behind detection rates
    and occupancy leaves them out (UC-13 V12.2). Call it inside ``with own.bound():``.

    Args:
        deployment: The deployment.

    Returns:
        One period per failed card that the deployment holds, in the order of the periods; none
        while the deployment's own record has not arrived.
    """
    row = DeploymentRow.get_or_none(DeploymentRow.id == str(deployment))
    if row is None:
        return ()
    offset = dt.timedelta(microseconds=row.utc_offset)
    cards = (
        CardPlaceRow.select(CardPlaceRow.card, CardPlaceRow.period, FailedCardRow.kind)
        .join(FailedCardRow, on=FailedCardRow.card == CardPlaceRow.card)
        .where(CardPlaceRow.deployment == str(deployment))
        .tuples()
    )
    periods = []
    # Peewee's stubs type a query of tuples as one of rows, so the cast names what it yields.
    for card, text, kind in typing.cast("Iterable[tuple[str, str, str]]", cards):
        period = from_column(Interval[dt.datetime], text)
        if not isinstance(period, Interval):
            continue
        periods.append(
            WorkedWithoutData(
                card=CardId(uuid.UUID(card)),
                kind=CardProblem(kind),
                period=period,
                nights=nights_in(period, offset),
            )
        )
    return tuple(sorted(periods, key=lambda item: (item.period.start, str(item.card))))


# The map from another module's record type to the maker of its reaction. A new reaction is one
# class and one line here (C13 of D-1066).
REACTIONS: Final[Mapping[str, HandlerFactory[OwnRows]]] = MappingProxyType(
    {
        "CardMedium": MediumPlaced,
        "VerifiedCopy": CopyVerified,
        "BackupPlace": PlaceLost,
        "Species": SpeciesListed,
        "Answer": SpeciesAnswered,
        # Models and datasets writes one Proposal for each guess (pacha.models.run_bodies). No
        # contract names the record, so listening to it is this module's choice, by which the
        # guesses of D-949 protect stations too.
        "Proposal": SpeciesGuessed,
        # Models and datasets writes a Model record for each model and each change of its
        # mapping, which names the guesses made before it too (UC-28 V4.2).
        "Model": ModelMapped,
        "ConsensusRule": RuleVersionArrived,
        "FieldValue": SpeciesReplaced,
        # A Card record also links the card to the visit that took it out (D-679), so its
        # handler is CardTakenOut, which keeps the card's place through CardPlaced.
        "Card": CardTakenOut,
        "CardFailure": CardFailed,
    }
)
