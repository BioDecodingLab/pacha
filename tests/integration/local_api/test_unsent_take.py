"""A take that never reaches the store whole leaves nothing behind on running cores.

Each person takes a batch on a running core of her own, which reaches the organisation's folder on
a network drive through rclone's local-folder remote. In the first test the drive goes away before
Nadia's take. No exchange has met the silence yet, so the enforcement point lets the take through,
and only the take's own exchange finds the drive gone (UC-01 E6, D-370). In the second test the
upload of Olga's take of a review batch stops halfway. PACHA cannot tell yet whether the take
counts, so the batch takes no answer from her (UC-01 E9). The cores' clocks start no exchange,
since one could meet the silence first.
"""

import uuid
from contextlib import closing
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import BatchFilter, BatchKind, Role, TaskKind
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import BatchId, FieldOfASequenceId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OUTBOX_FILE
from pacha.shared_kernel.values import Fingerprint
from tests.support.core_lock import core_files_unlocked
from tests.support.core_without_ticks import break_next_upload
from tests.support.main_journey import (
    ANIMAL,
    CARD,
    answer_of_the_expert,
    answer_the_batch,
    cut_one_batch,
    import_the_card,
    observation_type,
    register_a_visit,
    review_the_doubtful_field,
)
from tests.support.organisation_members import (
    NOTARY_LISTINGS,
    Member,
    found_organisation,
    sign_up_members,
)
from tests.support.running_cores import Computers, Refused, playing


def _rows(member: Member, path: Path, query: str) -> list[tuple[object, ...]]:
    with (
        core_files_unlocked(member.computer.folder),
        closing(open_file(path, read_only=True)) as connection,
    ):
        return connection.execute(query).fetchall()


def _annotation(member: Member, query: str) -> list[tuple[object, ...]]:
    return _rows(member, own_file_path(member.computer.folder, Module.ANNOTATION), query)


def _holders(member: Member) -> list[tuple[object, ...]]:
    return _annotation(member, "SELECT holder FROM assignment")


def _waiting(member: Member) -> list[tuple[object, ...]]:
    return _rows(member, member.computer.folder / OUTBOX_FILE, "SELECT line FROM outbox_records")


def _derived(member: Member) -> dict[Module, Fingerprint]:
    # The modules that react to a take: Annotation keeps the assignment, Media its photos and the
    # Desktop shell the notices about it.
    reacting = (Module.ANNOTATION, Module.MEDIA, Module.DESKTOP_SHELL)
    return {module: member.computer.derived_digest_of(module) for module in reacting}


def _batch_on_offer_to(member: Member) -> BatchId:
    offers = member.call("list_offered_batches", annotator=member.person, filter=BatchFilter.ALL)
    assert isinstance(offers, list)
    return BatchId(offers[0].batch)


def _two_people_with_a_batch(computers: Computers, folder: Path) -> tuple[Member, Member]:
    founder = found_organisation(computers)
    nadia = sign_up_members(computers, founder, folder, {"nadia": Role.ANNOTATOR})["nadia"]
    survey = register_a_visit(founder)
    import_the_card(founder, folder / "cards" / CARD)
    cut_one_batch(founder, survey, observation_type(founder), BatchKind.ANNOTATION)
    founder.synchronise()
    nadia.synchronise()
    return founder, nadia


def test_a_take_whose_drive_went_away_leaves_no_trace_and_the_batch_stays_on_offer(
    tmp_path: Path,
) -> None:
    drive = tmp_path / "drive"
    unplugged = tmp_path / "unplugged drive"
    with playing(tmp_path, listings=NOTARY_LISTINGS, ticks=False) as computers:
        founder, nadia = _two_people_with_a_batch(computers, tmp_path)
        take = {"holder": nadia.person, "batch": _batch_on_offer_to(nadia)}
        before = _derived(nadia)

        drive.rename(unplugged)
        with pytest.raises(Refused) as refused:
            nadia.call("take_batch", **take)
        after = _derived(nadia)
        held = _holders(nadia)
        waiting = _waiting(nadia)
        # The exchange proves that the take met the silence at its send and not at the point.
        (exchange,) = _rows(
            nadia,
            own_file_path(nadia.computer.folder, Module.SYNCHRONISATION),
            "SELECT trigger, outcome FROM exchange_log ORDER BY rowid DESC LIMIT 1",
        )

        unplugged.rename(drive)
        nadia.synchronise()
        founder.synchronise()
        known_at_the_office = _holders(founder)
        nadia.call("take_batch", **take)
        founder.synchronise()
        second_take_at_the_office = _holders(founder)

    assert (refused.value.status, refused.value.exception) == (503, "CloudStoreUnavailable")
    assert exchange == ("UrgentAct", "stopped")
    assert after == before
    assert held == []
    assert waiting == []
    assert known_at_the_office == []
    assert second_take_at_the_office == [(str(nadia.person),)]


def _review_batch_of_one_flag(computers: Computers, folder: Path) -> tuple[Member, Member, str]:
    # Nadia flags one field, and the founder cuts it into a review batch for Olga, the expert. The
    # text is the value that Olga chooses.
    founder = found_organisation(computers)
    roles = {"nadia": Role.ANNOTATOR, "olga": Role.EXPERT}
    members = sign_up_members(computers, founder, folder, roles)
    survey = register_a_visit(founder)
    import_the_card(founder, folder / "cards" / CARD)
    field = observation_type(founder)
    cut_one_batch(founder, survey, field, BatchKind.ANNOTATION)
    founder.synchronise()
    founder.computer.finished_work(founder.person, awaited=TaskKind.UPLOAD)
    animal = field.chosen(ANIMAL)
    answer_the_batch(members["nadia"], (animal, field.unsure(), animal))
    founder.synchronise()
    cut_one_batch(founder, survey, field, BatchKind.REVIEW)
    founder.synchronise()
    members["olga"].synchronise()
    return founder, members["olga"], field.values[ANIMAL]


def _review_batches_on_offer_to(member: Member) -> list[BatchId]:
    offers = member.call(
        "list_offered_review_batches", expert=member.person, local_media_only=False
    )
    assert isinstance(offers, list)
    return [BatchId(offer.batch) for offer in offers]


def _field_under_review(member: Member) -> FieldOfASequenceId:
    ((field,),) = _annotation(member, "SELECT field_of_a_sequence FROM held_field")
    return FieldOfASequenceId(uuid.UUID(str(field)))


def _answers_of(author: Member, *, on: Member) -> list[tuple[object, ...]]:
    # Each row gives the author and whether the answer counts on that computer.
    rows = _annotation(on, "SELECT classified_by, counted FROM answer")
    return [row for row in rows if row[0] == str(author.person)]


def test_a_review_batch_takes_no_answer_through_a_take_whose_upload_stopped_halfway(
    tmp_path: Path,
) -> None:
    with playing(tmp_path, listings=NOTARY_LISTINGS, ticks=False) as computers:
        founder, olga, value = _review_batch_of_one_flag(computers, tmp_path)
        offered = _review_batches_on_offer_to(olga)
        flagged = _field_under_review(olga)

        break_next_upload(olga.computer.folder)
        olga.call("take_batch", holder=olga.person, batch=offered[0])
        waiting = _waiting(olga)
        # The review screen names no assignment when it opens.
        shown = olga.call(
            "get_next_doubtful_field", member=olga.person, assignment=None, local_media_only=False
        )
        with pytest.raises(Refused) as refused:
            olga.call(
                "record_answer",
                member=olga.person,
                field_of_a_sequence=flagged,
                answer=answer_of_the_expert(value),
            )
        waiting_after_her_answer = _waiting(olga)

        olga.synchronise()
        offered_again = _review_batches_on_offer_to(olga)
        answered = review_the_doubtful_field(olga, value)
        founder.synchronise()
        counted = [_answers_of(olga, on=member) for member in (olga, founder)]

    assert len(waiting) == 1
    assert shown is None
    assert refused.value.status == 422
    assert waiting_after_her_answer == waiting
    assert offered_again == offered
    assert answered == flagged
    assert counted == [[(str(olga.person), 1)]] * 2
