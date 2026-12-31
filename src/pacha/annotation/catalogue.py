"""The handlers that derive the catalogue of individuals from its records (UC-49, D-1056).

An individual, its reference photos and each characteristic of a species' list change only by
records. The handlers keep every version in ``catalogue_version`` and every photo change in
``reference_photo_change``, then derive the rows that the catalogue shows from what they keep:

- The version of an entry that counts follows ``versions.chain_of``: the version whose record
  arrived first wins over a rival that replaces the same version (UC-49 E3.1, D-370).
- A creation counts only when no other individual of the organisation, in any species, took
  its code first (UC-49 E1.1, I-16). A deletion counts only when no sighting and no counting
  answer that arrived named the individual first (UC-49 E2.1). Each is judged once, when its
  record arrives, from the records that arrived before it, so every computer that replays the
  records in arrival order judges alike.
- A photo change counts while the individual's version of its act counts, so the photos of an
  overtaken change leave with it. A photo shows under the individual that keeps the code of its
  owner, which the standing merges decide, so a merge and its undoing move every photo of the
  absorbed individual with no other change (UC-49 V1, V5).
- A merge counts only when no merge that arrived before it, and still stands, absorbed one of its
  two individuals, and neither was deleted first (UC-48 E5, UC-49 E3). A merge stands from its
  record to the version that records its undoing, and the absorbed individual is Merged while
  it stands (D-1015).

Each handler then rebuilds the shown rows of the entry from the kept rows. The rebuilt rows
depend only on what the file keeps, never on the order in which records of one act came, so a
second handing leaves the same rows (C52 of D-1079).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Mapping
from typing import Final

from pacha.annotation.consensus.named_species import NAMES_ANOTHER_SPECIES
from pacha.annotation.domain import RemovalRecord, wording_from_json
from pacha.annotation.merges import individual_kept, individuals_held
from pacha.annotation.versions import CHANGE_ORDER, CatalogueVersion, PhotoChange, chain_of
from pacha.shared_kernel.enumerations import IndividualState
from pacha.shared_kernel.files import OwnFile, to_column
from pacha.shared_kernel.identifiers import CharacteristicId, IndividualId, MergeId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.shared_kernel.values import ArrivalKey

INDIVIDUAL: Final = "Individual"
CHARACTERISTIC: Final = "Characteristic"
REFERENCE_PHOTO: Final = "ReferencePhoto"
MERGE: Final = "Merge"

_KEEP_VERSION: Final = (
    "INSERT OR REPLACE INTO catalogue_version"
    " (id, entity, number, supersedes, body, arrived_stamp, counts, author)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
# An arrived creation that counts and gives another individual the same code, in any species:
# two individuals of one organisation never share a code (I-16).
_CODE_TAKEN: Final = (
    "SELECT 1 FROM catalogue_version WHERE supersedes IS NULL AND counts = 1"
    " AND arrived_stamp IS NOT NULL AND entity != ? AND json_extract(body, '$.code') = ? LIMIT 1"
)
# A sighting of the individual, or an arrived answer that names it and still counts. A track is
# no sighting once the record of the join or give that ended it has arrived (UC-02 V7.4). An
# answer or a removal that still waits in one computer's outbox changes nothing here, so every
# computer judges a deletion alike (UC-49 E2.1, D-1091).
_NAMED: Final = (
    "SELECT EXISTS (SELECT 1"  # noqa: S608  # nosec B608  # The joined parts are module constants.
    " FROM track WHERE individual = ?"
    " AND id NOT IN (SELECT removed FROM removal_record WHERE arrived_at IS NOT NULL))"
    " OR EXISTS (SELECT 1 FROM observation o JOIN answer a ON a.id = o.id"
    " WHERE o.named_individual = ? AND a.counted = 1 AND o.arrived_at IS NOT NULL"
    f" AND NOT {NAMES_ANOTHER_SPECIES})"
)
_Entry = IndividualId | CharacteristicId | MergeId
# A merge that arrived, counts and names one of the two individuals as the one it absorbed: the
# merge it would follow takes that individual first (UC-48 E5, UC-49 E3).
_MERGES_ABSORBING: Final = (
    "SELECT DISTINCT entity FROM catalogue_version WHERE arrived_stamp IS NOT NULL AND counts = 1"
    " AND entity != ? AND json_extract(body, '$.absorbed') IN (?, ?)"
)
# A deletion that arrived and counts, of either individual.
_DELETED_FIRST: Final = (
    "SELECT 1 FROM catalogue_version WHERE arrived_stamp IS NOT NULL AND counts = 1"
    " AND entity IN (?, ?) AND json_extract(body, '$.deleted_at') IS NOT NULL LIMIT 1"
)
# While a merge stands, the individual it absorbed is Merged (D-1015).
_MERGED: Final = "SELECT 1 FROM merge WHERE absorbed = ? AND undone_at IS NULL"
_UPSERT_INDIVIDUAL: Final = (
    "INSERT INTO individual (id, code, description, confirmed, deleted_at, state, last_seen,"
    " sighting_count, species, version, record) VALUES (?, ?, ?, ?, ?, ?, NULL, 0, ?, ?, ?)"
    " ON CONFLICT (id) DO UPDATE SET code = excluded.code, description = excluded.description,"
    " confirmed = excluded.confirmed, deleted_at = excluded.deleted_at, state = excluded.state,"
    " species = excluded.species, version = excluded.version, record = excluded.record"
)


def _json(value: object) -> str:
    # The column keeps a value in the form that to_column writes: sorted keys, no spaces.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _text(body: Mapping[str, object], name: str) -> str:
    return str(body[name])


def _uuid(body: Mapping[str, object], name: str) -> uuid.UUID:
    # A record's body writes each identifier as text; the handler converts it once, here, so
    # the rows below take typed identifiers (C7 of D-1066).
    return uuid.UUID(_text(body, name))


class CatalogueRows:
    """Keeps the versions and photo changes, and rebuilds the rows that the catalogue shows."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection of the subscriber's open transaction.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection

    def keep_version(
        self, record: Record, arrival: ArrivalKey | None, entity: _Entry, *, counts: bool
    ) -> None:
        """Keep one version's row, unless its record arrived and was judged already.

        Args:
            record: The version's record.
            arrival: The record's arrival key, or None while it waits.
            entity: The individual or characteristic that it versions.
            counts: The judgement of its arrival.
        """
        kept = self._connection.execute(
            "SELECT arrived_stamp FROM catalogue_version WHERE id = ?", (str(record.identifier),)
        ).fetchone()
        if kept is not None and kept[0] is not None:
            # An arrival is judged once, against what arrived before it; a second handing
            # meets later arrivals and must not judge it again (C52 of D-1079).
            return
        superseded = record.superseded_record
        self._connection.execute(
            _KEEP_VERSION,
            (
                str(record.identifier),
                str(entity),
                int(str(record.body["version"])),
                None if superseded is None else str(superseded),
                _json(record.body),
                None if arrival is None else to_column(arrival.stamp),
                int(counts),
                str(record.author),
            ),
        )

    def forget_version(self, record: RecordId) -> None:
        """Delete the row of a version whose record does not count.

        Args:
            record: The version's record.
        """
        self._connection.execute("DELETE FROM catalogue_version WHERE id = ?", (str(record),))

    def chain(self, entity: _Entry) -> list[tuple[CatalogueVersion, dict[str, object]]]:
        """Give the versions of an entry that count, oldest first, each with its body.

        Args:
            entity: The individual or characteristic.

        Returns:
            The chain of ``versions.chain_of`` with each version's body.
        """
        rows = self._connection.execute(
            "SELECT id, number, supersedes, arrived_stamp, counts, body FROM catalogue_version"
            " WHERE entity = ?",
            (str(entity),),
        ).fetchall()
        bodies: dict[RecordId, dict[str, object]] = {}
        versions: list[CatalogueVersion] = []
        for record_text, number, supersedes, stamp, counts, body in rows:
            record = RecordId(uuid.UUID(str(record_text)))
            bodies[record] = json.loads(str(body))
            arrival = (
                None if stamp is None else ArrivalKey(dt.datetime.fromisoformat(str(stamp)), record)
            )
            versions.append(
                CatalogueVersion(
                    record,
                    int(number),
                    None if supersedes is None else RecordId(uuid.UUID(str(supersedes))),
                    arrival,
                    counts=bool(counts),
                )
            )
        return [(version, bodies[version.record]) for version in chain_of(versions)]

    def code_taken(self, individual: IndividualId, code: str) -> bool:
        """Tell whether another individual's creation with this code arrived and counts.

        Args:
            individual: The individual whose code is judged.
            code: Its code.

        Returns:
            True when the code belongs to another individual of the organisation, in any
            species (I-16).
        """
        found = self._connection.execute(_CODE_TAKEN, (str(individual), code)).fetchone()
        return found is not None

    def is_absorbed(self, individual: IndividualId) -> bool:
        """Tell whether a standing merge absorbed the individual, which makes it Merged (D-1015).

        Args:
            individual: The individual.

        Returns:
            True while such a merge stands.
        """
        return self._connection.execute(_MERGED, (str(individual),)).fetchone() is not None

    def judge_waiting_creations(self, code: str) -> list[IndividualId]:
        """Hide each waiting creation of a code that another arrived creation took.

        Args:
            code: The code.

        Returns:
            Every individual, of any species, whose creation names this code.
        """
        rows = self._connection.execute(
            "SELECT entity, arrived_stamp FROM catalogue_version WHERE supersedes IS NULL"
            " AND json_extract(body, '$.code') = ?",
            (code,),
        ).fetchall()
        named = sorted({IndividualId(uuid.UUID(str(entity))) for entity, _ in rows}, key=str)
        for entity, stamp in rows:
            if stamp is None:
                individual = IndividualId(uuid.UUID(str(entity)))
                self._connection.execute(
                    "UPDATE catalogue_version SET counts = ? WHERE entity = ?"
                    " AND supersedes IS NULL",
                    (int(not self.code_taken(individual, code)), str(individual)),
                )
        return named

    def is_named(self, individual: IndividualId) -> bool:
        """Tell whether a sighting, or an answer that still counts, names the individual.

        Args:
            individual: The individual.

        Returns:
            True when a track, or a counting answer that arrived, names it (A79, A87, D-286).
        """
        row = self._connection.execute(_NAMED, (str(individual), str(individual))).fetchone()
        return bool(row[0])

    def show_individual(self, individual: IndividualId) -> None:
        """Rebuild the rows of one individual, its characteristics and its photos.

        Args:
            individual: The individual.
        """
        chain = self.chain(individual)
        key = str(individual)
        self._connection.execute(
            "DELETE FROM individual_characteristics WHERE individual = ?", (key,)
        )
        self._connection.execute("DELETE FROM reference_photo WHERE individual = ?", (key,))
        if not chain:
            self._connection.execute("DELETE FROM individual WHERE id = ?", (key,))
            return
        head, body = chain[-1]
        deleted_at = body["deleted_at"]
        state = self._state_of(key, body)
        self._connection.execute(
            _UPSERT_INDIVIDUAL,
            (
                key,
                body["code"],
                body["description"],
                int(body["code"] is not None),
                None if deleted_at is None else str(deleted_at),
                state.value,
                _text(body, "species"),
                head.number,
                str(head.record),
            ),
        )
        characteristics = body["characteristics"]
        if not isinstance(characteristics, list):
            message = f"an individual's record lists its characteristics, not {characteristics!r}"
            raise TypeError(message)
        for characteristic in characteristics:
            self._connection.execute(
                "INSERT INTO individual_characteristics (individual, characteristic) VALUES (?, ?)",
                (key, str(characteristic)),
            )
        self._show_photos(individual)

    def _state_of(self, individual: str, body: Mapping[str, object]) -> IndividualState:
        # An individual that an expert deleted stays Deleted, whatever merged it. One that a
        # standing merge absorbed is Merged, and one with no code yet is only Proposed.
        if body["deleted_at"] is not None:
            return IndividualState.DELETED
        if self._connection.execute(_MERGED, (individual,)).fetchone() is not None:
            return IndividualState.MERGED
        return IndividualState.PROPOSED if body["code"] is None else IndividualState.CONFIRMED

    def show_merge(self, merge: MergeId) -> None:
        """Rebuild the row of one merge from the version that counts.

        Args:
            merge: The merge.
        """
        chain = self.chain(merge)
        if not chain:
            self._connection.execute("DELETE FROM merge WHERE id = ?", (str(merge),))
            return
        _, body = chain[-1]
        undone_at = body["undone_at"]
        self._connection.execute(
            "INSERT OR REPLACE INTO merge (id, merged_at, undone_at, kept, absorbed)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                str(merge),
                _text(body, "merged_at"),
                None if undone_at is None else str(undone_at),
                _text(body, "kept"),
                _text(body, "absorbed"),
            ),
        )

    def merge_refused(self, merge: MergeId, kept: IndividualId, absorbed: IndividualId) -> bool:
        """Tell whether a merge that arrives finds one of its two individuals merged or deleted.

        The question is asked once, when the merge's record arrives, of the records that arrived
        before it, so every computer that replays the records in arrival order answers alike
        (UC-48 E5, UC-49 E3, D-1091). A merge that an arrived version undid takes nothing.

        Args:
            merge: The arriving merge.
            kept: The individual whose code stays.
            absorbed: The individual that joins it.

        Returns:
            True when an earlier merge stands that absorbed either individual, or either was
            deleted first.
        """
        if self._connection.execute(_DELETED_FIRST, (str(kept), str(absorbed))).fetchone():
            return True
        earlier = self._connection.execute(
            _MERGES_ABSORBING, (str(merge), str(kept), str(absorbed))
        ).fetchall()
        for (entity,) in earlier:
            arrived = [
                body
                for version, body in self.chain(MergeId(uuid.UUID(str(entity))))
                if version.arrival is not None
            ]
            if arrived and arrived[-1]["undone_at"] is None:
                return True
        return False

    def _show_photos(self, individual: IndividualId) -> None:
        # The photos of an absorbed individual show under the individual that keeps its code, so
        # an absorbed individual shows none, and the one that keeps a code shows its own photos
        # and those of every individual absorbed into it. The merge's rows decide this, so the
        # photos land where the merges stand whichever order the records arrived in (UC-49 V1, V5).
        if individual_kept(self._connection, individual) != individual:
            return
        # One fixed statement for each act keeps the SQL free of text built at run time. An
        # absorbed individual's acts apply first, so that the change of an expert who marked a
        # moved photo best, in the version of the individual that holds it now, applies after the
        # photo's own act.
        changes: list[tuple[int, int, int, str, str, str, PhotoChange]] = []
        for rank, owner in enumerate(self._held(individual)):
            acts = [version.record for version, _ in self.chain(owner)]
            changes.extend(
                (
                    rank,
                    index,
                    CHANGE_ORDER[PhotoChange(str(change))],
                    str(record),
                    photo,
                    body,
                    PhotoChange(str(change)),
                )
                for index, act in enumerate(acts)
                for record, photo, change, body in self._connection.execute(
                    "SELECT id, photo, change, body FROM reference_photo_change WHERE act = ?",
                    (str(act),),
                )
            )
        shown: dict[str, dict[str, object]] = {}
        for _, _, _, record, photo, body, change in sorted(changes):
            kept = json.loads(str(body))
            if change is PhotoChange.REMOVED:
                shown.pop(str(photo), None)
            elif change is PhotoChange.ADDED or str(photo) in shown:
                # A merge's move is a later version of the photo, so it brings the photo's last
                # record up to date, and a move of a photo that this individual does not hold
                # adds nothing: the merges place a photo with its owner's code.
                shown[str(photo)] = {**kept, "record": record}
        for photo, kept in sorted(shown.items()):
            self._connection.execute(
                # A photo that moved is still a row of the individual that gave it up, until that
                # individual is rebuilt, whichever of the two comes first (UC-49 V1).
                "INSERT OR REPLACE INTO reference_photo (id, flank, best, added_at, medium,"
                " individual, record) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    photo,
                    _text(kept, "flank"),
                    int(bool(kept["best"])),
                    _text(kept, "added_at"),
                    _text(kept, "medium"),
                    str(individual),
                    _text(kept, "record"),
                ),
            )

    def _held(self, individual: IndividualId) -> list[IndividualId]:
        # The individual and each one that a standing merge absorbed into it, the deepest first.
        return individuals_held(individual, self._absorbed_by)

    def _absorbed_by(self, kept: IndividualId) -> list[IndividualId]:
        rows = self._connection.execute(
            "SELECT absorbed FROM merge WHERE kept = ? AND undone_at IS NULL ORDER BY id",
            (str(kept),),
        )
        return [IndividualId(uuid.UUID(str(row[0]))) for row in rows]

    def show_characteristic(self, characteristic: CharacteristicId) -> None:
        """Rebuild the row of one characteristic from the version that counts.

        Args:
            characteristic: The characteristic.
        """
        chain = self.chain(characteristic)
        if not chain:
            self._connection.execute(
                "DELETE FROM characteristic WHERE id = ?", (str(characteristic),)
            )
            return
        head, body = chain[-1]
        self._connection.execute(
            "INSERT OR REPLACE INTO characteristic (id, wording, species, record)"
            " VALUES (?, ?, ?, ?)",
            (
                str(characteristic),
                to_column(wording_from_json(body["wording"])),
                _text(body, "species"),
                str(head.record),
            ),
        )

    def act_owner(self, act: RecordId) -> IndividualId | None:
        """Name the individual whose version an act made, once the file keeps that version.

        Args:
            act: The record of the individual's version.

        Returns:
            The individual, or None while the version's record has not been handled.
        """
        row = self._connection.execute(
            "SELECT entity FROM catalogue_version WHERE id = ?", (str(act),)
        ).fetchone()
        return None if row is None else IndividualId(uuid.UUID(str(row[0])))


class IndividualHandler:
    """Derives an individual's rows from the records of its versions (UC-49)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = CatalogueRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version, judge its arrival, and rebuild the individuals it touches.

        Args:
            record: The version's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = record.body
        individual = IndividualId(_uuid(body, "individual"))
        # I-16 compares only the individuals that hold a code, and Individual.code may be empty.
        code = None if body["code"] is None else str(body["code"])
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            counts = True
            if arrival is not None and record.superseded_record is None:
                counts = code is None or not self._rows.code_taken(individual, code)
            elif arrival is not None and body["deleted_at"] is not None:
                counts = not self._rows.is_named(individual)
            self._rows.keep_version(record, arrival, individual, counts=counts)
        touched = {individual}
        if record.superseded_record is None and code is not None:
            touched.update(self._rows.judge_waiting_creations(code))
        for each in sorted(touched, key=str):
            self._rows.show_individual(each)


class ReferencePhotoHandler:
    """Keeps each change of a reference photo and rebuilds its individual's photos (UC-49)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._connection = own.connection
        self._rows = CatalogueRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the photo's change, then rebuild the photos of its individual.

        Args:
            record: The photo's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        del arrival  # The version of its act decides whether the change counts.
        body = record.body
        if record.verdict is Verdict.NOT_COUNTED:
            self._connection.execute(
                "DELETE FROM reference_photo_change WHERE id = ?", (str(record.identifier),)
            )
        else:
            change = PhotoChange.ADDED if record.superseded_record is None else PhotoChange.BEST
            self._connection.execute(
                "INSERT OR REPLACE INTO reference_photo_change (id, photo, act, change, body)"
                " VALUES (?, ?, ?, ?, ?)",
                (
                    str(record.identifier),
                    _text(body, "photo"),
                    _text(body, "act"),
                    change.value,
                    _json(body),
                ),
            )
        self._rows.show_individual(IndividualId(_uuid(body, "individual")))


def handle_photo_removal(connection: sqlite3.Connection, record: Record) -> None:
    """Keep or drop the removal of a reference photo, then rebuild its individual's photos.

    The removal handler of the module calls this function for a removal that names the act of
    an individual's version, which only a photo's removal does (RemovalRecord.act).

    Args:
        connection: The connection of the subscriber's open transaction.
        record: The removal's record.
    """
    act = RecordId(_uuid(record.body, "act"))
    removal = RemovalRecord(RecordId(_uuid(record.body, "removed")), act=act)
    if record.verdict is Verdict.NOT_COUNTED:
        connection.execute(
            "DELETE FROM reference_photo_change WHERE id = ?", (str(record.identifier),)
        )
    else:
        connection.execute(
            "INSERT OR REPLACE INTO reference_photo_change (id, photo, act, change, body)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                str(record.identifier),
                str(removal.removed),
                str(act),
                PhotoChange.REMOVED.value,
                _json(record.body),
            ),
        )
    rows = CatalogueRows(connection)
    owner = rows.act_owner(act)
    # A removal handled before its act's version waits for that version, whose handler
    # rebuilds the photos with every change of the act.
    if owner is not None:
        rows.show_individual(owner)


class CharacteristicHandler:
    """Derives a characteristic's row from the records of its versions (UC-49 V4)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = CatalogueRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version and rebuild the characteristic's row.

        Args:
            record: The version's record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        characteristic = CharacteristicId(_uuid(record.body, "characteristic"))
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            self._rows.keep_version(record, arrival, characteristic, counts=True)
        self._rows.show_characteristic(characteristic)


class MergeHandler:
    """Derives a merge's row, and the rows of its two individuals, from its versions (UC-49)."""

    def __init__(self, own: OwnFile) -> None:
        """Keep the module's own file, which the subscriber's transaction has open.

        Args:
            own: The module's own file.
        """
        self._rows = CatalogueRows(own.connection)

    def handle(self, record: Record, arrival: ArrivalKey | None) -> None:
        """Keep the version, judge the merge's arrival, and rebuild what the merge touches.

        Args:
            record: The merge's version record; its verdict is None while it waits.
            arrival: The record's arrival key, or None while it waits.
        """
        body = record.body
        merge = MergeId(_uuid(body, "merge"))
        kept, absorbed = IndividualId(_uuid(body, "kept")), IndividualId(_uuid(body, "absorbed"))
        if record.verdict is Verdict.NOT_COUNTED:
            self._rows.forget_version(record.identifier)
        else:
            counts = True
            if arrival is not None and record.superseded_record is None:
                counts = not self._rows.merge_refused(merge, kept, absorbed)
            self._rows.keep_version(record, arrival, merge, counts=counts)
        self._rows.show_merge(merge)
        # The photos of the absorbed individual and the state of both follow the merge's row.
        for each in sorted({kept, absorbed}, key=str):
            self._rows.show_individual(each)


CATALOGUE_TABLES: Final = (
    "merge",
    "catalogue_version",
    "reference_photo_change",
    "individual",
    "individual_characteristics",
    "reference_photo",
    "characteristic",
)
"""The tables whose rows the handlers of this file derive from records, every row of each."""
