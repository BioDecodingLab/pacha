"""A coordinator's decision goes to each folder that holds an act of the group (CE-7, D-955).

The founder's computer keeps a late message and a late answer of Iker's, and an answer that his
role never allowed (the people are invented).
"""

from collections.abc import Iterator
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import FolderKind, LateActsChoice
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import PersonId, RecordId
from pacha.shared_kernel.records import Record, Verdict
from pacha.synchronisation.answer_copies import keep_answer_rows
from pacha.synchronisation.domain import SHARED_FOLDER
from pacha.synchronisation.exchange_sources import ORGANISATION_FOLDERS
from pacha.synchronisation.records import LATE_ACTS_DECISION, LateActsDecisionBody, read_body
from tests.support.answer_history import copy_of
from tests.support.clock import START
from tests.support.exchange_world import SHARED
from tests.support.founding import FoundingWorld
from tests.support.key_registrations import keep_arrived_in_file
from tests.support.late_list import ANSWER, FORBIDDEN, MESSAGE, arrange_late_acts
from tests.support.people import founded_world


@pytest.fixture
def founded(tmp_path: Path) -> Iterator[tuple[FoundingWorld, PersonId]]:
    with founded_world(tmp_path) as (world, founder):
        arrange_late_acts(world)
        yield world, founder


def _decisions(world: FoundingWorld) -> dict[FolderKind, tuple[RecordId, ...]]:
    """Give the acts that each waiting decision names, by the folder that it names.

    The outbox files a decision by that folder (test_restricted_answers.py).
    """
    waiting = world.outbox.records_for(SHARED)
    decisions = [
        read_body(LateActsDecisionBody, x) for x in waiting if x.type == LATE_ACTS_DECISION
    ]
    return {body.folder: body.records for body in decisions}


def test_a_group_in_two_folders_gives_a_decision_in_each_that_names_only_its_acts(
    founded: tuple[FoundingWorld, PersonId],
) -> None:
    world, founder = founded
    coordinators = FolderKind.COORDINATORS_FOLDER
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE received_file SET folder = ? WHERE fingerprint ="
            " (SELECT file FROM record WHERE id = ?)",
            (ORGANISATION_FOLDERS[coordinators].folder, str(ANSWER.identifier)),
        )

    world.service.decide_late_acts(
        founder, {MESSAGE.identifier, ANSWER.identifier}, LateActsChoice.COUNT
    )

    assert _decisions(world) == {
        FolderKind.SHARED_FOLDER: (MESSAGE.identifier,),
        coordinators: (ANSWER.identifier,),
    }


@pytest.mark.parametrize(
    ("copy_counts", "folder"),
    [(True, FolderKind.SHARED_FOLDER), (False, FolderKind.COORDINATORS_FOLDER)],
)
def test_a_decision_on_an_answer_that_moved_goes_to_the_folder_that_most_people_read(
    founded: tuple[FoundingWorld, PersonId], *, copy_counts: bool, folder: FolderKind
) -> None:
    # The shared folder holds the copy of the restricted answer once a coordinator opens the field.
    # Every reader of either folder then reads the decision, so all count from one arrival (D-694).
    # A copy that does not count opens no field, so its folder learns of no restricted act (D-955).
    world, founder = founded
    folders = ORGANISATION_FOLDERS
    copy = copy_of(ANSWER, minute=50)
    keep_arrived_in_file(world.own, copy, copy.key, arrived_at=START, folder=SHARED_FOLDER)
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE received_file SET folder = ? WHERE fingerprint ="
            " (SELECT file FROM record WHERE id = ?)",
            (folders[FolderKind.COORDINATORS_FOLDER].folder, str(ANSWER.identifier)),
        )
        keep_answer_rows(connection, copy)
        if not copy_counts:
            connection.execute(
                "UPDATE record SET verdict = ?, reason = 'no permission' WHERE id = ?",
                (Verdict.NOT_COUNTED.value, str(copy.identifier)),
            )

    world.service.decide_late_acts(founder, {ANSWER.identifier}, LateActsChoice.COUNT)

    assert _decisions(world) == {folder: (ANSWER.identifier,)}


@pytest.mark.parametrize("acts", [(), (FORBIDDEN,), (ANSWER, FORBIDDEN)])
def test_a_decision_on_no_act_or_on_one_outside_the_list_records_nothing(
    founded: tuple[FoundingWorld, PersonId], acts: tuple[Record, ...]
) -> None:
    world, founder = founded

    with pytest.raises(InvalidInputError, match="each act must stand in the list of late acts"):
        world.service.decide_late_acts(
            founder, {act.identifier for act in acts}, LateActsChoice.COUNT
        )

    assert not _decisions(world)
