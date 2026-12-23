"""Threat RF-6: no record counts that its author's role excludes (D-370, D-190, UC-10 E23).

An annotator with edit rights on the shared folder writes a record of an act that only a
coordinator may make. Every other computer judges the record by its author's role at its arrival.
The first test sends one signed, stamped record file for each record type under each role, and
compares each verdict with the expected matrix by record type, which ``python -m
tools.role_matrix`` writes from the contracts and the use cases (QA-4, QA-5). The arrival check
reads a record's type, never its act, so an act that the role forbids still counts when an act
that it allows writes the same type.

Four types count from an expert although QA-0 gives a part of each to a coordinator alone:

- An observation field's record may restrict the field. Annotation judges who may change a field's
  readers, and ``test_restriction_records.py`` tests that rule (UC-43 V5).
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

from pathlib import Path
from typing import Final

import pytest

from pacha.shared_kernel.enumerations import RefusedActReason, Role
from pacha.shared_kernel.records import Verdict
from pacha.synchronisation.records import FOUNDING_RECORD
from pacha.synchronisation.writers import WRITERS
from tests.support.role_acts import (
    EXPECTED_AUTHORS,
    RECORD_TYPES,
    may_count,
    one_role_world,
)
from tools.role_matrix.use_cases import Callers

COORDINATOR_ALONE: Final = Callers(frozenset({Role.COORDINATOR}))
EXPERT_OR_COORDINATOR: Final = Callers(frozenset({Role.EXPERT, Role.COORDINATOR}))
_NO_ROLE: Final = "its author held no role that allows it when it arrived"
_SECOND_FOUNDING: Final = "the organisation was already founded when it arrived"


@pytest.mark.parametrize("role", Role)
def test_a_record_of_each_type_counts_only_under_a_role_that_may_write_it(
    tmp_path: Path, role: Role
) -> None:
    with one_role_world(tmp_path, role) as org:
        sent = {kind: org.send(kind)[0] for kind in RECORD_TYPES}

        verdicts = org.verdicts()
        listed = org.reader.service.list_refused_acts(org.olga)

    outside = {kind for kind in RECORD_TYPES if not may_count(kind, role)}
    counts = dict.fromkeys(RECORD_TYPES, (Verdict.COUNTS, None))
    refused = dict.fromkeys(outside, (Verdict.NOT_COUNTED, _NO_ROLE))
    # No role founds an organisation twice, so a second founding has a cause of its own.
    founding = {FOUNDING_RECORD: (Verdict.NOT_COUNTED, _SECOND_FOUNDING)}
    assert {kind: verdicts[record] for kind, record in sent.items()} == counts | refused | founding
    # The coordinators read each refused act in their list, among those that nobody can count.
    assert {act.record: act.reason for act in listed} == {
        sent[kind]: RefusedActReason.ACT_NOT_ALLOWED for kind in outside
    }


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
