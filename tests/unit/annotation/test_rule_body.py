"""A version of the consensus rule reads back from its record's body exactly (D-1044)."""

import math
import uuid
from typing import Final

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pacha.annotation.consensus.rule import MILLIONTHS, fixed_points
from pacha.annotation.defaults import DEFAULT_RULE, RULE_PARAMETERS
from pacha.annotation.domain import ConsensusRule
from pacha.annotation.rule_records import read_version
from pacha.shared_kernel.dtos import NumberFieldLimits, RuleParameters, SpeciesThreat
from pacha.shared_kernel.enumerations import ThreatCategory
from pacha.shared_kernel.identifiers import (
    ObservationFieldId,
    OrganisationId,
    PersonId,
    RecordId,
    RuleVersionNumber,
    SpeciesId,
)
from pacha.shared_kernel.records import Record
from tests.support.annotation import KEY
from tests.support.clock import START
from tests.support.rule_contract import bare_parameters

ORGANISATION: Final = OrganisationId(uuid.UUID(int=3))
COORDINATOR: Final = PersonId(uuid.UUID(int=1))
FIRST: Final = ConsensusRule(
    id=RecordId(uuid.UUID(int=8)),
    number=RuleVersionNumber(1),
    organisation=ORGANISATION,
    signed_by=COORDINATOR,
    signed_at=START,
    values=DEFAULT_RULE,
)
TAPIR: Final = SpeciesId(uuid.UUID(int=11))
BY_HAND: Final = SpeciesId(uuid.UUID(int=12))


def _record(version: ConsensusRule) -> Record:
    return Record(
        identifier=version.id,
        type=ConsensusRule.record_type,
        version=1,
        author=version.signed_by,
        key=KEY,
        time=version.signed_at,
        superseded_record=None,
        body=version.body(),
    )


@given(
    millionths=st.integers(min_value=0, max_value=1_472_219),
    drift=st.floats(min_value=-4e-7, max_value=4e-7),
    highest=st.one_of(st.just(math.inf), st.floats(min_value=1, max_value=1e6)),
)
def test_a_version_s_body_reads_back_the_same_version_and_the_same_millionths(
    millionths: int, drift: float, highest: float
) -> None:
    # She types a vote that lies within half a millionth of a whole millionth of a point.
    parameters = RuleParameters(
        **{name: getattr(DEFAULT_RULE, name) for name in RULE_PARAMETERS},
        number_field_limits=(
            NumberFieldLimits(
                field=ObservationFieldId(uuid.UUID(int=9)),
                range_low=0.0,
                range_high=highest,
                tolerance=0.5,
            ),
        ),
        restricted_field_agreements=(),
        accepted_ranks=(),
        threat_categories=(
            SpeciesThreat(
                species=TAPIR,
                iucn=ThreatCategory.ENDANGERED,
                national=None,
                sensitive=False,
            ),
        ),
        sensitive_species=frozenset({TAPIR, BY_HAND}),
        accepted_proposals=frozenset(),
    ).model_copy(update={"detector_blank_weight": millionths / MILLIONTHS + drift})
    version = ConsensusRule.create(ORGANISATION, COORDINATOR, START, FIRST, parameters)

    read = read_version(_record(version))

    assert read == (RuleVersionNumber(1), version)
    values = version.body()["values"]
    assert isinstance(values, dict)
    assert values["detector_blank_weight_millionths"] == millionths
    assert fixed_points(version.values.detector_blank_weight) == millionths
    assert [threat.sensitive for threat in version.settings.species] == [True, True]


@pytest.mark.parametrize("millionths", [1.39, True])
def test_a_body_whose_detector_vote_holds_no_whole_millionths_reads_as_no_version(
    millionths: float,
) -> None:
    version = ConsensusRule.create(ORGANISATION, COORDINATOR, START, FIRST, bare_parameters())
    record = _record(version)
    given = record.body["values"]
    assert isinstance(given, dict)
    values = dict(given)
    values["detector_blank_weight_millionths"] = millionths

    assert (
        read_version(record.model_copy(update={"body": {**record.body, "values": values}})) is None
    )
