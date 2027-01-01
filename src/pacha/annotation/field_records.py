"""The handlers that derive the observation fields and their values from records (UC-43, D-1056).

A field, a value and a number field's setting are each their own record, and each change is a
new record that supersedes the version it replaces, so the history keeps every earlier version
(D-265, D-580). The handlers keep every version in ``field_version`` and derive the rows that the
module shows from what they keep:

- Of two versions that replace the same version, the one whose record arrived first counts, and
  the other stays in the history marked not counted (D-370, UC-43 E10). A version that replaces
  a version that does not count is not counted either (UC-43 E10.2). A field that PACHA gave
  the organisation has no record of its own and an identifier that no record can name, so its
  first change names no version that it replaces, and its body says version 2.
- A creation counts only when no other field that arrived and counts holds its name first,
  whatever the capitals and in any language (UC-43 E1.1, I-72), and, for the individual field,
  only when no other individual field arrived first (I-50). The judgement happens once, when the
  record arrives, from the records that arrived before it, so every computer that replays the
  records in arrival order judges alike.
- A record of one act reaches a handler in any order, since the records of one file share a
  stamp. No handler therefore waits for another record of its act: each rebuilds the field's
  rows from every version the file keeps.

- A value's creation counts only when no other value of the field that arrived and counts holds
  one of its names first, whatever the capitals and in any language, and, for a species, only when
  no other species holds its scientific name (UC-43 E1.1, I-72). The judgement follows the one
  of a field's creation: it happens once, when the record arrives, from the records that arrived
  before it, and a creation that only waits is judged again at each handing. A creation that waits
  also reads its author's deletions and renames that wait, which her reads already apply (D-577).
  The records of one file share one arrival, so each creation of that file is judged again when
  a deletion or a rename of the file is kept, and one that lost counts once its names are free,
  whichever record came first (UC-43 Update step 4, D-370).
- A species is the first record of its value and holds the taxon, which no later version
  changes. A later version of the value is a FieldValue record, and the value's row follows the
  version in force whichever type it has.
- A retired field leaves the open annotation batches that ask it once its retirement arrives and
  counts, since the batch rows of other computers cannot follow a version that only waits here
  (UC-43 Update step 4, D-370).
- A deletion is a version whose body names what it removes. Once it arrives and counts, the
  field or value has no row, and a deleted field takes its values with it (UC-43 Delete). It
  counts unless an answer that arrived before it and still counts names the field or value
  (UC-43 E3.1, D-370). A deletion that only waits takes no row away: the consensus rule reads
  these rows when an answer arrives, and every computer must read the same rows then. The
  module's reads (``FieldReads``) hide what the author's waiting deletion removes instead.

- A merge or a split retires the old values with a version that names the values that replace
  them, and a value's name is no obstacle to the value that replaces it, since the merge may
  keep one of the names it joins (UC-43 V3, I-72). The rows ``field_value_replacing_values`` follow
  the versions in force.
- A version that changes who may read a field counts only when its author was a coordinator at its
  arrival (UC-43 V5, V7, QA-5, D-190). The arrival check refuses such a version first, and this
  module is a second guard. A version that fails the test keeps no row, as a record that the
  arrival check refuses, so it blocks no rival. A restricted field counts as ended for the open
  batches (UC-43 V5).
- The agreeing answers of a restricted field are their own record. The setting shows while the
  version it belongs to counts, so a restriction that lost to a rival leaves no setting (D-370).
- A new species takes its threat categories and its sensitive mark from the species that it
  replaces, and the record that its maker sends of them decides nothing
  (``pacha.annotation.species_settings``, D-946).

Each handler then rebuilds the rows of the field from the versions that count. The rebuilt rows
depend only on what the file keeps, so a second handing leaves the same rows (C52 of D-1079).
"""

# pylint: disable=duplicate-code  # The catalogue and the fields keep their versions in tables of one shape.
# pylint: disable=too-many-lines  # The three handlers share FieldRows, which rebuilds every row.

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final

from pacha.annotation.batch_fields import FieldHistory
from pacha.annotation.batch_recount import AskedFieldRows, CompleteSequences
from pacha.annotation.consensus.review_queue import ReviewQueue
from pacha.annotation.defaults import DEFAULT_FIELDS
from pacha.annotation.domain import (
    FieldConsensusSetting,
    FieldValue,
    NumberFieldSetting,
    ObservationField,
    Species,
    SpeciesConsensusSetting,
    ThreatCategoryProposal,
    wording_from_json,
)
from pacha.annotation.field_rules import holds_name, is_given, names_of
from pacha.annotation.rule_records import mark_species
from pacha.annotation.species_settings import (
    forget_new_species_setting,
    show_new_species_settings,
)
from pacha.annotation.versions import CatalogueVersion, chain_of, normal_wording
from pacha.shared_kernel.coordinators import CoordinatorsInForce
from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldReaders,
    TaxonRank,
    ThreatCategoryProposalState,
)
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    OrganisationId,
    RecordId,
    ThreatCategoryProposalId,
)
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey, Interval, MultilingualText

# The fields that PACHA gives, by the Camtrap DP column that only they carry. A version never
# changes that column, so it names the field whatever name the field's row shows (D-1098).
_GIVEN_BY_COLUMN: Final = {default.camtrap_column: default for default in DEFAULT_FIELDS}
_COLUMN_OF_ROLE: Final = {default.role: default.camtrap_column for default in DEFAULT_FIELDS}
OBSERVATION_FIELD: Final = ObservationField.record_type
FIELD_VALUE: Final = FieldValue.record_type
SPECIES: Final = Species.record_type
VALUE_TYPES: Final = (FIELD_VALUE, SPECIES)
"""The record types whose versions make a value: its first record may be a species."""
NUMBER_FIELD_SETTING: Final = NumberFieldSetting.record_type
FIELD_CONSENSUS_SETTING: Final = FieldConsensusSetting.record_type
SPECIES_CONSENSUS_SETTING: Final = SpeciesConsensusSetting.record_type
PROPOSAL: Final = ThreatCategoryProposal.record_type
REMOVED: Final = "removed"
"""The key that only the body of a deletion holds, as ``RemovalRecord.body`` writes it."""

_KEEP_VERSION: Final = (
    "INSERT OR REPLACE INTO field_version"
    " (id, entity, record_type, number, supersedes, author, body, arrived_stamp, counts)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
# The founding record gives fixed and the Camtrap DP column (D-1098), and Models and datasets
# decides model_on and models, so a version's body holds none of them. The conflict clause
# therefore changes only what a version carries and leaves those four as they are (D-265, D-580).
_UPSERT_FIELD: Final = (
    "INSERT INTO observation_field (id, name, description, kind, several_values,"
    " answer_granularity, level_of_measurement, fixed, retired, readers, model_on, camtrap_column,"
    " has_standard_column, models, organisation)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, 0, NULL, 0, '[]', ?)"
    " ON CONFLICT (id) DO UPDATE SET name = excluded.name, description = excluded.description,"
    " retired = excluded.retired, readers = excluded.readers"
)
_UPSERT_VALUE: Final = (
    "INSERT INTO field_value (id, name, definition, shown_first, camtrap_term, added_at, retired,"
    " field, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
    " ON CONFLICT (id) DO UPDATE SET name = excluded.name, definition = excluded.definition,"
    " shown_first = excluded.shown_first, camtrap_term = excluded.camtrap_term,"
    " retired = excluded.retired, position = excluded.position"
)
# The taxon belongs to the value's first record, which no later version changes, so a row that
# exists holds the same taxon and a second handing leaves it as it is (C52 of D-1079). The founding
# and the rule of the sensitive list decide sensitive, so no version's body holds it (D-946). The
# version of the rule in force marks a new row at once. The mark identified_individually follows
# the version in force of the species, which _MARK_SPECIES writes (D-284).
_INSERT_SPECIES: Final = (
    "INSERT INTO species (id, scientific_name, rank, feeding_guild, sensitive,"
    ' identified_individually, taxonomic_group, "group") VALUES (?, ?, ?, ?, 0, 0, ?, NULL)'
    " ON CONFLICT (id) DO NOTHING"
)
_MARK_SPECIES: Final = "UPDATE species SET identified_individually = ? WHERE id = ?"
# A proposal row shows once its species row does. The state, the reason of a rejection and the rule
# version that accepted it belong to later records, so the insert leaves a row that exists as it
# is (D-946), and pacha.annotation.proposal_states derives them.
_SHOW_PROPOSAL: Final = (
    "INSERT INTO threat_category_proposal (id, threat_list, category, state, rejection_reason,"
    " proposed_by, accepted_in, species) SELECT ?, ?, ?, ?, NULL, ?, NULL, id FROM species"
    " WHERE id = ? ON CONFLICT (id) DO NOTHING"
)
# Only a proposal's own record, which supersedes nothing, shows its row. A rejection carries the
# whole proposal too, yet it changes only a row that shows, so a proposal whose record does not
# count stays away (D-370).
_PROPOSALS_OF_FIELD: Final = (
    "SELECT entity, body FROM field_version WHERE record_type = ? AND supersedes IS NULL"
    " AND json_extract(body, '$.species') IN (SELECT s.id FROM species s"
    " JOIN field_value v ON v.id = s.id WHERE v.field = ?) ORDER BY entity"
)
# An answer that counts and names the field or the value. The arrival check sets ``counted`` when
# an answer's record arrives, so an answer that waits in its author's outbox stays out, and every
# computer judges a deletion alike (UC-43 E3.1, D-370, D-1091). The deletion of a value reads the
# values that an answer chose, and the deletion of a field reads the fields that an answer was
# given to, whichever value it chose.
_ANSWERED_FIELD: Final = (
    "SELECT 1 FROM observation o JOIN answer a ON a.id = o.id"
    " JOIN field_of_a_sequence f ON f.id = o.field_of_a_sequence"
    " WHERE f.field = ? AND a.counted = 1 LIMIT 1"
)
_ANSWERED_VALUE: Final = (
    "SELECT 1 FROM observation_values v JOIN answer a ON a.id = v.observation"
    " WHERE v.field_value = ? AND a.counted = 1 LIMIT 1"
)
# The setting of a restriction shows under its record's identifier, which a record that does not
# count must leave, as a version does (D-370).
_FORGET_SETTING_OF_RECORD: Final = "DELETE FROM field_consensus_setting WHERE id = ?"
# A number field takes its range and tolerance from the first setting that the author of its first
# version signed, since a record creates it with its field. A later change belongs to a version of
# the consensus rule, which only a coordinator signs (D-932, D-1114). A setting that its author held
# back is such a change once an earlier version gave the field one. The caller has deleted the
# settings that the field's own records gave, so the table holds those of the versions alone.
_FIRST_NUMBER_SETTING: Final = (
    "SELECT given.id, given.body FROM field_version AS given JOIN field_version AS made"
    " ON made.author = given.author AND made.entity = :field AND made.record_type = :made"
    " AND made.number = 1 AND made.supersedes IS NULL AND made.counts = 1"
    " WHERE given.record_type = :given AND given.supersedes IS NULL"
    " AND json_extract(given.body, '$.field') = :field"
    " AND NOT EXISTS (SELECT 1 FROM number_field_setting AS ruled"
    "  JOIN consensus_rule AS rule ON rule.id = ruled.consensus_rule"
    "  WHERE ruled.number_field = :field"
    "  AND (rule.arrived_at, rule.arrived_record) < (given.arrived_stamp, given.id))"
    " ORDER BY given.arrived_stamp IS NULL, given.arrived_stamp, given.id LIMIT 1"
)
# Only the settings that the field's own records gave go: each version of the consensus rule gives
# the field a setting of its own, which the rule's handler keeps (A238).
_FORGET_FIELD_SETTINGS: Final = (
    "DELETE FROM field_consensus_setting WHERE observation_field = ? AND id IN"
    " (SELECT entity FROM field_version WHERE record_type = ?)"
)
_VERSIONS_OF: Final = (
    "SELECT id, number, supersedes, arrived_stamp, counts, body FROM field_version WHERE entity = ?"
)
# Version 1 marks a creation, and the first change of a field that PACHA gave is version 2
# (D-580), so number = 1 finds every field that a record created. ``chain`` then keeps only the
# versions that arrived and count, which every computer holds alike (D-370, D-1091).
_CREATED_FIELDS: Final = (
    "SELECT DISTINCT entity FROM field_version WHERE record_type = ? AND number = 1 AND entity != ?"
)
# The creations of a field's values that share one arrival, in the order that the bus hands the
# records of a file, so that each is judged against the ones before it (D-1091). Version 1 marks
# a creation, as for the fields above.
_VALUE_CREATIONS_OF_AN_ARRIVAL: Final = (
    "SELECT id, entity, body FROM field_version WHERE record_type IN (?, ?) AND number = 1"
    " AND json_extract(body, '$.field') = ? AND arrived_stamp IS ? ORDER BY id"
)
_VERSIONS_OF_FIELD: Final = (
    "SELECT entity, id, number, supersedes, arrived_stamp, counts, body FROM field_version"
    " WHERE record_type IN ({types}) AND json_extract(body, '$.field') = ?"
)


def _is_creation(record: Record) -> bool:
    # A creation replaces nothing and its body says version 1. The first change of a field that
    # PACHA gave replaces nothing either, since no record made the field, but its body says
    # version 2 (D-580). Only the body's number tells the two apart.
    return record.superseded_record is None and int(str(record.body.get("version", 1))) == 1


def _is_identifier(text: object) -> bool:
    # PACHA writes an identifier in one form. uuid.UUID also reads others, such as one whose
    # hyphens moved, which another module's reader leaves out.
    try:
        return str(uuid.UUID(str(text))) == text
    except ValueError:
        return False


def has_species_form(record: Record) -> bool:
    """Tell whether a record of the species field has the form in which PACHA writes a species.

    A species starts with a Species record that carries the species' own identifier and its
    scientific name, and that names no replacement. Each later version writes the identifiers of the
    species and of what replaces it as every record does.

    The Field register reads the same records to protect the stations of a sensitive species, and
    it leaves out one that it cannot read. A changed copy of PACHA could otherwise send a split
    whose new species shows here and protects no station (D-949, D-1114).

    Args:
        record: A record of a value of the species field.

    Returns:
        False for a record that no command writes, which must leave no row.
    """
    body = record.body
    replaced_by = body.get("replaced_by", [])
    if not isinstance(replaced_by, list):
        return False
    if record.superseded_record is None:
        # A record that replaces none starts the species. One that gives another version number
        # than 1 would escape the check of the names, which reads that number (UC-43 E1.1).
        return (
            _is_creation(record)
            and record.type == SPECIES
            and body["value"] == str(record.identifier)
            and "scientific_name" in body
            and not replaced_by
        )
    return all(_is_identifier(each) for each in (body["value"], *replaced_by))


def _ends_by_restriction(body: Mapping[str, object]) -> bool:
    # True while the version in force restricts the field to some readers (UC-43 V5, D-955). The
    # caller shows only a field whose last version is no deletion, so the body names its readers.
    return str(body["readers"]) != FieldReaders.EVERY_MEMBER.value


def _is_replaced_by(
    head: tuple[CatalogueVersion, dict[str, object]] | None, value: uuid.UUID
) -> bool:
    # A value that a merge or a split replaced holds no name against the value that replaces it,
    # since the merge may keep one of the names it joins (UC-43 V3, I-72).
    return head is not None and str(value) in listed_ids(head[1], "replaced_by")


def _is_removed(head: tuple[CatalogueVersion, dict[str, object]] | None) -> bool:
    # A deletion is a version whose body holds the key of the thing it removes (UC-43 Delete).
    return head is not None and REMOVED in head[1]


def _uuid(body: Mapping[str, object], name: str) -> uuid.UUID:
    return uuid.UUID(str(body[name]))


def _depends_on(body: Mapping[str, object]) -> frozenset[ObservationFieldId]:
    # A deletion's body names no dependency, and a version's body lists the fields it depends on.
    named = body.get("depends_on", [])
    if not isinstance(named, list):
        message = f"a field's record lists the fields it depends on, not {named!r}"
        raise TypeError(message)
    return frozenset(ObservationFieldId(uuid.UUID(str(each))) for each in named)


def _json(value: object) -> str:
    # Sorted keys and no spaces give one text for one body, whatever its key order, so the live
    # file and a file rebuilt from the records hold the same bytes (C52 of D-1079).
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _ends(body: Mapping[str, object]) -> bool:
    # A field ends for the open batches when its version in force is deleted, retired or
    # restricted to some readers (UC-43 Update step 4, Delete step 2, V5).
    return (
        REMOVED in body
        or bool(body["retired"])
        or str(body.get("readers", FieldReaders.EVERY_MEMBER.value))
        != FieldReaders.EVERY_MEMBER.value
    )


def listed_ids(body: Mapping[str, object], name: str) -> tuple[str, ...]:
    """Read the identifiers that a record's body lists under a key.

    Args:
        body: The record's body.
        name: The key, such as ``replaced_by``.

    Returns:
        The identifiers as text, in the order the body gives them; none for a key that an earlier
        version of the record does not write (D-1093).

    Raises:
        TypeError: The key holds something other than a list.
    """
    found = body.get(name)
    if found is None:
        return ()
    if not isinstance(found, list):
        message = f"a record lists the identifiers under {name!r}, not {found!r}"
        raise TypeError(message)
    return tuple(str(each) for each in found)


def _optional_wording(body: Mapping[str, object], name: str) -> str | None:
    written = body[name]
    return None if written is None else str(to_column(wording_from_json(written)))


def _number(body: Mapping[str, object], name: str) -> float:
    written = body[name]
    if not isinstance(written, int | float):
        message = f"a record body holds a number for {name}, not {written!r}"
        raise TypeError(message)
    return float(written)


def listed_by_arrivals(connection: sqlite3.Connection, species: uuid.UUID) -> bool | None:
    """Tell whether a species is on the list, by the records that arrived (D-284).

    The row of the species follows her own mark at once, while it still waits (D-577). A state
    that every computer must derive alike reads this instead, since a change that waits moves no
    state on the other computers (D-370, D-1091).

    Args:
        connection: The connection to Annotation's own file.
        species: The species.

    Returns:
        The mark of the version in force among the arrived ones, or None when no record versioned
        the species, so that its row holds the mark.
    """
    rows = connection.execute(_VERSIONS_OF, (str(species),)).fetchall()
    if not rows:
        return None
    chain = _chain_of_rows(rows, arrived_only=True, waiting_deletion=False)
    return bool(chain and chain[-1][1].get("identified_individually"))


def _chain_of_rows(
    rows: Sequence[Sequence[object]], *, arrived_only: bool, waiting_deletion: bool
) -> list[tuple[CatalogueVersion, dict[str, object]]]:
    # One reader turns the rows of both queries into a chain, so one entity and every value of a
    # field follow the same rule for which version counts (D-370). A row holds id, number,
    # supersedes, arrived_stamp, counts and body, in that order.
    bodies: dict[RecordId, dict[str, object]] = {}
    versions: list[CatalogueVersion] = []
    for record_text, number, supersedes, stamp, counts, body in rows:
        if arrived_only and stamp is None:
            continue
        record = RecordId(uuid.UUID(str(record_text)))
        bodies[record] = json.loads(str(body))
        arrival = (
            None if stamp is None else ArrivalKey(dt.datetime.fromisoformat(str(stamp)), record)
        )
        versions.append(
            CatalogueVersion(
                record,
                int(str(number)),
                None if supersedes is None else RecordId(uuid.UUID(str(supersedes))),
                arrival,
                counts=bool(counts),
            )
        )
    chain = [(version, bodies[version.record]) for version in chain_of(versions)]
    if not waiting_deletion and chain and REMOVED in chain[-1][1] and chain[-1][0].arrival is None:
        # The rows follow the arrival of a deletion, so the author's computer and every other
        # one hold the same rows when an answer arrives for the rule to judge (D-370, D-1091).
        chain.pop()
    return chain


@dataclass(frozen=True, slots=True)
class _OtherField:
    """A field that an arriving creation is judged against, as every computer knows it."""

    name: MultilingualText
    kind: FieldKind


def _other_from(body: Mapping[str, object]) -> _OtherField:
    return _OtherField(wording_from_json(body["name"]), FieldKind(str(body["kind"])))


class FieldRows:
    """Keeps the versions of the fields, values and settings, and rebuilds the rows they show."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection of the subscriber's open transaction.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def keep_version(
        self, record: Record, arrival: ArrivalKey | None, entity: uuid.UUID, *, counts: bool
    ) -> bool:
        """Keep one version's row, unless its record arrived and was judged already.

        Args:
            record: The version's record.
            arrival: The record's arrival key, or None while it waits.
            entity: The field, value or setting that it versions.
            counts: The judgement of its arrival.

        Returns:
            True when the row was written, False when the record had arrived and been judged.
        """
        kept = self._connection.execute(
            "SELECT arrived_stamp FROM field_version WHERE id = ?", (str(record.identifier),)
        ).fetchone()
        if kept is not None and kept[0] is not None:
            # An arrival is judged once, against what arrived before it and the versions of its
            # own file; a second handing meets later arrivals and must not judge it again, nor
            # the creations of its file that its deletion or rename freed (C52 of D-1079).
            return False
        superseded = record.superseded_record
        self._connection.execute(
            _KEEP_VERSION,
            (
                str(record.identifier),
                str(entity),
                record.type,
                int(str(record.body.get("version", 1))),
                None if superseded is None else str(superseded),
                str(record.author),
                _json(record.body),
                None if arrival is None else to_column(arrival.stamp),
                int(counts),
            ),
        )
        return True

    def is_overtaken(self, record: Record, entity: uuid.UUID) -> bool:
        """Tell whether a version that arrives lost, to a rival or through the version it replaces.

        Two experts may change one version on two computers. The change whose record arrived
        first counts, and the other stays in the history marked not counted (UC-43 E10, D-370).
        A version that replaces a version which does not count is not counted either: the chain
        leaves it out, and the history says so, since she makes both changes again (UC-43 E10.2).

        Args:
            record: The version's record.
            entity: The field or value that it versions.

        Returns:
            True when another version of the entity replaced the same version and arrived before
            this one, or when the version that this one replaces does not count. Two creations of
            one field both replace none, so the later one lost. A rival that lost counts here too,
            since it lost to a version that arrived before it, and that version also arrived before
            this one. A creation that lost its name to another field is such a rival as well, so no
            second creation brings back a field that every computer left out.
        """
        superseded = record.superseded_record
        rival = self._connection.execute(
            "SELECT 1 FROM field_version WHERE entity = ? AND supersedes IS ? AND id != ?"
            " AND arrived_stamp IS NOT NULL",
            (str(entity), None if superseded is None else str(superseded), str(record.identifier)),
        ).fetchone()
        if rival is not None:
            return True
        if superseded is None:
            return False
        lost = self._connection.execute(
            "SELECT 1 FROM field_version WHERE id = ? AND counts = 0", (str(superseded),)
        ).fetchone()
        return lost is not None

    def is_beaten_by_answer(self, record: Record, entity: uuid.UUID) -> bool:
        """Tell whether a deletion that arrives lost to an answer that arrived before it.

        An answer that names the field or the value keeps it, so the deletion stays in the
        history, marked not counted, and its author makes the retirement instead (UC-43 E3,
        E3.1, D-370).

        Args:
            record: The version's record.
            entity: The field or value that it versions.

        Returns:
            True when the record is a deletion and an answer that arrived and counts names the
            entity. A version that is no deletion never loses to an answer.
        """
        if REMOVED not in record.body:
            return False
        statement = _ANSWERED_FIELD if record.type == OBSERVATION_FIELD else _ANSWERED_VALUE
        return self._connection.execute(statement, (str(entity),)).fetchone() is not None

    def is_deleted(self, entity: uuid.UUID, *, waiting: bool = False) -> bool:
        """Tell whether the version in force of a field or value is its deletion.

        Args:
            entity: The field or value.
            waiting: Count a deletion that still waits, as the author's computer does when it
                reads the field; the rows follow only a deletion that arrived.

        Returns:
            True when the deletion that counts is the last version of the entity.
        """
        chain = self.chain(entity, waiting_deletion=waiting)
        return bool(chain) and REMOVED in chain[-1][1]

    def forget_version(self, record: RecordId) -> None:
        """Delete the row of a version whose record does not count, and the setting row it showed.

        The setting of a restricted field shows under the identifier of its record, so the rows of
        the field rebuilt afterwards would not find it among the versions that they keep and would
        leave it (UC-43 V5).

        Args:
            record: The version's record.
        """
        self._connection.execute("DELETE FROM field_version WHERE id = ?", (str(record),))
        self._connection.execute(_FORGET_SETTING_OF_RECORD, (str(record),))

    def chain(
        self, entity: uuid.UUID, *, arrived_only: bool = False, waiting_deletion: bool = False
    ) -> list[tuple[CatalogueVersion, dict[str, object]]]:
        """Give the versions of a field, value or setting that count, oldest first, with bodies.

        A field or value that PACHA gave the organisation has no creation, so its first change,
        which replaces nothing, starts the chain (D-580).

        Args:
            entity: The field, value or setting.
            arrived_only: Keep only the versions whose record arrived, which is what every
                computer holds alike; a version that still waits is on its author's computer
                alone.
            waiting_deletion: Keep a deletion that still waits as the last version, which only
                the reads that hide the entity from its author want; the rows never follow it.

        Returns:
            The chain of ``versions.chain_of`` with each version's body.
        """
        rows = self._connection.execute(_VERSIONS_OF, (str(entity),)).fetchall()
        return _chain_of_rows(rows, arrived_only=arrived_only, waiting_deletion=waiting_deletion)

    def founding_name(self, value: FieldValue) -> MultilingualText:
        """Give the name that the founding of the organisation gave a value of a default field.

        Args:
            value: A value that PACHA gave (``field_rules.is_given``), whose position is its
                place in the default list of its field.

        Returns:
            The name that PACHA ships for that place.
        """
        ((column,),) = self._connection.execute(
            "SELECT camtrap_column FROM observation_field WHERE id = ?", (str(value.field),)
        ).fetchall()
        return _GIVEN_BY_COLUMN[str(column)].values[value.position].name

    def heads(
        self,
        record_types: tuple[str, ...],
        field: uuid.UUID,
        *,
        arrived_only: bool = False,
        waiting_deletion: bool = False,
    ) -> dict[uuid.UUID, tuple[CatalogueVersion, dict[str, object]] | None]:
        """Give the version in force of every value or setting of a field, in one read.

        Args:
            record_types: The types of the entities' records: a value's versions are FieldValue
                records, and its first record may be a Species; a setting's are its own type.
            field: The field that holds them.
            arrived_only: Keep only the versions whose record arrived, which every computer holds
                alike (D-370, D-1091).
            waiting_deletion: Keep a deletion that still waits as an entity's version in force.

        Returns:
            The version in force and its body, by entity; None for an entity whose versions do
            not count.
        """
        grouped: dict[uuid.UUID, list[sqlite3.Row | tuple[object, ...]]] = {}
        # The statement's placeholders come from the number of types, never from their text.
        statement = _VERSIONS_OF_FIELD.format(types=", ".join("?" * len(record_types)))
        for entity, *columns in self._connection.execute(statement, (*record_types, str(field))):
            grouped.setdefault(uuid.UUID(str(entity)), []).append(tuple(columns))
        heads: dict[uuid.UUID, tuple[CatalogueVersion, dict[str, object]] | None] = {}
        for entity, rows in sorted(grouped.items(), key=lambda item: str(item[0])):
            chain = _chain_of_rows(
                rows, arrived_only=arrived_only, waiting_deletion=waiting_deletion
            )
            heads[entity] = chain[-1] if chain else None
        return heads

    def holds_species(self, field: uuid.UUID) -> bool:
        """Tell whether a field is the species field, which the founding gave its row (I-50).

        Args:
            field: The field.

        Returns:
            True for the species field.
        """
        found = self._connection.execute(
            "SELECT 1 FROM observation_field WHERE id = ? AND kind = ?",
            (str(field), FieldKind.SPECIES.value),
        ).fetchone()
        return found is not None

    def _others(self, field: uuid.UUID) -> list[_OtherField]:
        # A creation is judged against what every computer holds alike: the fields that PACHA gave,
        # as their arrived versions leave them, and the fields whose creation arrived and counts.
        # A field that only waits, or whose rename waits, exists on one computer alone, so judging
        # by it would let two computers decide differently (D-370, D-1091).
        others: list[_OtherField] = []
        for other, column in self._connection.execute(
            "SELECT id, camtrap_column FROM observation_field WHERE id != ?", (str(field),)
        ).fetchall():
            entity = uuid.UUID(str(other))
            if not is_given(entity):
                continue
            chain = self.chain(entity, arrived_only=True)
            if chain:
                others.append(_other_from(chain[-1][1]))
            else:
                # No version of it arrived, so every computer holds the name that the founding
                # record gave it (D-1098). The row may show a version that still waits here, which
                # the other computers have not seen (D-370).
                default = _GIVEN_BY_COLUMN[str(column)]
                others.append(_OtherField(default.name, default.kind))
        for (created,) in self._connection.execute(
            _CREATED_FIELDS, (OBSERVATION_FIELD, str(field))
        ):
            chain = self.chain(uuid.UUID(str(created)), arrived_only=True)
            # A field that a deletion took away holds no name any more.
            if chain and REMOVED not in chain[-1][1]:
                others.append(_other_from(chain[-1][1]))
        return others

    def is_taken(self, field: uuid.UUID, wording: MultilingualText, kind: FieldKind) -> bool:
        """Tell whether a field that arrived and counts holds the name or the individual place.

        Args:
            field: The field whose creation is judged.
            wording: Its name with its translations.
            kind: Its kind.

        Returns:
            True when another field holds one of its names in any language, retired ones
            included (I-72), or when the field is an individual field and another one exists
            (I-50).
        """
        names = names_of(wording)
        return any(
            holds_name(other.name, names)
            or (kind is FieldKind.INDIVIDUAL and other.kind is FieldKind.INDIVIDUAL)
            for other in self._others(field)
        )

    def is_value_taken(
        self,
        field: uuid.UUID,
        value: uuid.UUID,
        wording: MultilingualText,
        scientific: str | None,
        *,
        waiting: bool = False,
    ) -> bool:
        """Tell whether a value that arrived and counts holds one of the names of a new value.

        An arrival is judged by what every computer holds: the values whose creation arrived and
        counts, each under the name that its arrived versions leave, and the starting values that
        PACHA gave, under the name of their default when no version of them arrived. A value that
        only waits, or whose rename only waits, exists on one computer alone (D-370, D-1091). A
        value whose deletion arrived and counts holds no name any more (UC-43 Delete).

        A creation that waits is its author's act on her own computer, where her reads already hide
        the value that her deletion removes and show the name that her rename gives. Her earlier
        acts reach the cloud before the creation, so its judgement reads them too and stays in
        step with what she sees (D-577, D-1091).

        Args:
            field: The field that holds the value.
            value: The value whose creation is judged.
            wording: Its name with its translations.
            scientific: The scientific name of a species, or None for any other value. An empty
                one is no name, so it holds none.
            waiting: Whether the creation still waits in its author's outbox.

        Returns:
            True when another value of the field holds one of its names in any language, retired
            ones included (I-72), or when another species holds the scientific name (UC-43 E1).
        """
        heads = self._judged_heads(field, waiting=waiting)
        names = names_of(wording)
        if any(holds_name(other, names) for other in self._arrived_names(field, value, heads)):
            return True
        # No command writes a species without its scientific name, yet the arrival judges any record
        # that passes its check, and an empty text is no name to hold (UC-43 E1).
        compared = normal_wording(scientific or "")
        if not compared:
            return False
        return any(
            normal_wording(str(written)) == compared
            for written in self._arrived_scientific_names(field, value, heads)
        )

    def _judged_heads(
        self, field: uuid.UUID, *, waiting: bool
    ) -> dict[uuid.UUID, tuple[CatalogueVersion, dict[str, object]] | None]:
        # The version in force of each value that a creation is judged against. A creation that
        # waits also reads the deletions and renames that wait here, since only its author's
        # computer holds them and her earlier acts reach the cloud first (D-1091). A value whose own
        # creation still waits holds no name against it, because a creation that waits may yet
        # lose to a rival and only the arrivals decide between two (D-370).
        arrived = self.heads(VALUE_TYPES, field, arrived_only=True)
        if not waiting:
            return arrived
        own = self.heads(VALUE_TYPES, field, waiting_deletion=True)
        return {
            entity: head if arrived.get(entity) is not None or is_given(entity) else None
            for entity, head in own.items()
        }

    def _arrived_names(
        self,
        field: uuid.UUID,
        value: uuid.UUID,
        heads: dict[uuid.UUID, tuple[CatalogueVersion, dict[str, object]] | None],
    ) -> list[MultilingualText]:
        names = [
            wording_from_json(head[1]["name"])
            for entity, head in heads.items()
            if entity != value
            and head is not None
            and not _is_removed(head)
            and not _is_replaced_by(head, value)
        ]
        row = self._connection.execute(
            "SELECT camtrap_column FROM observation_field WHERE id = ?", (str(field),)
        ).fetchone()
        if row is None or row[0] is None:
            return names
        # A starting value with no arrived version holds the name that the founding gave it. Its
        # row may show a rename that only waits here, which the other computers have not seen.
        default = _GIVEN_BY_COLUMN[str(row[0])].values
        for identifier, position in self._connection.execute(
            "SELECT id, position FROM field_value WHERE field = ?", (str(field),)
        ).fetchall():
            entity = uuid.UUID(str(identifier))
            if entity != value and is_given(entity) and heads.get(entity) is None:
                names.append(default[int(position)].name)
        return names

    def _arrived_scientific_names(
        self,
        field: uuid.UUID,
        value: uuid.UUID,
        heads: dict[uuid.UUID, tuple[CatalogueVersion, dict[str, object]] | None],
    ) -> list[object]:
        # The scientific name belongs to the species' first record, which no version changes, so
        # a deletion of the species is the only way that the name goes (UC-43 Delete).
        return [
            written
            for entity, written in self._connection.execute(
                "SELECT entity, json_extract(body, '$.scientific_name') FROM field_version"
                " WHERE record_type = ? AND arrived_stamp IS NOT NULL AND counts = 1"
                " AND json_extract(body, '$.field') = ? AND entity != ?",
                (SPECIES, str(field), str(value)),
            ).fetchall()
            if not _is_removed(heads.get(uuid.UUID(str(entity))))
            and not _is_replaced_by(heads.get(uuid.UUID(str(entity))), value)
        ]

    def judge_waiting_creations(self) -> list[uuid.UUID]:
        """Hide each waiting creation that an arrived creation took the name or place of.

        Returns:
            Every field whose creation still waits, for the handler to show again.
        """
        waiting = self._connection.execute(
            "SELECT entity, body FROM field_version WHERE record_type = ?"
            " AND number = 1 AND supersedes IS NULL AND arrived_stamp IS NULL",
            (OBSERVATION_FIELD,),
        ).fetchall()
        fields: list[uuid.UUID] = []
        for entity, body in waiting:
            field = uuid.UUID(str(entity))
            written = json.loads(str(body))
            taken = self.is_taken(
                field, wording_from_json(written["name"]), FieldKind(str(written["kind"]))
            )
            self._connection.execute(
                "UPDATE field_version SET counts = ? WHERE entity = ? AND number = 1"
                " AND supersedes IS NULL AND arrived_stamp IS NULL",
                (int(not taken), str(field)),
            )
            fields.append(field)
        return sorted(fields, key=str)

    def count_creations_with_freed_names(
        self, field: uuid.UUID, arrival: ArrivalKey | None
    ) -> None:
        """Count each value's creation of one act whose names are free, after a version frees them.

        A creation is judged when it is handed, and the records of one act reach the handler in
        any order, so a creation handed before the deletion or the rename that frees its name
        met the name still held. All the records of one file share one arrival, and D-370 judges
        a record against the state at that arrival, so the creation counts as if its file's
        deletions and renames had come first. A creation that counts stays as it is, since a
        deletion or a rename only frees names, and a creation of an earlier file keeps its own
        judgement (D-370, D-1091).

        Args:
            field: The field that holds the values.
            arrival: The arrival of the deletion or rename just kept, which the creations to
                judge share, or None when it waits and those creations wait too.
        """
        creations = self._connection.execute(
            _VALUE_CREATIONS_OF_AN_ARRIVAL,
            (*VALUE_TYPES, str(field), None if arrival is None else to_column(arrival.stamp)),
        ).fetchall()
        for record, entity, body in creations:
            written = json.loads(str(body))
            scientific = written.get("scientific_name")
            taken = self.is_value_taken(
                field,
                uuid.UUID(str(entity)),
                wording_from_json(written["name"]),
                None if scientific is None else str(scientific),
                waiting=arrival is None,
            )
            if not taken:
                self._connection.execute(
                    "UPDATE field_version SET counts = 1 WHERE id = ?", (str(record),)
                )

    def show_field(self, field: uuid.UUID) -> None:
        """Rebuild the rows of one field: itself, its dependencies, its number, settings and values.

        A field without a version keeps the rows that PACHA gave it. A field whose creation lost
        has no rows, and neither have its values and settings.

        Args:
            field: The field.
        """
        chain = self.chain(field)
        if not chain:
            if not is_given(field):
                # A field that a record created lives only by its versions (D-265, D-580), and
                # none counts, so its rows go.
                self._erase(field)
            elif self._shown(field):
                # The founding record gave this field its row and no version (D-1098), yet a
                # record may add a value or a setting to it, so those rows are shown again.
                self._show_settings(field)
                self._show_values(field)
            return
        _, body = chain[-1]
        if REMOVED in body:
            # The deletion took the field and, with it, every value (UC-43 Delete, Q2).
            self._erase(field, deleted=True)
            return
        key = str(field)
        self._connection.execute(
            _UPSERT_FIELD,
            (
                key,
                _optional_wording(body, "name"),
                _optional_wording(body, "description"),
                _text(body, "kind"),
                int(bool(body["several_values"])),
                _text(body, "answer_granularity"),
                _text(body, "level_of_measurement"),
                int(bool(body["retired"])),
                _text(body, "readers"),
                _text(body, "organisation"),
            ),
        )
        self._connection.execute(
            "DELETE FROM observation_field_dependents WHERE dependents = ?", (key,)
        )
        depends_on = body["depends_on"]
        if not isinstance(depends_on, list):
            message = f"a field's record lists the fields it depends on, not {depends_on!r}"
            raise TypeError(message)
        # A version may name a field that a deletion took away since, and no link to a deleted
        # field stays in observation_field_dependents. Only an arrived deletion counts here,
        # since a deletion that waits takes no row away (D-370, D-1091).
        self._connection.executemany(
            "INSERT OR IGNORE INTO observation_field_dependents (depends_on, dependents)"
            " VALUES (?, ?)",
            [(str(each), key) for each in depends_on if not self.is_deleted(uuid.UUID(str(each)))],
        )
        if body["unit"] is not None:
            self._connection.execute(
                "INSERT OR REPLACE INTO number_field (id, unit) VALUES (?, ?)",
                (key, str(body["unit"])),
            )
        self._show_settings(field)
        self._show_values(field)

    def has_ended(self, field: uuid.UUID) -> bool:
        """Tell whether a retirement, a deletion or a restriction of the field arrived and counts.

        Only the versions that arrived decide, since a retirement that waits is on its author's
        computer alone and every other computer would judge a batch without it (D-370).

        Args:
            field: The field.

        Returns:
            True when the version in force among the arrived ones retires, deletes or restricts the
            field.
        """
        chain = self.chain(field, arrived_only=True)
        return bool(chain) and _ends(chain[-1][1])

    def history(self, field: uuid.UUID) -> FieldHistory:
        """Give what the versions of a field that arrived say about its end and its dependencies.

        A restricted field has ended for the open batches, which ask it no more (UC-43 V5). Its
        lifting returns it to the batches that recorded it.

        Only the versions that arrived count, since a version that waits is on its author's
        computer alone and every other computer would judge a batch without it (D-370). A field
        that PACHA gave names its dependencies in the founding's defaults until a version changes
        them, so a change of the given field's dependencies still knows what it replaced.

        Args:
            field: The observation field.

        Returns:
            Whether it ended, the fields it depended on first, those it depends on now and every
            field that any version named.
        """
        chain = self.chain(field, arrived_only=True)
        first = self._given_dependencies(field) if is_given(field) else frozenset()
        ever = set(first)
        for number, (_version, body) in enumerate(chain):
            named = _depends_on(body)
            if number == 0 and not is_given(field):
                first = named
            ever |= named
        now = _depends_on(chain[-1][1]) if chain else first
        ended = bool(chain) and _ends(chain[-1][1])
        return FieldHistory(ended=ended, first=first, now=now, ever=frozenset(ever))

    def _given_dependencies(self, field: uuid.UUID) -> frozenset[ObservationFieldId]:
        # The fields that PACHA gave an organisation depend on each other as the defaults say, and
        # each is found by the Camtrap DP column that only it carries (D-1098, D-805).
        row = self._connection.execute(
            "SELECT camtrap_column, organisation FROM observation_field WHERE id = ?", (str(field),)
        ).fetchone()
        if row is None or row[0] not in _GIVEN_BY_COLUMN:
            return frozenset()
        columns = [_COLUMN_OF_ROLE[role] for role in _GIVEN_BY_COLUMN[str(row[0])].depends_on]
        return frozenset(
            ObservationFieldId(uuid.UUID(str(found[0])))
            for column in columns
            for found in self._connection.execute(
                "SELECT id FROM observation_field WHERE camtrap_column = ? AND organisation = ?",
                (column, str(row[1])),
            )
        )

    def _shown(self, field: uuid.UUID) -> bool:
        row = self._connection.execute(
            "SELECT 1 FROM observation_field WHERE id = ?", (str(field),)
        ).fetchone()
        return row is not None

    def _erase(self, field: uuid.UUID, *, deleted: bool = False) -> None:
        # A field whose creation lost has only the rows that its own records gave. A deleted field
        # also takes the rows of its values, which PACHA gave if the field is its own, and the
        # links that other fields keep to it (D-1098). A field that PACHA gave reaches this call
        # only through a deletion, since its rows come from the founding record.
        key = str(field)
        self._forget_values(field, keeps=lambda _value: False)
        self._connection.execute("DELETE FROM number_field_setting WHERE number_field = ?", (key,))
        self._connection.execute(_FORGET_FIELD_SETTINGS, (key, FIELD_CONSENSUS_SETTING))
        self._connection.execute("DELETE FROM number_field WHERE id = ?", (key,))
        self._connection.execute(
            "DELETE FROM observation_field_dependents WHERE dependents = ?", (key,)
        )
        if deleted:
            self._connection.execute(
                "DELETE FROM observation_field_dependents WHERE depends_on = ?", (key,)
            )
        self._connection.execute("DELETE FROM observation_field WHERE id = ?", (key,))

    def _forget_values(self, field: uuid.UUID, *, keeps: Callable[[uuid.UUID], bool]) -> None:
        # The caller says which values keep their rows. A value that a record created has no row
        # once none of its versions counts, and a value that PACHA gave keeps its row unless a
        # deletion took it, since the founding record gave it and no version did (D-1098).
        for (found,) in self._connection.execute(
            "SELECT id FROM field_value WHERE field = ?", (str(field),)
        ).fetchall():
            value = uuid.UUID(str(found))
            if not keeps(value):
                # A proposal belongs to its species and goes with it, whether the species lost
                # its name or a deletion took it (UC-43 E1.1, Delete).
                self._connection.execute(
                    "DELETE FROM threat_category_proposal WHERE species = ?", (str(value),)
                )
                self._connection.execute(
                    "DELETE FROM species_taxonomic_group WHERE species = ?", (str(value),)
                )
                self._connection.execute("DELETE FROM species WHERE id = ?", (str(value),))
                forget_new_species_setting(self._connection, value)
                self._connection.execute(
                    "DELETE FROM field_value_replacing_values"
                    " WHERE replaced_values = ? OR replacing_values = ?",
                    (str(value), str(value)),
                )
                self._connection.execute("DELETE FROM field_value WHERE id = ?", (str(value),))

    def _show_settings(self, field: uuid.UUID) -> None:
        key = str(field)
        # Only the settings that the field's own records gave go. Each version of the consensus
        # rule gives the field a setting of its own, which the rule's handler keeps (A238).
        self._connection.execute(
            "DELETE FROM number_field_setting WHERE number_field = ?"
            " AND id IN (SELECT entity FROM field_version WHERE record_type = ?)",
            (key, NUMBER_FIELD_SETTING),
        )
        self._show_restriction(field)
        first = self._connection.execute(
            _FIRST_NUMBER_SETTING,
            {"field": key, "made": OBSERVATION_FIELD, "given": NUMBER_FIELD_SETTING},
        ).fetchone()
        if first is None:
            return
        entity, written = first
        body = json.loads(str(written))
        end = body["highest"]
        interval = Interval(
            _number(body, "lowest"), None if end is None else _number(body, "highest")
        )
        self._connection.execute(
            "INSERT OR REPLACE INTO number_field_setting"
            " (id, range, tolerance, consensus_rule, number_field) VALUES (?, ?, ?, ?, ?)",
            (
                str(entity),
                to_column(interval),
                _number(body, "tolerance"),
                _text(body, "rule"),
                key,
            ),
        )

    def _show_restriction(self, field: uuid.UUID) -> None:
        # The agreeing answers show while the field is restricted, from the setting that the last
        # restriction wrote. A setting counts only while the version that restricts the field
        # counts, so a restriction that lost to a rival leaves none, and a lifting takes the
        # setting away with the mark (UC-43 V5, V7, D-370).
        key = str(field)
        self._connection.execute(_FORGET_FIELD_SETTINGS, (key, FIELD_CONSENSUS_SETTING))
        chain = self.chain(field)
        if not chain or not _ends_by_restriction(chain[-1][1]):
            return
        place = {str(version.record): number for number, (version, _body) in enumerate(chain)}
        written = [
            (place[_text(head[1], "restriction")], entity, head[1])
            for entity, head in self.heads((FIELD_CONSENSUS_SETTING,), field).items()
            if head is not None and _text(head[1], "restriction") in place
        ]
        if not written:
            return
        _, entity, body = max(written, key=lambda each: (each[0], str(each[1])))
        self._connection.execute(
            "INSERT OR REPLACE INTO field_consensus_setting"
            " (id, consensus_rule, observation_field, agreeing_answers) VALUES (?, ?, ?, ?)",
            (str(entity), _text(body, "rule"), key, int(str(body["agreeing_answers"]))),
        )

    def _show_species(self, value: uuid.UUID) -> None:
        # The taxon belongs to the record that carries it, the value's first, which no later
        # version changes. A value of another field has no such record.
        chain = self.chain(value)
        first = next((body for _, body in chain if "scientific_name" in body), None)
        if first is None:
            return
        group = first["taxonomic_group"]
        self._connection.execute(
            _INSERT_SPECIES,
            (
                str(value),
                _text(first, "scientific_name"),
                TaxonRank(_text(first, "rank")).value,
                None if first["feeding_guild"] is None else _text(first, "feeding_guild"),
                None if group is None else str(group),
            ),
        )
        # A record without the mark was written before the list had an act, or takes the species
        # off it, so both read as off the list (D-284, D-1093).
        self._connection.execute(
            _MARK_SPECIES,
            (int(bool(chain[-1][1].get("identified_individually"))), str(value)),
        )
        # Its answers count at every rank above its own (D-293), so the vote reads the group of
        # each rank. A record that names none leaves the species without a rank above its genus.
        self._connection.executemany(
            "INSERT INTO species_taxonomic_group (species, rank, taxonomic_group) VALUES (?, ?, ?)"
            " ON CONFLICT (species, rank) DO NOTHING",
            [
                (str(value), TaxonRank(rank).value, str(each))
                for rank, each in _groups_by_rank(first).items()
            ],
        )

    def _show_values(self, field: uuid.UUID) -> None:
        key = str(field)
        heads = self.heads(VALUE_TYPES, field)
        gone = {entity for entity, head in heads.items() if head and REMOVED in head[1]}
        kept = {entity for entity, head in heads.items() if head}
        self._forget_values(
            field, keeps=lambda value: value not in gone and (value in kept or is_given(value))
        )
        for entity, head in heads.items():
            if head is None or entity in gone:
                continue
            body = head[1]
            self._connection.execute(
                _UPSERT_VALUE,
                (
                    str(entity),
                    _optional_wording(body, "name"),
                    _optional_wording(body, "definition"),
                    int(bool(body["shown_first"])),
                    None if body["camtrap_term"] is None else str(body["camtrap_term"]),
                    _text(body, "added_at"),
                    int(bool(body["retired"])),
                    key,
                    int(str(body["position"])),
                ),
            )
            self._show_species(entity)
        self._show_replacements(field, heads)
        show_new_species_settings(self._connection, field)
        # A species' value may arrive after the version of the rule that lists the species, so
        # the version in force marks the organisation's species once a field's values show
        # (D-948, C52 of D-1079).
        owner = self._connection.execute(
            "SELECT organisation FROM observation_field WHERE id = ?", (key,)
        ).fetchone()
        if owner is not None:
            mark_species(self._connection, OrganisationId(uuid.UUID(str(owner[0]))))
        self._show_proposals(field)

    def _show_replacements(
        self,
        field: uuid.UUID,
        heads: dict[uuid.UUID, tuple[CatalogueVersion, dict[str, object]] | None],
    ) -> None:
        # Each retired value names the values that replace it, from its version in force. A link
        # shows only for a replacing value whose row exists, so a new value that lost its name to
        # a rival at its arrival leaves no link, and its old values stay retired (UC-43 V3, E1.1).
        # A deletion's body lists no replacement, so a deleted value gets no link here.
        self._connection.execute(
            "DELETE FROM field_value_replacing_values WHERE replaced_values IN"
            " (SELECT id FROM field_value WHERE field = ?)",
            (str(field),),
        )
        for entity, head in heads.items():
            if head is None:
                continue
            for replacing in listed_ids(head[1], "replaced_by"):
                self._connection.execute(
                    "INSERT OR IGNORE INTO field_value_replacing_values"
                    " (replaced_values, replacing_values)"
                    " SELECT ?, id FROM field_value WHERE id = ? AND field = ?",
                    (str(entity), replacing, str(field)),
                )

    def _show_proposals(self, field: uuid.UUID) -> None:
        # A proposal lives only by its record and by the species that it concerns. A species whose
        # creation lost has no row, so its proposals show nothing (UC-43 E1.1).
        for entity, written in self._connection.execute(
            _PROPOSALS_OF_FIELD, (PROPOSAL, str(field))
        ).fetchall():
            self.show_proposal(
                ThreatCategoryProposalId(uuid.UUID(str(entity))), json.loads(str(written))
            )

    def show_proposal(self, proposal: ThreatCategoryProposalId, body: Mapping[str, object]) -> None:
        """Show a proposal once its species shows, and take the row away until then.

        A row that an earlier handing showed for a species that lost its name goes here, so that a
        replay gives the rows of a fresh file (C52 of D-1079). A rejection counts only once the
        proposal's own record and its species show (pacha.annotation.proposal_states), so a
        row that this method inserts has no counted rejection yet and starts Pending.

        Args:
            proposal: The proposal's identifier.
            body: The body of the proposal's own record.
        """
        self._connection.execute(
            "DELETE FROM threat_category_proposal AS p WHERE p.id = ?"
            " AND NOT EXISTS (SELECT 1 FROM species AS s WHERE s.id = p.species)",
            (str(proposal),),
        )
        self._connection.execute(
            _SHOW_PROPOSAL,
            (
                str(proposal),
                _text(body, "threat_list"),
                _text(body, "category"),
                ThreatCategoryProposalState.PENDING.value,
                _text(body, "proposed_by"),
                _text(body, "species"),
            ),
        )


def _text(body: Mapping[str, object], name: str) -> str:
    return str(body[name])


def _groups_by_rank(body: Mapping[str, object]) -> dict[str, object]:
    # A species record written before the groups of every rank entered its body has no such key.
    groups = body.get("taxonomic_groups")
    return groups if isinstance(groups, dict) else {}


class ObservationFieldHandler:
    """Derives a field's rows from the records of its versions (UC-43 Create, E1.1).

    A version that changes who may read the field counts only when its author was a coordinator
    when it arrived, or had been one when a coordinator's decision counts it (UC-43 V5, V7, CE-7,
    QA-5, D-190). The arrival check refuses such a version first, and this handler is a second
    guard.
    """

    def __init__(self, own: OwnFile, coordinators: CoordinatorsInForce | None = None) -> None:
        """Keep the module's own file and the reader of the coordinators.

        Args:
            own: The module's own file, which the subscriber's transaction has open.
            coordinators: Tells whether a restriction's author was a coordinator at its arrival.
                None says that no reader is wired, and then no change of readers counts, since
                nothing shows its author's right.
        """
        self._connection = own.connection
        self._rows = FieldRows(own.connection)
        self._coordinators = coordinators

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version, judge its arrival, and rebuild the fields it touches.

        A creation that arrives counts unless another field took its name, or its place as the
        individual field, first. A creation that only waits counts, since its author sees her own
        act at once (D-577).

        Args:
            record: The version's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = record.body
        field = _uuid(body, "field")
        if record.verdict is Verdict.NOT_COUNTED or self._is_unsigned_restriction(record, arrival):
            # A version that nobody may write keeps no row, as a record that the arrival check
            # refuses, so it never blocks the version of a coordinator that replaces the same one.
            self._rows.forget_version(record.identifier)
        else:
            # No command creates a field twice, but a forged record may. The creation that arrived
            # first counts, since an expert could otherwise open a restricted field with a version
            # that replaces the second one (UC-43 E10, V7).
            lost = arrival is not None and (
                self._rows.is_overtaken(record, field)
                or (
                    self._rows.is_taken(
                        field, wording_from_json(body["name"]), FieldKind(str(body["kind"]))
                    )
                    if _is_creation(record)
                    else self._rows.is_beaten_by_answer(record, field)
                )
            )
            self._rows.keep_version(record, arrival, field, counts=not lost)
        touched = {field}
        if _is_creation(record):
            # A creation that waits counts for its author, who sees her own act at once (D-577).
            # The bus hands it again after each arrival, so every creation that waits is judged
            # again against what arrived, and a rival that arrived first takes its name (UC-43
            # E1.1, D-370).
            touched.update(self._rows.judge_waiting_creations())
        for each in sorted(touched, key=str):
            self._rows.show_field(each)
        # A retirement, a deletion or a change of dependencies takes effect for the open batches
        # when its record arrives, and only the versions that arrived count, so a waiting record
        # changes no batch (D-370). Every open batch reads its fields again, since a field that
        # it neither recorded nor asks can still change what a recorded field leads to, and each
        # batch whose rows changed judges its sequences again. The batches ask the same fields and
        # free the same sequences whichever record came first, and a second handing changes
        # nothing (C52 of D-1079).
        for batch in AskedFieldRows(self._connection, self._rows.history).follow_open_batches():
            CompleteSequences(self._connection).judge_batch(batch, arrival)
            if arrival is not None:
                # A sequence with a field that the batch asks no more may have nothing left to
                # answer, and only then does the random check draw it (D-269, D-1085).
                ReviewQueue(self._connection).draw_sequences_in(batch, arrival)

    def _is_unsigned_restriction(self, record: Record, arrival: ArrivalKey | None) -> bool:
        # A version that gives other readers than the version it replaces restricts, changes or
        # lifts a restriction, and only a coordinator may. A deletion names no readers, so it
        # changes none. The version it replaces is none for the first change of a field PACHA gave,
        # and that field starts open to every member (UC-43 V5). A version that waits shows on its
        # author's computer, where the arrival will judge it (D-577). A version may also arrive
        # before the one it replaces (UC-10 E11). This file then holds nothing to compare it with,
        # and the arrival check, which reads both, has compared their readers.
        if arrival is None:
            return False
        before = FieldReaders.EVERY_MEMBER.value
        if record.superseded_record is not None:
            found = self._connection.execute(
                "SELECT json_extract(body, '$.readers') FROM field_version WHERE id = ?",
                (str(record.superseded_record),),
            ).fetchone()
            if found is None:
                return False
            before = before if found[0] is None else str(found[0])
        if str(record.body.get("readers", before)) == before:
            return False
        return self._coordinators is None or not self._coordinators.made(record, arrival)


class FieldValueHandler:
    """Derives a value's row from the records of its versions (UC-43 Create, Update).

    A species that a merge or a split made takes its categories and its sensitive mark here, from
    those that it replaced (UC-43 V3.2, D-946). A record of a species in a form that PACHA never
    writes keeps no row (``has_species_form``).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = FieldRows(own.connection)

    @property
    def reaction(self) -> str:
        """The name of the rows that the handler derives, with the two rules on species.

        A file whose settings came from their own records, or that kept a species in another form,
        replays once (C52 of D-1079).
        """
        kind = type(self)
        rules = f"{show_new_species_settings.__qualname__} and {has_species_form.__qualname__}"
        return f"{kind.__module__}.{kind.__qualname__} with {rules}, by lineage"

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version and rebuild its field's rows, which show the value.

        Args:
            record: The version's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = record.body
        value = _uuid(body, "value")
        field = _uuid(body, "field")
        if record.verdict is Verdict.NOT_COUNTED or (
            self._rows.holds_species(field) and not has_species_form(record)
        ):
            self._rows.forget_version(record.identifier)
        elif _is_creation(record):
            # A creation that waits counts for its author, who sees her own act at once
            # (D-577). Each handing judges it again against what arrived, so a rival that
            # arrived first takes its name (UC-43 E1.1, D-370). A waiting creation also reads
            # her own deletions and renames that wait, so a name that her reads show free is
            # free for it too (D-1091).
            scientific = body.get("scientific_name")
            lost = self._rows.is_value_taken(
                field,
                value,
                wording_from_json(body["name"]),
                None if scientific is None else str(scientific),
                waiting=arrival is None,
            )
            self._rows.keep_version(record, arrival, value, counts=not lost)
        else:
            lost = arrival is not None and (
                self._rows.is_overtaken(record, value)
                or self._rows.is_beaten_by_answer(record, value)
            )
            if self._rows.keep_version(record, arrival, value, counts=not lost):
                # The records of one act reach this handler in any order, so a creation
                # handed before the deletion or the rename of its own act met the name still
                # held. All the records of one file share one arrival, and D-370 judges a
                # record against the state at that arrival, so this version frees its names
                # for the creations that share its arrival, whichever record came first
                # (UC-43 Update step 4, D-1091).
                self._rows.count_creations_with_freed_names(field, arrival)
        self._rows.show_field(field)


class SettingHandler:
    """Derives the setting that a field's own record gives it beside the consensus rule.

    The setting is a number field's range or a restricted field's agreeing answers (UC-43 Create,
    V5). A number field takes only the first one that the author of its first version signed, and
    only while no version of the consensus rule gave the field a setting earlier, since a later
    setting belongs to such a version (D-932). The record of a new species' setting stays in the
    history and gives no row, since each computer works that setting out
    (``pacha.annotation.species_settings``).
    """

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = FieldRows(own.connection)

    @property
    def reaction(self) -> str:
        """The name of the rows that the handler derives, with the rule on a number field.

        A file that took every setting of a number field replays once (C52 of D-1079).
        """
        kind = type(self)
        return (
            f"{kind.__module__}.{kind.__qualname__} by the first setting of its field's author,"
            " before any version of the rule gives one"
        )

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the setting and rebuild its field's rows, which show the setting that counts.

        The field's rows decide which setting counts, so the record of a new species' setting
        changes none of them.

        Args:
            record: The setting's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            self._rows.keep_version(record, arrival, record.identifier, counts=True)
        self._rows.show_field(_uuid(record.body, "field"))


FIELD_TABLES: Final = (
    "field_version",
    "number_field_setting",
    "species",
    "species_taxonomic_group",
    "taxonomic_group",
    "threat_category_proposal",
)
"""The tables that only the handlers of records write, every row of each; a version of the rule
takes in proposals too. The field and value tables that the founding also writes keep their place
in the subscriber's own list."""
