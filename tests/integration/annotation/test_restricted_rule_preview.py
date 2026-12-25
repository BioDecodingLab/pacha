"""Integration test of a rule preview over a restricted field (UC-37 main.2, D-955)."""

from pathlib import Path

from pacha.annotation.consensus.field_states import FieldStates
from pacha.annotation.defaults import FieldRole
from pacha.shared_kernel.dtos import RestrictedFieldAgreement
from pacha.shared_kernel.identifiers import ObservationFieldId, SequenceId
from tests.support.annotation import PartitionWorld
from tests.support.review_votes import keep_from_annotators
from tests.support.rule_contract import bare_parameters
from tests.support.rule_fields import AnsweredFields


def test_a_restricted_field_leaves_final_under_a_higher_number_of_agreeing_answers(
    tmp_path: Path,
) -> None:
    with PartitionWorld.open(tmp_path) as world:
        organisation = AnsweredFields.found(world)
        one = organisation.answered(1)
        species = organisation.rule.field(FieldRole.SPECIES)
        keep_from_annotators(organisation.world, organisation.row(one))
        with organisation.world.own.transaction() as connection:
            FieldStates(connection, None).derive(organisation.row(one))

        def leaving(agreeing: int) -> set[tuple[SequenceId, ObservationFieldId]]:
            asked = RestrictedFieldAgreement(field=species, agreeing_answers=agreeing)
            preview = organisation.world.service.get_rule_preview(
                organisation.rule.coordinator, bare_parameters(restricted_field_agreements=(asked,))
            )
            return {(each.sequence, each.field) for each in preview.effect.leaving_final}

        assert (leaving(1), leaving(2)) == (set(), {(one, species)})
