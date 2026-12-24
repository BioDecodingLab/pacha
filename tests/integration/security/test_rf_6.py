"""Threat RF-6: no record counts that its author's role excludes (D-370, D-190, UC-10 E23).

An annotator with edit rights on the shared folder writes a record of an act that only a
coordinator may make. Every other computer judges the record by its author's role at its arrival.
The first test sends one signed, stamped record file for each act under each role, and compares
each verdict with the expected matrices, which ``python -m tools.role_matrix`` writes from the
contracts and the use cases (QA-4, QA-5).

One type may hold acts of different roles: an annotator may send a photo to repair, and only a
coordinator may mark it lost, yet both write a «CardMedium». The arrival check reads the act from
the record (D-1114), and ``tests.support.acts`` names the acts of each such type with the
operations whose contracts allow them. ``tests/unit/synchronisation/test_record_acts.py`` holds
the boundaries of that reading.

Three types count from an expert although QA-0 gives a part of each to a coordinator alone:

- A species' consensus setting carries the sensitive mark and the two threat categories, and an
  expert who splits or merges species writes one for each new species (UC-43 V3). The gap is open:
  Annotation shows the setting as the record gives it. A forged setting can therefore mark a
  species that no coordinator listed, or leave a new species without the mark or the threat
  categories of the species that it replaces. Annotation still has to take the mark and the
  categories of the replaced species from the rule in force, whatever the expert's record says: a
  refusal of the record would leave the new species without its mark (D-946).
- A number field's setting carries the field's range and tolerance, and an expert who creates the
  field writes its first one (UC-43 main-create.1, D-932). The gap is open: Annotation shows every
  later one too, so a forged setting can change the range and the tolerance of a field that exists.
  Annotation still has to count an expert's setting only as the first of a field, signed by the
  person who created the field. A coordinator alone changes the two values later (UC-37).
- An acceptance target is one figure that a model's evaluation is held to. An expert raises one
  kind, a species' minimum of test tracks for F1 (UC-25 V6, D-964). A coordinator alone changes
  five others, such as the animal recall, in the organisation's settings (UC-25 V5). No module
  reads the type yet, so the gap opens once Models and datasets applies the targets. That module
  then has to count an expert's record only when it raises a species' minimum.

Two types that the arrival check also knows have no row, since PACHA writes them itself, with no
operation whose roles a row could give: ``FileStamps`` (D-597) and ``WitnessRecord`` (D-908).
``test_witnesses.py`` tests that a witness counts only from a coordinator.
"""

import uuid
from pathlib import Path
from typing import Final

import pytest

from pacha.desktop_shell.subscriber import DesktopShellSubscriber
from pacha.shared_kernel.enumerations import NoticeKind, RefusedActReason, Role
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.record_acts import LINES
from pacha.synchronisation.records import FOUNDING_RECORD
from pacha.synchronisation.writers import WRITERS
from tests.support.acts import ACTS
from tests.support.bus import History, Waiting
from tests.support.desktop_shell import shell_in
from tests.support.notice_audience import FakeAudience
from tests.support.role_acts import (
    EVERY_ACT,
    EXPECTED_AUTHORS,
    KINDS_WITH_ACTS,
    OneRoleWorld,
    may_count,
    one_role_world,
)
from tools.role_matrix.use_cases import Callers

COORDINATOR_ALONE: Final = Callers(frozenset({Role.COORDINATOR}))
EXPERT_OR_COORDINATOR: Final = Callers(frozenset({Role.EXPERT, Role.COORDINATOR}))
_NO_ROLE: Final = "its author held no role that allows it when it arrived"
_SECOND_FOUNDING: Final = "the organisation was already founded when it arrived"
# The contracts let these roles write these types, and no flow gives them an act of one. An
# expert changes a survey's design alone, so she credits nobody (P4 of update_survey, D-606), and
# an annotator takes a whole sequence out of her batch, which removes no sequence (UC-02).
_WRITES_WITHOUT_AN_ACT: Final = {
    ("Contributor", Role.EXPERT),
    ("ContributorForCoordinators", Role.EXPERT),
    ("SequenceRemoval", Role.ANNOTATOR),
}


@pytest.mark.parametrize("role", Role)
def test_a_record_of_each_type_counts_only_under_a_role_that_may_write_it(
    tmp_path: Path, role: Role
) -> None:
    with one_role_world(tmp_path, role) as org:
        sent = {act: org.send(act)[0] for act in EVERY_ACT}

        verdicts = org.verdicts()
        listed = org.reader.service.list_refused_acts(org.olga)

    outside = {act for act in EVERY_ACT if not may_count(act, role)}
    counts = dict.fromkeys(EVERY_ACT, (Verdict.COUNTS, None))
    refused = dict.fromkeys(outside, (Verdict.NOT_COUNTED, _NO_ROLE))
    # No role founds an organisation twice, so a second founding has a cause of its own.
    founding = {FOUNDING_RECORD: (Verdict.NOT_COUNTED, _SECOND_FOUNDING)}
    assert {act: verdicts[record] for act, record in sent.items()} == counts | refused | founding
    # The coordinators read each refused act in their list, among those that nobody can count.
    assert {act.record: act.reason for act in listed} == {
        sent[act]: RefusedActReason.ACT_NOT_ALLOWED for act in outside
    }


@pytest.mark.parametrize("role", Role)
def test_an_act_that_a_role_forbids_falls_alone_in_its_file_and_its_author_reads_why(
    tmp_path: Path, role: Role
) -> None:
    allowed = next(act for act in ACTS if may_count(act, role))
    forbidden = [
        name
        for name, act in ACTS.items()
        if not act.allows(role) and EXPECTED_AUTHORS[act.kind].admits(role)
    ]
    with one_role_world(tmp_path, role) as org:
        files = [org.send(allowed, act, allowed) for act in forbidden]

        verdicts = org.verdicts()
        told = _told_by_the_shell(org, tmp_path / "shell")

    # A refused act takes no other record of its file with it (UC-10 E23.2).
    assert [[verdicts[record][0] for record in file] for file in files] == [
        [Verdict.COUNTS, Verdict.NOT_COUNTED, Verdict.COUNTS]
    ] * len(forbidden)
    # PACHA tells the author alone, with the reason in words (UC-10 E23.1).
    assert told == {(org.vera.author, str(refused), _NO_ROLE) for _, refused, _ in files}


def _told_by_the_shell(org: OneRoleWorld, folder: Path) -> set[tuple[PersonId, str, str]]:
    """Hand every arrived record to a shell and list whom it tells of a refusal, and why."""
    folder.mkdir()
    history = History()
    history.land(*org.reader.arrived())
    with shell_in(folder) as shell:
        subscriber = DesktopShellSubscriber(shell.own, FakeAudience()).subscriber
        subscriber.catch_up(history, Waiting(history))
        rows = shell.own.connection.execute(
            "SELECT person, record, text FROM notice WHERE kind = ?",
            (NoticeKind.RECORD_NOT_COUNTED.value,),
        ).fetchall()
    return {(PersonId(uuid.UUID(person)), record, text) for person, record, text in rows}


def test_the_acts_of_a_type_cover_every_role_that_the_contracts_let_write_it() -> None:
    writes = {
        (kind, role)
        for kind in KINDS_WITH_ACTS
        for role in Role
        if EXPECTED_AUTHORS[kind].admits(role)
    }
    makes = {(act.kind, role) for act in ACTS.values() for role in Role if act.allows(role)}

    assert writes - makes == _WRITES_WITHOUT_AN_ACT
    assert makes <= writes


def test_a_role_that_may_write_each_type_with_acts_may_not_make_one_of_them() -> None:
    forbidden_to_a_writer = {
        act.kind
        for act in ACTS.values()
        for role in Role
        if EXPECTED_AUTHORS[act.kind].admits(role) and not act.allows(role)
    }

    # Otherwise the tests above would send no forged act of that type.
    assert forbidden_to_a_writer == KINDS_WITH_ACTS == LINES.keys()


@pytest.mark.parametrize(
    ("kind", "authors"),
    [
        pytest.param("OrganisationSettings", COORDINATOR_ALONE, id="settings"),
        pytest.param("Organisation", COORDINATOR_ALONE, id="default licences"),
        # Each version of the rule carries the sensitive mark of every species (UC-37).
        pytest.param("ConsensusRule", COORDINATOR_ALONE, id="consensus rule, sensitive species"),
        pytest.param("ObservationField", EXPERT_OR_COORDINATOR, id="observation fields"),
        pytest.param("FieldConsensusSetting", COORDINATOR_ALONE, id="field marked restricted"),
        # One act of an expert writes each of these three types, and QA-0 gives the other values
        # that the type holds to a coordinator alone. The expert in each is therefore an open gap,
        # which the docstring of this module states.
        pytest.param(
            "SpeciesConsensusSetting",
            EXPERT_OR_COORDINATOR,
            id="sensitive mark and threat categories of a new species",
        ),
        pytest.param(
            "NumberFieldSetting", EXPERT_OR_COORDINATOR, id="range and tolerance of a number field"
        ),
        pytest.param("AcceptanceTarget", EXPERT_OR_COORDINATOR, id="acceptance targets of a model"),
    ],
)
def test_the_matrix_names_who_signs_each_configuration_of_qa_0(kind: str, authors: Callers) -> None:
    assert EXPECTED_AUTHORS[kind] == authors


def test_the_matrix_holds_a_row_for_every_record_type_that_an_operation_writes() -> None:
    assert EXPECTED_AUTHORS.keys() == WRITERS.keys()
