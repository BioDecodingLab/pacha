"""An annotator marks a sequence as a camera setup, and the clock check then offers its photos.

The answer is a record of Annotation, and the offer comes from Media. Only a running core shows that
Media hears the record and reads Annotation's own file to judge it (UC-02 V8.2, UC-14 E4.1, D-1057).
"""

from pathlib import Path

import pytest

from pacha.media.domain import Card
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import AssignmentKind, BatchFilter, BatchKind, Role
from tests.support.answers import blank_answer
from tests.support.founded_core import FoundedCore, founded_core
from tests.support.main_journey import (
    CARD,
    assignment_of,
    cut_one_batch,
    import_the_card,
    observation_type,
    register_a_visit,
)
from tests.support.organisation_members import Caller
from tests.support.people import grant_of, no_changes


def _offer_a_batch_to_the_founder(founded: FoundedCore, card: Path) -> Caller:
    """Import a card, cut its sequences into one batch, and let the founder annotate."""
    founder = founded.caller()
    survey = register_a_visit(founder)
    import_the_card(founder, card)
    cut_one_batch(founder, survey, observation_type(founder), BatchKind.ANNOTATION)
    changes = {**no_changes(), "roles_to_grant": (grant_of(Role.ANNOTATOR),)}
    founder.call(
        "update_person",
        coordinator=founder.person,
        person=founder.person,
        changes=dtos.PersonChanges.model_validate(changes),
    )
    # A take counts only when its holder held the role at the take's arrival (UC-01 E4).
    founded.let_every_record_arrive()
    return founder


def _open_a_sequence(founded: FoundedCore, annotator: Caller) -> dtos.SequenceToAnswer:
    """Take the one batch offered, and open the sequence that it shows first."""
    offers = annotator.call(
        "list_offered_batches", annotator=annotator.person, filter=BatchFilter.ALL
    )
    assert isinstance(offers, list)
    annotator.call("take_batch", holder=annotator.person, batch=offers[0].batch)
    founded.let_every_record_arrive()
    shown = annotator.call(
        "get_next_sequence",
        annotator=annotator.person,
        assignment=assignment_of(annotator, AssignmentKind.ANNOTATION),
    )
    assert isinstance(shown, dtos.SequenceToAnswer)
    return shown


def test_the_clock_check_offers_the_photos_of_a_sequence_marked_as_a_camera_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = tmp_path / CARD
    with founded_core(tmp_path, monkeypatch) as founded:
        founder = _offer_a_batch_to_the_founder(founded, card)
        shown = _open_a_sequence(founded, founder)

        founder.call(
            "record_sequence_answers",
            annotator=founder.person,
            assignment=assignment_of(founder, AssignmentKind.ANNOTATION),
            sequence=shown.sequence,
            answer=blank_answer(shown.sequence, setup=True),
        )
        founded.let_every_record_arrive()
        check = founder.call(
            "get_clock_check", coordinator=founder.person, card=Card.id_of(str(card))
        )

    assert isinstance(check, dtos.ClockCheck)
    offered = {offer.control_photo for offer in check.control_photo_offers}
    # The card holds two more sequences, whose photos nobody marked.
    assert offered == {view.medium for view in shown.media}
    assert offered
