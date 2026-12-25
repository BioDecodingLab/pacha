"""Since when a sensitive species protects each station, derived from records alone (D-949).

A naming gives a sequence a species in one of three ways:

- An answer names the species.
- A guess of the species program carries the species as its value.
- A mapping gives the species to the model's category of a guess, before or after the guess
  (UC-28 V4.2).

A species is marked while the version of the consensus rule in force lists it as sensitive. A
species that a split or a merge puts in the place of a marked one is marked too, until the next
version. The records of a split can arrive in several files and in any order, those of an earlier
split after those of a later one included (UC-10 E11), so the last of them to arrive gives the mark.
The module's file keeps the namings, the marks, the mappings and the versions of species, and two
moments follow from them:

- A naming holds from the time of its answer or guess. A naming that a mapping gives holds from the
  later of the guess and the mapping, until a later mapping of the model arrives. A naming
  protects from the moment it holds, or from the start of the mark when the mark comes later. A mark
  that ended before the naming holds, or started after it stopped holding, protects nothing.
- A station counts as protected from the first moment at which a medium that carries such a naming
  stands there. It stays protected, since no record takes a naming or a past mark away.

For example, version 8 marks the paca on 3 March, and version 9 takes the mark away on 20 March. An
answer of 1 March protects CAM06 from 3 March, an answer of 5 March protects CAM25 from that day,
and an answer of 25 March at CAM30 protects nothing. A mapping of 10 March that gives the paca to
a category guessed on 2 March protects the station of that guess from 10 March. When the paca is
marked only after a later mapping dropped it from the category, that guess protects nothing.

An answer, a guess or a mapping counts at once on the computer that made it. A version of the rule,
a merge and a split count from their arrival, as Annotation counts them (D-698, D-370). The
reactions call this module inside the subscriber's transaction (pacha.field_register.reactions).
"""

import json
import sqlite3
import typing
import uuid
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from typing import Final

import peewee

from pacha.field_register.tables import (
    DeploymentRow,
    KnownSpeciesRow,
    MediumPlacementRow,
    RuleVersionRow,
    SensitiveSightingRow,
    SpeciesGuessRow,
    SpeciesMarkRow,
    SpeciesNamingRow,
    SpeciesVersionRow,
    StationRow,
)
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ModelId,
    ObservationFieldId,
    RecordId,
    RuleVersionNumber,
    SequenceId,
    SpeciesId,
)

type _Connects = Callable[[], sqlite3.Connection]

FOUNDING_VERSION: Final = RuleVersionNumber(1)
"""The version that the founding record gives. It has no record of its own and marks no species."""

# Every species whose namings also name one of the given ones: the given species themselves, and
# each species that a merge, or a chain of merges, turned into one of them (UC-43 V3.2).
_LEADING_TO: Final = """
WITH RECURSIVE leading(species) AS (
  SELECT value FROM json_each(?)
  UNION
  SELECT earlier.species
  FROM leading JOIN species_version AS earlier ON earlier.merged_into = leading.species
)
SELECT species FROM leading ORDER BY species
"""

# From when each naming of the given species protects. «named» lists what a naming of a species
# names: the species, and the one into which each merge turned it, from the merge's arrival. A
# period of a mark counts only when it still lasts at the moment that the naming, the merge and the
# mark together give, so a mark that ended before the naming gives none.
_DERIVE_NAMINGS: Final = """
WITH RECURSIVE named(given, species, since) AS (
  SELECT value, value, '' FROM json_each(:species)
  UNION
  SELECT named.given, later.merged_into, MAX(named.since, later.arrived_at)
  FROM named JOIN species_version AS later ON later.species = named.species
  WHERE later.merged_into IS NOT NULL
)
UPDATE species_naming SET protects_from = (
  SELECT MIN(MAX(species_naming.held_from, named.since, mark.starts))
  FROM named JOIN species_mark AS mark ON mark.species = named.species
  WHERE named.given = species_naming.species
    AND (mark.ends IS NULL
         OR mark.ends > MAX(species_naming.held_from, named.since, mark.starts))
    AND (species_naming.held_until IS NULL
         OR species_naming.held_until > MAX(species_naming.held_from, named.since, mark.starts))
)
WHERE species IN (SELECT value FROM json_each(:species))
"""
_OF_SEQUENCE: Final = " AND sequence = :sequence"
_NO_MAPPING: Final = ""
"""The mapping of a naming that an answer gives, or a guess by its value."""

# The first moment from which each station holds a naming that protects. The naming's time decides
# which media carry it: each medium in the sequence then, and each one placed there later, which
# carries it from that placement on. The moment from which the naming protects decides where they
# count: the deployment in which a medium stands then, and each one that it moves to later. A
# medium that moved between the two moments therefore leaves its first station unprotected, and so
# does one that joined the sequence after both (rows FR9-6 and FR9-13 of
# docs/design/field-register.md). A null station asks for every station.
_DERIVE_STATIONS: Final = """
WITH naming(sequence, named_at, protects_from) AS (
  SELECT sequence, since, since FROM sensitive_sighting
  UNION ALL
  SELECT sequence, named_at, protects_from FROM species_naming WHERE protects_from IS NOT NULL
),
first(station, since) AS MATERIALIZED (
  SELECT deployment.station, MIN(MAX(naming.protects_from, stay.since))
  FROM naming
  JOIN medium_placement AS member ON member.sequence = naming.sequence
  JOIN medium_placement AS stay
    ON stay.medium = member.medium
   AND (stay.since, stay.record) >= (member.since, member.record)
  JOIN deployment ON deployment.id = stay.deployment
  WHERE (:station IS NULL OR deployment.station = :station)
    AND NOT EXISTS (
      SELECT 1 FROM medium_placement AS later
      WHERE later.medium = member.medium AND later.since <= naming.named_at
        AND (later.since, later.record) > (member.since, member.record)
    )
    AND NOT EXISTS (
      SELECT 1 FROM medium_placement AS later
      WHERE later.medium = stay.medium AND later.since <= naming.protects_from
        AND (later.since, later.record) > (stay.since, stay.record)
    )
  GROUP BY deployment.station
)
UPDATE station
SET protected_since = (SELECT first.since FROM first WHERE first.station = station.id)
WHERE :station IS NULL OR station.id = :station
"""

_CARRIES_A_NAMING: Final = """
SELECT EXISTS (
  SELECT 1 FROM medium_placement AS stay
  WHERE stay.medium = ?
    AND (stay.sequence IN (SELECT sequence FROM sensitive_sighting)
         OR EXISTS (SELECT 1 FROM species_naming AS naming
                    WHERE naming.sequence = stay.sequence AND naming.protects_from IS NOT NULL))
)
"""


# The namings that the mappings give the guesses: a guess of a category names each species that a
# Model record gave the category, from the later of the two (UC-28 V4.2). The naming of one record
# holds until a later record of the model arrives. That record carries the whole mapping, so it
# names the species again when it still gives it. A value that is no species of the list names
# nothing. The statement gives back each naming that it writes or changes.
#
# Every Model record maps every category of its model (UC-28 E1, E5), so the search for that later
# record reads the rows of the same category alone. The index on model and category serves the
# search. Its cost therefore grows with the records of the model and not with its categories,
# of which a species classifier has thousands.
_NAME_BY_MAPPINGS: Final = """
INSERT INTO species_naming
  (species, sequence, mapping, named_at, held_from, held_until, protects_from)
SELECT mapping.value, guess.sequence, mapping.record || ' ' || mapping.category, guess.since,
  MAX(guess.since, mapping.since),
  (SELECT MIN(later.arrived_at) FROM model_mapping AS later
   WHERE later.model = mapping.model AND later.category = mapping.category
     AND (later.since, later.record) > (mapping.since, mapping.record)),
  NULL
FROM model_mapping AS mapping
JOIN known_species ON known_species.species = mapping.value
JOIN species_guess AS guess
  ON guess.model = mapping.model AND guess.category = mapping.category
WHERE {chosen}
ON CONFLICT (species, sequence, mapping) DO UPDATE SET
  named_at = excluded.named_at, held_from = excluded.held_from, held_until = excluded.held_until
  WHERE (named_at, held_from, held_until)
    IS NOT (excluded.named_at, excluded.held_from, excluded.held_until)
RETURNING species
"""
_OF_GUESS: Final = (
    "guess.model = :model AND guess.category = :category AND guess.sequence = :sequence"
)
_OF_MODEL: Final = "mapping.model = :model"
_OF_SPECIES: Final = "mapping.value = :species"

# The marks that a record gives when it arrives as a part of a split or a merge. «reached» holds
# the given species and each one that replaced it, along a chain of splits. A reached species is
# marked when any species that it replaces is marked, and it passes the mark on to what replaced
# it in turn. A second mark of one species changes nothing, since the earlier start decides. The
# statement gives back each species that it marks. UNION drops the repeated rows, so it ends on a
# loop of replacements too, which only a changed copy of PACHA writes. Such a copy can also make one
# record mark a species twice, when the species' own record names the species as its replacement.
# The statement leaves out the second mark, because a failure here would keep every computer from
# handling the records behind that one (D-370).
_MARK_REPLACING: Final = """
WITH RECURSIVE replacement(old, new) AS (
  SELECT version.species, named.value
  FROM species_version AS version, json_each(version.replaced_by) AS named
),
reached(species) AS (
  SELECT value FROM json_each(:species)
  UNION
  SELECT replacement.new FROM reached JOIN replacement ON replacement.old = reached.species
),
marked(species) AS (
  SELECT reached.species
  FROM reached JOIN replacement ON replacement.new = reached.species
  JOIN species_mark AS mark ON mark.species = replacement.old AND mark.ends IS NULL
  UNION
  SELECT replacement.new FROM marked JOIN replacement ON replacement.old = marked.species
)
INSERT OR IGNORE INTO species_mark (record, species, starts, ends)
SELECT :record, species, :arrived_at, NULL FROM marked
RETURNING species
"""

_KEEP_MAPPING: Final = """
INSERT INTO model_mapping (record, model, category, value, since, arrived_at)
VALUES (?, ?, ?, ?, ?, ?)
ON CONFLICT (record, category) DO UPDATE SET arrived_at = COALESCE(arrived_at, excluded.arrived_at)
"""


def refresh_station_protection(database: peewee.Database, station: str | None) -> None:
    """Derive again since when a station counts as protected (D-949).

    A medium that moves to another station carries its naming there from the moment of the move
    (UC-14 V3.2). The station that the medium left stays protected, since no placement or naming is
    ever removed. A correction of a deployment's station differs: it says the deployment never stood
    at the station it named before (Q2 of update_deployment). That station then keeps only the
    namings of its other deployments, and the corrected station holds the deployment's namings from
    their own moments.

    Args:
        database: The module's own file, inside the subscriber's transaction.
        station: The station's identifier, as its row keeps it, or None for every station.
    """
    connection_of(database).execute(_DERIVE_STATIONS, {"station": station})


def carries_a_naming(database: peewee.Database, medium: str) -> bool:
    """Tell whether a medium ever sat in a sequence that a sensitive species was named in.

    Only such a medium can change a station's protection. An import places up to 390,000 media,
    and nearly all of them carry no naming, so this question spares it one derivation each.

    Args:
        database: The module's own file, inside the subscriber's transaction.
        medium: The medium's identifier, as its placements keep it.

    Returns:
        True when a naming that protects, or a guess marked as sensitive, names such a sequence.
    """
    (carries,) = connection_of(database).execute(_CARRIES_A_NAMING, (medium,)).fetchone()
    return bool(carries)


@dataclass(frozen=True, slots=True)
class SpeciesVersion:
    """An arrived version of a species, with the keys that decide what its namings protect.

    Attributes:
        record: The version's record.
        species: The species that it changes.
        field: The field that it names, or None when its record names none.
        supersedes: The record of the version that it replaces, or None when it replaces none.
        replaced_by: Every species that replaced it so far, those of earlier versions included.
        arrived_at: When it arrived, as the columns keep it.
    """

    record: RecordId
    species: SpeciesId
    field: ObservationFieldId | None
    supersedes: RecordId | None
    replaced_by: Collection[SpeciesId]
    arrived_at: str


class ProtectionRows:
    """Keeps the facts that protect stations, and derives the protection again from them.

    Each method keeps one record's facts, and keeps nothing the second time. The namings that
    mappings give and the derived columns, ``species_naming.protects_from`` and
    ``station.protected_since``, follow from the kept rows alone. A replay in arrival order
    therefore ends in the same rows (S2 of D-1061, C52 of D-1079).
    """

    def __init__(self, database: peewee.Database) -> None:
        """Keep the module's own file.

        Args:
            database: The module's own file, which the subscriber's transaction has open.
        """
        self._database = database

    def keep_species(
        self, species: SpeciesId, field: ObservationFieldId, arrived_at: str | None
    ) -> None:
        """Keep a species of the organisation's list, which answers and mappings may name.

        A mapping may give the species before the species arrives, so the guesses that such a
        mapping reaches are named now. The own record of a new species can also be the last one of
        its split to arrive, and then it gives the mark of what the species replaces.

        Args:
            species: The species.
            field: The species field.
            arrived_at: When the species' own record arrived, as the columns keep it, or None while
                it waits and for any other record of the species.
        """
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        KnownSpeciesRow.insert(
            species=str(species), field=str(field), arrived_at=None
        ).on_conflict_ignore().execute()
        self._name_by_mappings(_OF_SPECIES, {"species": str(species)})
        if arrived_at is None:
            return
        # The arrival counts once, since a second handing meets later versions of the rule, which
        # may have left the species out (C52 of D-1079).
        arrives = KnownSpeciesRow.update(arrived_at=arrived_at).where(
            (KnownSpeciesRow.species == str(species)) & KnownSpeciesRow.arrived_at.is_null()
        )
        if arrives.execute():
            self._derive_again(self._mark_replacing(RecordId(species), {str(species)}, arrived_at))

    def keep_namings(
        self,
        sequence: SequenceId,
        field: ObservationFieldId | None,
        values: Iterable[FieldValueId],
        named_at: str,
    ) -> None:
        """Keep the species that an answer or a guess gives a sequence, and what they protect.

        A value of the species field counts before the species' own record arrives, since an answer
        can reach this computer before the split that made its species (UC-10 E11). Any other value
        is dropped here, because it may belong to a restricted field, whose values stay with its
        readers (D-360, D-955). The earliest naming of a species in a sequence decides, since an
        earlier one never protects less than a later one.

        Args:
            sequence: The sequence.
            field: The field that the answer or the guess names, or None when its record names none.
            values: The values that the answer or the guess gives.
            named_at: The record's trusted time, as the columns keep it.
        """
        species = [str(value) for value in values if self._is_species(value, field)]
        named_before = SpeciesNamingRow.select().where(
            (SpeciesNamingRow.sequence == str(sequence))
            & SpeciesNamingRow.species.in_(species)
            & (SpeciesNamingRow.mapping == _NO_MAPPING)
            & (SpeciesNamingRow.named_at <= named_at)
        )
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        earlier = {row.species for row in named_before}
        new = [each for each in species if each not in earlier]
        for each in new:
            # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
            SpeciesNamingRow.insert(
                species=each,
                sequence=str(sequence),
                mapping=_NO_MAPPING,
                named_at=named_at,
                held_from=named_at,
                held_until=None,
                protects_from=None,
            ).on_conflict(
                conflict_target=[
                    SpeciesNamingRow.species,
                    SpeciesNamingRow.sequence,
                    SpeciesNamingRow.mapping,
                ],
                update={SpeciesNamingRow.named_at: named_at, SpeciesNamingRow.held_from: named_at},
            ).execute()
        self._protect_new_namings(sequence, new)

    def keep_guess(
        self, model: ModelId, category: str, sequence: SequenceId, guessed_at: str
    ) -> None:
        """Keep a guess by its model's category, which a mapping may name before or after it.

        Each species that a mapping gave the category names the guess's sequence (UC-28 V4.2,
        D-949). The earliest guess of a category in a sequence decides, since it never protects
        less than a later one.

        Args:
            model: The model that guessed.
            category: The category, as the model names it.
            sequence: The sequence.
            guessed_at: The record's trusted time, as the columns keep it.
        """
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        SpeciesGuessRow.insert(
            model=str(model), category=category, sequence=str(sequence), since=guessed_at
        ).on_conflict(
            conflict_target=[
                SpeciesGuessRow.model,
                SpeciesGuessRow.category,
                SpeciesGuessRow.sequence,
            ],
            update={
                SpeciesGuessRow.since: peewee.fn.MIN(SpeciesGuessRow.since, peewee.EXCLUDED.since)
            },
        ).execute()
        of_guess = {"model": str(model), "category": category, "sequence": str(sequence)}
        named = self._execute(_NAME_BY_MAPPINGS.format(chosen=_OF_GUESS), of_guess).fetchall()
        self._protect_new_namings(sequence, sorted({species for (species,) in named}))

    def keep_mapping(
        self,
        record: RecordId,
        model: ModelId,
        mapping: Mapping[str, FieldValueId],
        *,
        since: str,
        arrived_at: str | None,
    ) -> None:
        """Keep the values that a Model record gives a model's categories, and what they name.

        The record names the guesses of each category, earlier ones included, and ends from its
        arrival the namings of the model's earlier records. A protection that one of those namings
        gave stays, since it started before (D-949).

        Args:
            record: The Model record.
            model: The model.
            mapping: The value that each category maps to, as the record gives them all.
            since: The record's trusted time, as the columns keep it.
            arrived_at: When the record arrived, as the columns keep it, or None while it waits.
        """
        connection_of(self._database).executemany(
            _KEEP_MAPPING,
            [
                (str(record), str(model), category, str(value), since, arrived_at)
                for category, value in mapping.items()
            ],
        )
        self._name_by_mappings(_OF_MODEL, {"model": str(model)})

    def keep_marked_guess(self, sequence: SequenceId, since: str) -> None:
        """Keep a guess that its writer marks as naming a sensitive species.

        Such a guess protects from its own time, whatever species the rule marks.

        Args:
            sequence: The sequence.
            since: The record's trusted time, as the columns keep it.
        """
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        SensitiveSightingRow.insert(sequence=str(sequence), since=since).on_conflict(
            conflict_target=[SensitiveSightingRow.sequence],
            update={
                SensitiveSightingRow.since: peewee.fn.MIN(
                    SensitiveSightingRow.since, peewee.EXCLUDED.since
                )
            },
        ).execute()
        self._protect_stations_of(sequence, since)

    def put_in_force(
        self,
        version: RecordId,
        replaces: RuleVersionNumber,
        sensitive: Collection[SpeciesId],
        arrived_at: str,
    ) -> None:
        """Let an arrived version of the rule mark its sensitive species, when it counts.

        The version counts when the version that it replaces still rules. It then ends every mark
        that lasts, so a species that it leaves out loses its mark (D-698, D-1095). A change that
        lost to an earlier one, and a second handing, find another version in force and keep
        nothing.

        Args:
            version: The version's record.
            replaces: The number of the version that it replaces.
            sensitive: The species that it lists as sensitive.
            arrived_at: When it arrived, as the columns keep it.
        """
        ruling = self._ruling()
        in_force = FOUNDING_VERSION if ruling is None else ruling.replaces + 1
        if replaces != in_force:
            return
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        RuleVersionRow.insert(
            record=str(version), replaces=replaces, arrived_at=arrived_at
        ).execute()
        lasting = SpeciesMarkRow.ends.is_null()
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        ended = {row.species for row in SpeciesMarkRow.select().where(lasting)}
        SpeciesMarkRow.update(ends=arrived_at).where(lasting).execute()
        marked = {str(each) for each in sensitive}
        for species in sorted(marked):
            self._mark(version, species, arrived_at)
        self._derive_again(ended | marked)

    def keep_version(self, version: SpeciesVersion) -> None:
        """Keep an arrived version of a species, which may merge the species into another.

        The register keeps every version, since one can arrive before the version that it replaces
        or before the species' own record (UC-10 E11). ``_count_merges`` tells which of them count.

        A replacement of a species that is marked takes the mark at once, whichever version
        counts, since a rival that loses still leaves its new species in the list. An expert signs
        the act, so the stations cannot depend on the setting that her computer sends beside it
        (D-949, D-1114). The next version of the rule decides for the new species as for any other,
        and a later version of the old species that repeats the replacement marks nothing.

        Args:
            version: The version. One of a value that is no species is left out, and so is one that
                replaces no version, since only a species' first record replaces none.
        """
        if version.supersedes is None or not self._is_species(version.species, version.field):
            return
        kept = self._versions_of(version.species)
        if any(each.record == str(version.record) for each in kept):
            return
        named = {str(each) for each in version.replaced_by}
        added = named.difference(*(json.loads(each.replaced_by) for each in kept))
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        SpeciesVersionRow.insert(
            record=str(version.record),
            species=str(version.species),
            supersedes=str(version.supersedes),
            replaced_by=to_column(sorted(named)),
            merged_into=None,
            arrived_at=version.arrived_at,
        ).execute()
        marked = self._mark_replacing(version.record, added, version.arrived_at)
        self._derive_again(marked | self._count_merges(version.species))

    def _is_species(self, value: uuid.UUID, field: ObservationFieldId | None) -> bool:
        """Tell whether a value is a species, by its own record or by the field that holds it.

        An organisation has one species field. The register learns it from the first Species record,
        which every split brings beside its other records.
        """
        return bool(
            KnownSpeciesRow.select()
            .where((KnownSpeciesRow.species == str(value)) | (KnownSpeciesRow.field == str(field)))
            .exists()
        )

    def _versions_of(self, species: SpeciesId) -> list[SpeciesVersionRow]:
        """Give the versions kept of a species, in the order of their arrivals."""
        return list(
            SpeciesVersionRow.select()
            .where(SpeciesVersionRow.species == str(species))
            .order_by(SpeciesVersionRow.arrived_at, SpeciesVersionRow.record)
        )

    def _count_merges(self, species: SpeciesId) -> set[str]:
        """Note each version of a species that counts as a merge, and give what they merge into.

        The first version to arrive over the same earlier one counts, and a version over one that
        does not count is not counted either, as pacha.annotation.versions states (D-370). A version
        that adds one replacement is a merge, so each naming of the species also names the
        replacement. One that adds several is a split, whose answers name none of the new species
        (UC-43 V3).

        Args:
            species: The species, whose version arrived.

        Returns:
            The species of each merge that counts only since this arrival.
        """
        first_over: dict[str, SpeciesVersionRow] = {}
        for each in self._versions_of(species):
            first_over.setdefault(each.supersedes, each)
        merged = set()
        # The chain starts at the species' own record, whose identifier is the species'.
        replaced, before = str(species), set[str]()
        while (version := first_over.pop(replaced, None)) is not None:
            named = set(json.loads(version.replaced_by))
            added = named - before
            if len(added) == 1 and version.merged_into is None:
                (version.merged_into,) = added
                version.save()
                merged |= added
            replaced, before = version.record, named
        return merged

    def _mark_replacing(
        self, record: RecordId, species: Collection[str], arrived_at: str
    ) -> set[str]:
        """Mark the given species, and what replaced them, where they replace a marked one.

        Args:
            record: The record whose arrival gives the marks.
            species: The species whose split or merge the record belongs to.
            arrived_at: When it arrived, as the columns keep it.

        Returns:
            The species that it marks.
        """
        if not species:
            return set()
        marked = self._execute(
            _MARK_REPLACING,
            {
                "record": str(record),
                "species": json.dumps(sorted(species)),
                "arrived_at": arrived_at,
            },
        )
        return {each for (each,) in marked.fetchall()}

    def _protect_new_namings(self, sequence: SequenceId, species: list[str]) -> None:
        """Derive what the new namings of a sequence protect.

        Args:
            sequence: The sequence.
            species: The species of the new namings.
        """
        if not species:
            return
        self._execute(
            _DERIVE_NAMINGS + _OF_SEQUENCE,
            {"species": json.dumps(species), "sequence": str(sequence)},
        )
        protecting = SpeciesNamingRow.select(peewee.fn.MIN(SpeciesNamingRow.protects_from)).where(
            (SpeciesNamingRow.sequence == str(sequence)) & SpeciesNamingRow.species.in_(species)
        )
        since = protecting.scalar()
        if since is not None:
            self._protect_stations_of(sequence, str(since))

    def _name_by_mappings(self, chosen: str, of: dict[str, str]) -> None:
        """Write the namings that the chosen mappings give, then derive what they protect.

        Args:
            chosen: The condition that picks the mappings, of a model or of a species.
            of: The values that the condition reads.
        """
        written = self._execute(_NAME_BY_MAPPINGS.format(chosen=chosen), of).fetchall()
        if written:
            self._derive_again({species for (species,) in written})

    def _ruling(self) -> RuleVersionRow | None:
        """Give the version in force, or None while version 1 rules."""
        latest = RuleVersionRow.select().order_by(RuleVersionRow.replaces.desc()).first()
        return typing.cast("RuleVersionRow | None", latest)

    def _mark(self, record: RecordId, species: str, starts: str) -> None:
        """Open a mark that lasts until the next version of the rule arrives."""
        # pylint: disable-next=no-value-for-parameter  # Peewee's database_required fills it.
        SpeciesMarkRow.insert(
            record=str(record), species=species, starts=starts, ends=None
        ).on_conflict_ignore().execute()

    def _derive_again(self, species: Collection[str]) -> None:
        """Derive again what every naming of the species protects, then every station.

        A version, a split and a merge are rare acts of a coordinator or an expert, and one of them
        can touch every station, so one pass over all of them costs less than one pass for each.
        """
        if not species:
            return
        rows = self._execute(_LEADING_TO, (json.dumps(sorted(species)),)).fetchall()
        self._execute(_DERIVE_NAMINGS, {"species": json.dumps([each for (each,) in rows])})
        refresh_station_protection(self._database, None)

    def _protect_stations_of(self, sequence: SequenceId, since: str) -> None:
        """Derive again the stations that a naming of a sequence can protect earlier than now.

        A new naming only adds protection, and never before its own moment. A station protected
        already at that moment therefore keeps its row, which spares a season of answers about one
        species one derivation each.
        """
        member = MediumPlacementRow.alias()
        members = member.select(member.medium).where(member.sequence == str(sequence))
        stays = MediumPlacementRow.select(MediumPlacementRow.deployment).where(
            MediumPlacementRow.medium.in_(members)
        )
        deployments = DeploymentRow.select(DeploymentRow.station).where(DeploymentRow.id.in_(stays))
        later = StationRow.protected_since.is_null() | (StationRow.protected_since > since)
        stations = StationRow.select().where(StationRow.id.in_(deployments) & later)
        # pylint: disable-next=not-an-iterable  # Pylint cannot infer Peewee's query classes.
        for station in sorted(row.id for row in stations):
            refresh_station_protection(self._database, station)

    def _execute(self, statement: str, values: tuple[str, ...] | dict[str, str]) -> sqlite3.Cursor:
        """Run a statement in the subscriber's transaction."""
        return connection_of(self._database).execute(statement, values)


def connection_of(database: peewee.Database) -> sqlite3.Connection:
    """Give the connection of the open transaction, for a statement that Peewee cannot write.

    Args:
        database: The module's own file, inside a transaction.

    Returns:
        The connection, which the transaction commits.
    """
    # Peewee's stubs leave connection() untyped, so the cast names what it returns.
    return typing.cast("_Connects", database.connection)()
