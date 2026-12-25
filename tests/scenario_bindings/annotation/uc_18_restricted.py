"""The steps of UC-18 flow V5: a correction of a restricted field (D-955).

The field is kept to coordinators, experts and specialists and becomes Final by the people who
agree. The other steps of the flow, which name the experts, are those of ``uc_18_flows``.
"""

import json
import uuid
from collections.abc import Callable

from pacha.shared_kernel.enumerations import (
    FieldKind,
    FieldReaders,
    FieldState,
    NoticeKind,
    Role,
)
from pacha.shared_kernel.identifiers import FieldOfASequenceId
from tests.scenario_bindings.annotation.uc_18_flows import CorrectionScene
from tests.support.bus import stamp_at
from tests.support.review_votes import keep_from_annotators


class RestrictedFieldSteps:
    """One scenario of flow V5, over the correction scene.

    Attributes:
        scene: The correction scene, which holds the people and the field.
    """

    def __init__(self, scene: CorrectionScene) -> None:
        """Keep the correction scene.

        Args:
            scene: The correction scene.
        """
        self.scene = scene

    def given_step(self, text: str) -> Callable[[], None] | None:
        """Give the act that arranges the state of a Given step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            'the coordinators made the field "Altura de la vegetación" restricted, opened it to'
            " experts and specialists, and kept one agreeing answer to make it Final": (
                self._restrict
            ),
            '"Selma" is an annotator': self._selma,
            'on the sequence "ST13_R1-0051" the field is Final as "Media" from the answer of'
            ' "Henrik"': self._media_by_henrik,
        }
        return steps.get(text) or self.scene.given_step(text)

    def when_step(self, text: str) -> Callable[[], None] | None:
        """Give the act of a When step, or None when none does."""
        steps: dict[str, Callable[[], None]] = {
            '"Nadia" answers "Alta"': lambda: self.scene.correct("Nadia", value="Alta"),
            '"Greta" answers "Alta"': lambda: self.scene.correct("Greta", value="Alta"),
        }
        return steps.get(text)

    def then_step(self, text: str) -> Callable[[], bool] | None:
        """Give the check of a Then step, or None when none does."""
        steps: dict[str, Callable[[], bool]] = {
            "each value holds one agreeing answer and neither holds more than the other": (
                lambda: self.scene.standing("Nadia") == {"Media": 3.48, "Alta": 3.48}
            ),
            "PACHA shows the field Open again": lambda: (
                self.scene.outcome("Nadia").state is FieldState.OPEN
            ),
            'PACHA offers the field in the review queue to "Greta" and to no annotator': (
                lambda: (
                    self.scene.outcome("Nadia").in_review_queue
                    and self._offered("Greta")
                    and not self._offered("Selma")
                )
            ),
            '"Selma" still sees the field as hidden and is not told': self._selma_is_not_told,
            'PACHA tells "Henrik" and the coordinators that the field reopened': self._told,
            '"Alta" holds two agreeing answers against one': lambda: self._holds(2, 1),
            'the field is Final as "Alta"': self._final_as_alta,
            "every value stays in the folder shared with coordinators, experts and specialists": (
                self._still_restricted
            ),
        }
        return steps.get(text)

    def _field(self) -> FieldOfASequenceId:
        return self.scene.field_of(None)

    def _restrict(self) -> None:
        scene = self.scene
        row = scene.field(FieldKind.LIST_OF_VALUES, "Baja", "Media", "Alta", track=scene.animal())
        keep_from_annotators(scene.queue.world, row)
        # The scene's review batch holds the field, so that PACHA can offer it (UC-16).
        with scene.queue.world.by_hand() as rows:
            rows.execute(
                "INSERT INTO held_field"
                " (id, period, held, review_batch, field_of_a_sequence, passed_by)"
                " VALUES (?, ?, 1, ?, ?, NULL)",
                (
                    str(uuid.uuid4()),
                    json.dumps({"start": stamp_at(0).isoformat(), "end": None}),
                    str(scene.queue.scene.offer.batch),
                    str(row),
                ),
            )
        with scene.queue.world.own.transaction() as connection:
            connection.execute(
                "INSERT INTO field_consensus_setting"
                " (id, agreeing_answers, consensus_rule, observation_field)"
                " SELECT ?, 1, r.id, f.field FROM field_of_a_sequence f"
                " JOIN observation_field o ON o.id = f.field"
                " JOIN consensus_rule r ON r.organisation = o.organisation WHERE f.id = ?",
                (str(uuid.uuid4()), str(row)),
            )
        scene.row = row

    def _selma(self) -> None:
        self.scene.person("Selma", Role.ANNOTATOR)

    def _media_by_henrik(self) -> None:
        scene, row = self.scene, self._field()
        scene.vote(row, 1, value="Media", role=Role.EXPERT, person=scene.people["Henrik"])
        scene.final(row)

    def _offered(self, name: str) -> bool:
        offers = self.scene.queue.world.service.list_offered_review_batches(
            self.scene.people[name], local_media_only=False
        )
        ((asked,),) = self.scene.queue.world.rows(
            "SELECT field FROM field_of_a_sequence WHERE id = ?", str(self._field())
        )
        return any(str(need.field) == asked for offer in offers for need in offer.doubtful_fields)

    def _selma_is_not_told(self) -> bool:
        return not self.scene.shell.notices_of(self.scene.people["Selma"])

    def _told(self) -> bool:
        people = self.scene.people
        return all(
            any(
                notice.kind is NoticeKind.FIELD_REOPENED
                for notice in self.scene.shell.notices_of(people[name])
            )
            for name in ("Henrik", "Nadia")
        )

    def _chosen(self, value: str) -> int:
        ((count,),) = self.scene.queue.world.rows(
            "SELECT COUNT(*) FROM observation o JOIN answer a ON a.id = o.id"
            " JOIN observation_values v ON v.observation = o.id"
            " WHERE o.field_of_a_sequence = ? AND a.counted = 1 AND v.field_value = ?",
            str(self._field()),
            str(self.scene.row_values[self._field()][value]),
        )
        return int(str(count))

    def _holds(self, alta: int, media: int) -> bool:
        return (
            self.scene.outcome("Greta").answer.counted_as_vote
            and self._chosen("Alta") == alta
            and self._chosen("Media") == media
        )

    def _final_as_alta(self) -> bool:
        outcome = self.scene.outcome("Greta")
        rows = self.scene.queue.world.rows(
            "SELECT field_value FROM field_of_a_sequence_final_values"
            " WHERE field_of_a_sequence = ?",
            str(self._field()),
        )
        alta = str(self.scene.row_values[self._field()]["Alta"])
        return outcome.state is FieldState.FINAL and rows == [(alta,)]

    def _still_restricted(self) -> bool:
        # Synchronisation picks a record's folder from the readers of its field (D-955).
        rows = self.scene.queue.world.rows(
            "SELECT o.readers FROM field_of_a_sequence f JOIN observation_field o"
            " ON o.id = f.field WHERE f.id = ?",
            str(self._field()),
        )
        return rows == [(FieldReaders.COORDINATORS_EXPERTS_AND_SPECIALISTS.value,)]


__all__ = ["RestrictedFieldSteps"]
