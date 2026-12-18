"""Integration test of the escalation and the individual queries over Annotation's real SQLite file.

The test writes the rows that the records of an escalation and of a catalogue would derive, in the
file that the service reads, and checks what the screens read back.
"""

import datetime as dt
import uuid
from pathlib import Path

from pacha.shared_kernel.dtos import Doubt
from pacha.shared_kernel.enumerations import Flank, HoldingLostReason
from tests.contracts.operations.contract import Clause
from tests.support.annotation import PartitionWorld
from tests.support.escalation_queries import EscalationQueue
from tests.support.track_queries import CODE, WORDING, TrackQueryBinding

_ISSUED = dt.datetime(2030, 1, 7, 12, 0, tzinfo=dt.UTC)


def test_an_escalation_row_with_its_doubt_reads_back_as_history_and_as_the_holder(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        scene = EscalationQueue.take(world)
        escalation, message = str(uuid.uuid4()), str(uuid.uuid4())
        with world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO assignment (id, issued_at, opened_at, time_limit, kind,"
                " last_answer_at, completed_at, state, holder, assigned_by)"
                " VALUES (?, ?, NULL, NULL, 'escalation', NULL, NULL, 'Issued', ?, ?)",
                (escalation, _ISSUED.isoformat(), str(scene.other), str(scene.expert)),
            )
            connection.execute("INSERT INTO escalation (id, arrived) VALUES (?, 1)", (escalation,))
            connection.execute(
                "INSERT INTO escalation_escalated_fields (escalation, field_of_a_sequence)"
                " VALUES (?, ?)",
                (escalation, str(scene.field)),
            )
            connection.execute(
                "INSERT INTO message (id, text, written_at, author_role, instant, erased,"
                " sequence, author, addressed_to, points_to, replies_to, flagged_answer,"
                " escalation, field_of_a_sequence, counted)"
                " VALUES (?, 'the head is hidden', ?, 'expert', NULL, 0, ?, ?, NULL, NULL, NULL,"
                " NULL, ?, ?, 1)",
                (
                    message,
                    _ISSUED.isoformat(),
                    str(scene.queue.scene.sequence),
                    str(scene.expert),
                    escalation,
                    str(scene.field),
                ),
            )
            connection.execute("UPDATE held_field SET held = 0")

        history = world.service.list_escalation_history(scene.expert, scene.field)
        holding = world.service.get_field_holding(scene.expert, scene.field)

        assert [(each.escalated_at, each.doubt) for each in history] == [
            (_ISSUED, Doubt(reason=None, text="the head is hidden"))
        ]
        assert (holding.reason, holding.holder) == (
            HoldingLostReason.ESCALATED_FROM_ANOTHER_COMPUTER,
            str(scene.other),
        )


def test_the_rows_of_a_catalogue_read_back_as_the_cards_of_the_pick(tmp_path: Path) -> None:
    with TrackQueryBinding.opening("list_known_individuals")(tmp_path) as binding:
        binding.arrange(Clause.precondition("P1", "A person exists.", ocl="", param=None))
        scene = binding.scene

        (card,) = scene.world.service.list_known_individuals(
            scene.holder, scene.sequence, scene.track
        )

        assert (card.individual, card.code) == (binding.individual, CODE)
        assert [each.wording for each in card.characteristics] == [WORDING]
        assert {each.flank for each in card.reference_photos} == {Flank.LEFT, Flank.RIGHT}
