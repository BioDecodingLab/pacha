"""The record types that tell people that the species stopped their answers on an individual.

Annotation judges an individual field again when a record of several types arrives, and each of
those records may stop an answer there (UC-48 E2, E9). ``JUDGED`` of its subscriber lists the
types, so a new one fails here until the shell tells the authors or until it has its reason below.
"""

import uuid
from pathlib import Path
from types import MappingProxyType
from typing import Final

import pytest

from pacha.annotation.subscriber import JUDGED
from pacha.desktop_shell.individual_notices import IndividualStoppedNotice
from pacha.desktop_shell.reactions import REACTIONS
from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.enumerations import NoticeKind
from pacha.shared_kernel.values import StoppedIndividualAnswers
from tests.support.bus import History, Waiting, arrival
from tests.support.desktop_shell import shell_in
from tests.support.notice_audience import (
    ANNOTATOR,
    COORDINATOR_ONE,
    FIELD_ONE,
    FakeAudience,
    act,
    discard,
)

_STOPS_NOTHING: Final = MappingProxyType(
    {
        "FoundingRecord": "It arrives before every answer of its organisation.",
        "Merge": "The individual kept and the one absorbed belong to one species (UC-49 V1).",
    }
)
"""Each judged type whose record stops no answer on an individual, with the reason."""

# A take has a handler of its own, which the subscriber of Annotation composes outside JUDGED.
_MAY_STOP: Final = sorted({*JUDGED, "BatchAssignment"} - set(_STOPS_NOTHING))


def test_every_record_type_that_may_stop_an_answer_carries_the_notice() -> None:
    carry = [kind for kind, makers in REACTIONS.items() if IndividualStoppedNotice in makers]

    assert sorted(carry) == _MAY_STOP


@pytest.mark.parametrize("kind", _MAY_STOP)
def test_a_record_that_stops_an_answer_on_an_individual_tells_its_author(
    tmp_path: Path, kind: str
) -> None:
    record = discard("exclude_person_answers") if kind == "Discard" else act(kind, COORDINATOR_ONE)
    stopped = StoppedIndividualAnswers(
        field=FIELD_ONE, species_open=True, authors=frozenset({ANNOTATOR})
    )
    history = History()
    history.land(arrival(record, 1))

    with shell_in(tmp_path) as shell:
        audience = FakeAudience(stopped={record.identifier: (stopped,)})
        subscriber = DesktopShellSubscriber(shell.own, audience).subscriber
        subscriber.catch_up(history, Waiting(history))
        told = shell.own.connection.execute(
            "SELECT person, field FROM notice WHERE kind = ?",
            (NoticeKind.SPECIES_FIELD_OPEN.value,),
        ).fetchall()

    assert [tuple(map(uuid.UUID, each)) for each in told] == [(ANNOTATOR, FIELD_ONE)]
