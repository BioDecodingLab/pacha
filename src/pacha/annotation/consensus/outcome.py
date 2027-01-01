"""What the standings of a field's vote say of the field: its options, its leader and its kind.

pacha.annotation.consensus.rule holds the vote itself, and pacha.annotation.consensus.judgement
turns these three readings into the field's state.
"""

from collections.abc import Sequence

from pacha.annotation.consensus.rule import OptionVote, Standing
from pacha.shared_kernel.enumerations import AnswerKind, FinalKind
from pacha.shared_kernel.identifiers import FieldValueId


def deciding_options(standings: Sequence[Standing]) -> tuple[OptionVote, ...]:
    """Pick the options of the contest that holds a field's lead back, the leading option first.

    The judge takes the smallest lead among a field's contests, so the contest that gives that
    lead is the one whose options explain it; the first of two equal leads wins. A field of one
    value per answer has a single contest, whose options are the ones the vote ranked (D-691).
    A field that takes several values has one contest of present against absent for each value
    (D-688), and the shown options are those of the value that leads by least.

    Args:
        standings: The standings of the field's contests, which the contest gave.

    Returns:
        The options of the contest with the smallest lead; none when nobody voted.
    """
    return min(standings, key=lambda standing: standing.lead).options


def ahead_of(standings: Sequence[Standing]) -> tuple[float | None, frozenset[FieldValueId]]:
    """Give the number or the values that a vote puts ahead on a field that is not Final.

    A tie stays out (D-530), so a standing that leads by nothing gives no number and no value.
    Where the answers differ in kind, the kinds vote first, and a tie there leaves the whole field
    out, since its vote cannot tell whether the field shows values at all. A field that takes
    several values votes each value on its own, so a tie leaves only that value out (D-688).

    Args:
        standings: The standings of the field's contests, the first of which votes first.

    Returns:
        The number ahead, or None, and the values ahead.
    """
    first = standings[0]
    if first.option == AnswerKind.VALUE.value and first.lead == 0:
        return None, frozenset()
    leading = [standing for standing in standings if standing.lead > 0]
    number = next((s.number for s in leading if s.number is not None), None)
    return number, frozenset(value for standing in leading for value in standing.values)


def final_kind_of(leader: str) -> FinalKind:
    """Tell the kind with which a field becomes Final, from the option that leads it.

    Args:
        leader: The leading option: a kind of answer that names no value, or an answer's value.

    Returns:
        The kind «not visible» or «unknown» when that kind leads, and a value otherwise.
    """
    if leader in {AnswerKind.NOT_VISIBLE.value, AnswerKind.UNKNOWN.value}:
        return FinalKind(leader)
    return FinalKind.VALUE
