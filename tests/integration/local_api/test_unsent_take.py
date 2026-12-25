"""A take whose drive goes away before its send leaves no trace on either of two computers.

Nadia takes a batch on a running core of her own, which reaches the organisation's folder on a
network drive through rclone's local-folder remote. No exchange has met the silence yet, so the
enforcement point lets the take through, and only the take's own exchange finds the drive gone
(UC-01 E6, D-370). The cores' clocks start no exchange, since one could meet the silence first.
"""

from contextlib import closing
from pathlib import Path

import pytest

from pacha.shared_kernel.enumerations import BatchFilter, BatchKind, Role
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import BatchId
from pacha.shared_kernel.own_lock import open_file
from pacha.shared_kernel.services import OUTBOX_FILE
from pacha.shared_kernel.values import Fingerprint
from tests.support.core_lock import core_files_unlocked
from tests.support.main_journey import (
    CARD,
    cut_one_batch,
    import_the_card,
    observation_type,
    register_a_visit,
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


def _holders(member: Member) -> list[tuple[object, ...]]:
    annotation = own_file_path(member.computer.folder, Module.ANNOTATION)
    return _rows(member, annotation, "SELECT holder FROM assignment")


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
        waiting = _rows(
            nadia, nadia.computer.folder / OUTBOX_FILE, "SELECT line FROM outbox_records"
        )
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
