"""The vote on a restricted field, which counts people and weighs no points (D-955).

A field that the coordinators keep from some members is Final while one value holds both the
number of agreeing answers that they set, one by default, and more answers than any other value
(UC-18 V5). Too few people may read such a field to reach a lead of points.
"""

import datetime as dt
import sqlite3
import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import KW_ONLY, dataclass, replace
from typing import Final

from pacha.annotation.consensus.cases import raises_doubt
from pacha.annotation.consensus.demand import Mix
from pacha.annotation.consensus.history import Spell, latest_spell
from pacha.annotation.consensus.judgement import FieldJudgement
from pacha.annotation.consensus.rule import (
    EXPERT_ROLES,
    CountedAnswer,
    arrival_order,
    casts_vote,
    current,
)
from pacha.annotation.merges import OptionMove, Sent, follow_merges, sent_after
from pacha.shared_kernel.enumerations import AnswerKind, FieldReaders, FieldState, FinalKind
from pacha.shared_kernel.identifiers import FieldValueId, ObservationFieldId, RecordId
from pacha.shared_kernel.values import ArrivalKey

# The readers that each counted version of a field gives it. A change that waits on its author's
# computer moves no state there that other computers do not have, so only an arrival counts
# (D-370, D-1091).
_READERS_BY_VERSION: Final = (
    "SELECT c.arrived_stamp, c.id, c.number, json_extract(c.body, '$.readers')"
    " FROM field_version c"
    " WHERE c.entity = ? AND c.record_type = 'ObservationField'"
    " AND c.arrived_stamp IS NOT NULL AND c.counts = 1"
)
# The readers of a field that no record versioned are those of its row. One whose versions all
# wait is as the founding made it, open to every member.
_READERS_OF_ROW: Final = (
    "SELECT o.readers FROM observation_field o WHERE o.id = ?"
    " AND NOT EXISTS (SELECT 1 FROM field_version w WHERE w.entity = o.id)"
)
# Every number of agreeing answers that an arrival set on a field: the setting that a restriction
# writes in a record of its own, while the restriction counts, and the row of each version of the
# rule. A setting that the arrival check refused keeps no row, so none needs leaving out. A
# version's row carries no version of its own, since the version's arrival wrote it.
_NUMBERS_SET: Final = (
    "SELECT s.arrived_stamp, s.id, json_extract(s.body, '$.agreeing_answers')"
    " FROM field_version s JOIN field_version c ON c.id = json_extract(s.body, '$.restriction')"
    " WHERE s.record_type = 'FieldConsensusSetting'"
    " AND json_extract(s.body, '$.field') = ?1"
    " AND s.arrived_stamp IS NOT NULL"
    " AND c.arrived_stamp IS NOT NULL AND c.counts = 1"
    " UNION ALL"
    " SELECT r.arrived_at, r.arrived_record, s.agreeing_answers"
    " FROM field_consensus_setting s JOIN consensus_rule r ON r.id = s.consensus_rule"
    " WHERE s.observation_field = ?1"
    " AND NOT EXISTS (SELECT 1 FROM field_version w WHERE w.entity = s.id)"
)
_DEFAULT_AGREEING: Final = 1
"""The agreeing answers of a restricted field for which no record set a number (D-955)."""


def readers_in_force(
    connection: sqlite3.Connection, field: ObservationFieldId, before: ArrivalKey | None = None
) -> FieldReaders:
    """Tell who may read a field, from the records that arrived.

    Args:
        connection: The connection to Annotation's own file.
        field: The observation field.
        before: Leaves out this arrival and every later one, or None to read them all.

    Returns:
        The readers that the newest counted version of the field gives it.
    """
    versions = [
        (number, _key(stamp, record), str(readers))
        for stamp, record, number, readers in connection.execute(_READERS_BY_VERSION, (str(field),))
        if _had_arrived(_key(stamp, record), before)
    ]
    if versions:
        _, _, newest = max(versions, key=lambda each: (each[0], arrival_order(each[1])))
        return FieldReaders(newest)
    row = connection.execute(_READERS_OF_ROW, (str(field),)).fetchone()
    return FieldReaders.EVERY_MEMBER if row is None else FieldReaders(str(row[0]))


def agreeing_answers_set(
    connection: sqlite3.Connection, field: ObservationFieldId, before: ArrivalKey | None = None
) -> int | None:
    """Give the number of agreeing answers that the last record to arrive set on a field.

    A restriction and a version of the rule both set the number. The one that arrived last holds
    until the next arrives, so every computer reads the same number at each arrival (D-1091).

    Example: a restriction asks 2, a new version of the rule keeps 2, and a second restriction
    asks 3. The field asks 2 until the setting of the second restriction arrives, and 3 from then
    on.

    Args:
        connection: The connection to Annotation's own file.
        field: The observation field.
        before: Leaves out this arrival and every later one, or None to read them all.

    Returns:
        The number, or None while no record set one.
    """
    numbers = [
        (arrival_order(_key(stamp, record)), int(number))
        for stamp, record, number in connection.execute(_NUMBERS_SET, (str(field),))
        if _had_arrived(_key(stamp, record), before)
    ]
    return max(numbers)[1] if numbers else None


def agreeing_answers_asked(
    connection: sqlite3.Connection, field: ObservationFieldId, before: ArrivalKey | None = None
) -> int | None:
    """Give the agreeing answers that make a restricted field Final.

    Args:
        connection: The connection to Annotation's own file.
        field: The observation field.
        before: Leaves out this arrival and every later one, or None to read them all.

    Returns:
        The number that the coordinators set, one where they set none, or None when every member
        reads the field, which then follows the vote by points.
    """
    if readers_in_force(connection, field, before) is FieldReaders.EVERY_MEMBER:
        return None
    return agreeing_answers_set(connection, field, before) or _DEFAULT_AGREEING


@dataclass(frozen=True)
class _Tally:
    """The people who hold each value of a restricted field after one arrival.

    Attributes:
        kind: How the leading answer answers the field, or None while no answer votes.
        number: The number that it gives, or None.
        values: The values that it chooses.
        held: The people who give the leading answer.
        leads: Whether more people give it than any other answer.
        doubted: Whether a doubt waits for an expert's answer, which keeps the field Open. An
            annotator's flag or unknown raises the doubt, and an expert's or a specialist's own
            answer without a doubt ends it (D-246, D-564).
    """

    kind: AnswerKind | None
    number: float | None
    values: frozenset[FieldValueId]
    held: int
    _: KW_ONLY
    leads: bool
    doubted: bool

    @classmethod
    def of(cls, given: Sequence[CountedAnswer], sent: Sent) -> "_Tally | None":
        """Count the newest answer of each person that votes, or give None before the first one."""
        kept, _ = current(given)
        if not kept:
            return None
        answered = any(each.role in EXPERT_ROLES and not each.flagged for each in kept)
        doubted = not answered and any(raises_doubt(each) for each in kept)
        codes = dict(sent)
        # An answer that names an absorbed individual counts for the individual kept (UC-49 V1.1).
        votes = Counter(
            (
                each.kind,
                each.number,
                frozenset(follow_merges(codes, value) for value in each.values),
            )
            # An answer under a doubt and an annotator's unknown give no vote here either (D-292,
            # D-564).
            for each in kept
            if casts_vote(each)
        ).most_common(2)
        if not votes:
            return cls(None, None, frozenset(), 0, leads=False, doubted=doubted)
        (kind, number, values), held = votes[0]
        leads = len(votes) == 1 or held > votes[1][1]
        return cls(kind, number, values, held, leads=leads, doubted=doubted)

    def final_kind(self, asked: int) -> FinalKind | None:
        """Tell on which kind of answer the field is Final, or None while it is Open.

        Args:
            asked: The agreeing answers that make the field Final.

        Returns:
            The kind once enough people agree, more than on any other answer, and no doubt waits.
        """
        if self.kind is None or self.doubted or not self.leads or self.held < asked:
            return None
        return FinalKind(self.kind.value)


def by_agreement(
    judgement: FieldJudgement,
    answers: Iterable[CountedAnswer],
    asked: int,
    moves: Iterable[OptionMove] = (),
) -> FieldJudgement:
    """Judge a restricted field by the people who agree, in place of the points.

    Example: a field asks one agreeing answer and is Final as «Media». A second person answers
    «Alta», so each value holds one answer and the field is Open. A third answers «Alta», and the
    field is Final as «Alta» with two answers against one (UC-18 V5).

    Args:
        judgement: What the vote by points gives, which keeps the attributes that no vote changes.
        answers: The counted answers that arrived, superseded ones included.
        asked: The agreeing answers that make the field Final.
        moves: The merges of two individuals that arrived, which only an individual field reads.

    Returns:
        The judgement with the field Final on the value that enough people hold, and more people
        than any other value, or Open. A doubt keeps the field Open until an expert or a
        specialist answers it, and the count then decides as usual (D-246).
    """
    tallies = _tallies(answers, moves)
    if not tallies:
        return judgement
    _, last = tallies[-1]
    final_kind = last.final_kind(asked)
    if final_kind is not None:
        final = latest_spell((key, tally.final_kind(asked) is not None) for key, tally in tallies)
        return replace(
            judgement,
            state=FieldState.FINAL,
            final_kind=final_kind,
            final_number=last.number,
            final_values=last.values,
            answers_still_needed=0,
            needs_another_expert=False,
            more_annotators=0,
            more_experts=0,
            values_ahead=frozenset(),
            number_ahead=None,
            mixes=(),
            # The people decide the field, so no wait of the vote by points stands on it.
            history=replace(
                judgement.history,
                final_since=None if final is None else final.since,
                flag=_ended(judgement.history.flag),
                sensitive=_ended(judgement.history.sensitive),
                disagreement=_ended(judgement.history.disagreement),
                disputed=_ended(judgement.history.disputed),
            ),
        )
    # Each person's answer counts as one, an expert's and an annotator's alike.
    needed = max(1, asked - last.held)
    return replace(
        reopened(judgement),
        answers_still_needed=needed,
        # A doubt holds the field until an expert answers it, so no further annotator counts.
        more_annotators=0 if last.doubted else needed,
        more_experts=needed,
        values_ahead=last.values if last.leads else frozenset(),
        number_ahead=last.number if last.leads else None,
        mixes=(Mix(0, needed), Mix(needed, 0)),
    )


def reopened(judgement: FieldJudgement) -> FieldJudgement:
    """Give a field's judgement as Open, which holds no final value.

    The mark of a blank needs no change. Only «Tipo de observación» may be Final as blank, and it
    depends on no species and takes no restriction (D-802).

    Args:
        judgement: The judgement of a field that its own answers make Final.

    Returns:
        The same judgement, Open.
    """
    return replace(
        judgement,
        state=FieldState.OPEN,
        final_kind=None,
        final_number=None,
        final_values=frozenset(),
        history=replace(judgement.history, final_since=None),
    )


def _tallies(
    answers: Iterable[CountedAnswer], moves: Iterable[OptionMove]
) -> list[tuple[ArrivalKey, _Tally]]:
    # The tally after each arrival, in the order that every computer shares, so every computer
    # finds the same arrival at which the field became Final (D-1085, D-1091).
    arrivals: list[CountedAnswer | OptionMove] = [*answers, *moves]
    arrivals.sort(key=lambda each: arrival_order(each.arrival))
    given: list[CountedAnswer] = []
    sent: Sent = ()
    tallies: list[tuple[ArrivalKey, _Tally]] = []
    for item in arrivals:
        if isinstance(item, OptionMove):
            sent = sent_after(sent, item)
        else:
            given.append(item)
        tally = _Tally.of(given, sent)
        if tally is not None:
            tallies.append((item.arrival, tally))
    return tallies


def _ended(spell: Spell | None) -> Spell | None:
    return None if spell is None else replace(spell, holds=False)


def _key(stamp: object, record: object) -> ArrivalKey:
    return ArrivalKey(dt.datetime.fromisoformat(str(stamp)), RecordId(uuid.UUID(str(record))))


def _had_arrived(arrival: ArrivalKey, before: ArrivalKey | None) -> bool:
    return before is None or arrival_order(arrival) < arrival_order(before)
