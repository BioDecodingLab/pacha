"""How a new individual that people proposed wins its field and enters the catalogue (UC-48 V1).

Each person who finds no match proposes an individual of her own, with no code. The proposals for
one animal say the same thing, that the catalogue lacks this animal, so their votes go to the one
that arrived first. Once the field is Final on it, the rule gives it the next code never used and
the views that its voters picked as first reference photos (I-68, UC-48 V1.2, UC-49 E1).

No record carries the code. The rule derives it at an arrival that every computer handles in the
same order, so every computer gives the same code under the same identifiers (D-694, D-1091).
"""

import datetime as dt
import json
import sqlite3
import uuid
from collections.abc import Collection
from typing import Final

from pacha.annotation.catalogue import CatalogueRows
from pacha.annotation.catalogue_rules import next_code
from pacha.annotation.consensus.rule import CountedAnswer
from pacha.annotation.versions import PhotoChange
from pacha.shared_kernel.files import to_column
from pacha.shared_kernel.identifiers import FieldOfASequenceId, FieldValueId, IndividualId
from pacha.shared_kernel.values import ArrivalKey

_GIVEN: Final = uuid.UUID("5a0f8e0c-6d9b-5c53-9a86-5a3f0b0a1012")
"""The namespace of the identifiers that the rule derives for the catalogue."""

# An answer proposes the individual it names when no code came with that individual's creation and
# no answer on another field named it earlier: only a coded individual can be picked elsewhere.
_PROPOSALS: Final = (
    "SELECT o.named_individual, json_extract(v.body, '$.species') FROM observation o"
    " JOIN catalogue_version v ON v.entity = o.named_individual AND v.supersedes IS NULL"
    " WHERE o.field_of_a_sequence = ? AND o.arrived_at IS NOT NULL"
    " AND json_extract(v.body, '$.code') IS NULL AND NOT EXISTS ("
    " SELECT 1 FROM observation e WHERE e.named_individual = o.named_individual"
    " AND e.field_of_a_sequence <> o.field_of_a_sequence AND e.arrived_at IS NOT NULL"
    " AND (e.arrived_at, e.id) < (o.arrived_at, o.id))"
    " ORDER BY o.arrived_at, o.id"
)
# Only versions that arrived and count hold a code, so the code depends on no waiting record.
_CODES: Final = (
    "SELECT json_extract(body, '$.code') FROM catalogue_version WHERE arrived_stamp IS NOT NULL"
    " AND counts = 1 AND json_extract(body, '$.code') IS NOT NULL"
)
# The values of a list field are no individuals, so a field of another kind gives no row.
_UNCODED: Final = (
    "SELECT DISTINCT v.entity FROM catalogue_version v"
    " WHERE v.entity IN (SELECT value FROM json_each(?)) AND v.arrived_stamp IS NOT NULL"
    " AND json_extract(v.body, '$.species') IS NOT NULL AND NOT EXISTS ("
    "SELECT 1 FROM catalogue_version c WHERE c.entity = v.entity AND c.arrived_stamp IS NOT NULL"
    " AND json_extract(c.body, '$.code') IS NOT NULL) ORDER BY v.entity"
)
_PICKED: Final = (
    "SELECT v.value, f.flank FROM answer a, json_each(a.picked_views) v"
    " JOIN answer_view_flank f ON f.answer = a.id AND f.medium = v.value WHERE a.id = ?"
    " ORDER BY v.value"
)


def pooled_proposals(
    connection: sqlite3.Connection, field: FieldOfASequenceId
) -> dict[FieldValueId, FieldValueId]:
    """Send each proposal of a new individual on a field to the first of its species.

    Args:
        connection: The connection to Annotation's own file.
        field: The individual field.

    Returns:
        The individual that each proposed one votes for, itself for the first to arrive.
    """
    first: dict[str, FieldValueId] = {}
    pooled: dict[FieldValueId, FieldValueId] = {}
    for named, species in connection.execute(_PROPOSALS, (str(field),)):
        option = FieldValueId(uuid.UUID(str(named)))
        pooled[option] = first.setdefault(str(species), option)
    return pooled


class NewIndividuals:
    """Enters in the catalogue each proposed individual on which its field became Final."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Keep the connection to the module's own file, inside the subscriber's transaction.

        Args:
            connection: The connection to Annotation's own file.
        """
        self._connection = connection
        self._catalogue = CatalogueRows(connection)

    def without_a_code(self, final: Collection[FieldValueId]) -> list[IndividualId]:
        """Name the individuals among some final values that the rule still has to give a code.

        Args:
            final: The values that a field of any kind is Final on.

        Returns:
            Each proposed individual whose creation arrived and has no code yet.
        """
        named = json.dumps([str(value) for value in final])
        rows = self._connection.execute(_UNCODED, (named,))
        return [IndividualId(uuid.UUID(str(entity))) for (entity,) in rows.fetchall()]

    def enter(
        self,
        proposed: Collection[IndividualId],
        voters: Collection[CountedAnswer],
        arrival: ArrivalKey,
    ) -> None:
        """Give each individual without a code its code and its first reference photos.

        An individual keeps the code once the rule gave it, even when its field leaves Final
        later, since a code is never given twice (I-16, UC-48 E9).

        Args:
            proposed: The individuals that ``without_a_code`` named.
            voters: The field's current answers.
            arrival: The arrival that made the field Final.
        """
        for individual in proposed:
            chain = [
                (version, body)
                for version, body in self._catalogue.chain(individual)
                if version.arrival is not None
            ]
            head, body = chain[-1]
            given = uuid.uuid5(_GIVEN, f"{individual}|code")
            code = self._next_code(str(body["species"]))
            self._connection.execute(
                "INSERT OR IGNORE INTO catalogue_version"
                " (id, entity, number, supersedes, body, arrived_stamp, counts, author)"
                " SELECT ?, entity, ?, id, ?, ?, 1, author FROM catalogue_version WHERE id = ?",
                (
                    str(given),
                    head.number + 1,
                    json.dumps(
                        {**body, "version": head.number + 1, "code": code, "given_by_rule": True},
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                    to_column(arrival.stamp),
                    str(head.record),
                ),
            )
            picks = [each.answer for each in voters if individual in each.values]
            self._add_photos(individual, given, [str(answer) for answer in picks], arrival.stamp)
            # A coordinator's creation that still waits here loses its code to this one (UC-49 E1).
            overtaken = self._catalogue.judge_waiting_creations(code)
            for each in {individual, *overtaken}:
                self._catalogue.show_individual(each)

    def _next_code(self, species: str) -> str:
        # The code follows the last one of the species. The first individual of a species takes
        # the species' own name and the number 1.
        held = [str(code) for (code,) in self._connection.execute(_CODES)]
        last = self._connection.execute(
            f"{_CODES} AND json_extract(body, '$.species') = ?"
            " ORDER BY arrived_stamp DESC, id DESC LIMIT 1",
            (species,),
        ).fetchone()
        if last is not None:
            return next_code(str(last[0]), held)
        found = self._connection.execute(
            "SELECT json_extract(name, '$.es') FROM field_value WHERE id = ?", (species,)
        ).fetchone()
        name = "Individuo" if found is None or found[0] is None else str(found[0])
        first = f"{name} 1"
        return next_code(first, held) if first in held else first

    def _add_photos(
        self, individual: IndividualId, act: uuid.UUID, answers: list[str], added_at: dt.datetime
    ) -> None:
        # The views show the animal as Media filmed it, so each photo names the view itself. The
        # voters may pick one view twice, and the newest answer's flank then stands.
        flanks: dict[str, str] = {}
        for answer in answers:
            flanks.update(
                (str(medium), str(flank))
                for medium, flank in self._connection.execute(_PICKED, (answer,))
            )
        for medium, flank in flanks.items():
            photo = str(uuid.uuid5(_GIVEN, f"{individual}|{medium}"))
            body = {
                "photo": photo,
                "individual": str(individual),
                "flank": flank,
                "best": False,
                "added_at": to_column(added_at),
                "medium": medium,
                "act": str(act),
            }
            self._connection.execute(
                "INSERT OR IGNORE INTO reference_photo_change (id, photo, act, change, body)"
                " VALUES (?, ?, ?, ?, ?)",
                (photo, photo, str(act), PhotoChange.ADDED.value, json.dumps(body, sort_keys=True)),
            )
