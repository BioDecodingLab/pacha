"""The survey commands on the real SQLite file and record file: their rules and their records.

Each test drives the service of a RegisterWorld, whose rows follow from the records that the
commands append (D-1056). The scene's survey «Monitoring 2026» groups an open deployment placed
on 15 May 2026, and the world's clock stands at 19 October 2026, so the survey counts 157
trap-nights. The last tests hand records twice, write them into a signed record file, and let two
computers exchange them (QA-4, C52 of D-1079).
"""

import datetime as dt
from pathlib import Path

import pytest

from pacha.field_register.domain import Survey
from pacha.field_register.errors import (
    PeriodEndsBeforeStart,
    RestoreConflictUnresolved,
    RestoreUndoBlocked,
    SurveyEditedMeanwhile,
    WarningNotConfirmed,
)
from pacha.field_register.records import entity_of
from pacha.field_register.tables import ContributorRow, DeploymentRow, SurveyRow
from pacha.shared_kernel.dtos import ContributorEntry, NewVisit, Period
from pacha.shared_kernel.enumerations import ContributorKind, SamplingDesign, VisitAction
from pacha.shared_kernel.files import Module, own_file_path
from pacha.shared_kernel.identifiers import DeploymentId
from pacha.shared_kernel.records import Record
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import OwnerFile
from tests.contract_bindings.field_register.surveys import (
    EXPERT,
    changes,
    contributors,
    deleted,
    grouped_by,
    name_fix,
    new_survey,
    restored,
    scene,
    survey_row,
)
from tests.support.bus import arrival
from tests.support.field_register import (
    ANNOTATOR,
    COORDINATOR,
    RegisterWorld,
    new_visit,
    second_computer,
)

FROM_1_JUNE = Period(start=dt.date(2026, 6, 1), end=dt.date(2026, 12, 31))
FROM_15_JUNE = Period(start=dt.date(2026, 6, 15), end=dt.date(2026, 12, 31))
TYPED = ContributorEntry(member=None, typed_name="Ivo Rand", typed_kind=None, role="field")


def _found_off_on_15_june(world: RegisterWorld, deployment: DeploymentId) -> None:
    """Record a revision that finds the camera off, so 15 May to 14 June count no work."""
    visit = new_visit(VisitAction.REVISION, dt.datetime(2026, 6, 15, 15, tzinfo=dt.UTC))
    world.service.add_visit_by_hand(
        COORDINATOR, deployment, visit.model_copy(update={"camera_on": False})
    )


def _mark_deleted(world: RegisterWorld, deployment: DeploymentId) -> None:
    """Mark a deployment deleted as its record would; delete_deployment waits for its task."""
    with world.own.bound():
        gone = DeploymentRow.id == str(deployment)
        DeploymentRow.update(deleted_at="2026-10-01T00:00:00+00:00").where(gone).execute()


def test_a_change_that_repeats_the_survey_s_own_name_saves(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        same_name = changes(name="Monitoring 2026", design=SamplingDesign.TARGETED)

        world.service.update_survey(
            COORDINATOR, arranged.survey, same_name, warning_confirmed=False
        )

        row = survey_row(world, arranged.survey)
        assert (row.name, row.sampling_design) == ("Monitoring 2026", SamplingDesign.TARGETED.value)


def test_a_period_of_one_day_saves(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        one_day = changes(period=Period(start=dt.date(2026, 6, 1), end=dt.date(2026, 6, 1)))

        world.service.update_survey(COORDINATOR, arranged.survey, one_day, warning_confirmed=True)

        with world.own.bound():
            saved = entity_of(Survey, survey_row(world, arranged.survey)).period
        assert saved == Interval(dt.date(2026, 6, 1), dt.date(2026, 6, 1))


def test_a_period_that_ends_the_day_before_it_starts_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        backwards = changes(period=Period(start=dt.date(2026, 6, 1), end=dt.date(2026, 5, 31)))

        with pytest.raises(PeriodEndsBeforeStart, match="2026-05-31"):
            world.service.update_survey(
                COORDINATOR, arranged.survey, backwards, warning_confirmed=True
            )


def test_an_added_deployment_keeps_the_other_surveys_it_belongs_to(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        added = changes(deployments_to_add=frozenset({arranged.elsewhere}))

        world.service.update_survey(COORDINATOR, arranged.survey, added, warning_confirmed=True)

        assert str(arranged.elsewhere) in grouped_by(world, arranged.other)
        assert grouped_by(world, arranged.survey) == {
            str(arranged.grouped),
            str(arranged.elsewhere),
        }


def test_a_removal_keeps_a_deployment_that_joined_the_survey_after_the_record_she_read(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        joined = world.deployment(world.camera("CAM 209"), frozenset({arranged.survey}))
        removal = changes(deployments_to_remove=frozenset({arranged.grouped}))

        world.service.update_survey(COORDINATOR, arranged.survey, removal, warning_confirmed=True)

        assert grouped_by(world, arranged.survey) == {str(joined)}


def test_a_removed_deployment_keeps_the_other_surveys_it_belongs_to(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        both = world.deployment(
            world.camera("CAM 209"), frozenset({arranged.survey, arranged.other})
        )
        removal = changes(deployments_to_remove=frozenset({both}))

        world.service.update_survey(COORDINATOR, arranged.survey, removal, warning_confirmed=True)

        assert grouped_by(world, arranged.survey) == {str(arranged.grouped)}
        assert grouped_by(world, arranged.other) == {str(arranged.elsewhere), str(both)}


def test_an_added_deployment_that_raises_the_nights_waits_for_her_confirmation(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        added = changes(deployments_to_add=frozenset({arranged.elsewhere}))

        with pytest.raises(WarningNotConfirmed, match="157 to 314"):
            world.service.update_survey(
                COORDINATOR, arranged.survey, added, warning_confirmed=False
            )


def test_a_deleted_deployment_counts_no_nights_before_or_after_a_change(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        gone = world.deployment(world.camera("CAM 209"), frozenset({arranged.survey}))
        _mark_deleted(world, gone)

        with pytest.raises(WarningNotConfirmed, match="157 to 140"):
            world.service.update_survey(
                COORDINATOR, arranged.survey, changes(period=FROM_1_JUNE), warning_confirmed=False
            )


def test_a_period_without_work_leaves_out_only_the_nights_of_its_own_deployment(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        added = changes(deployments_to_add=frozenset({arranged.elsewhere}))
        world.service.update_survey(COORDINATOR, arranged.survey, added, warning_confirmed=True)
        _found_off_on_15_june(world, arranged.grouped)

        # CAM 207 works 126 nights and CAM 208 all 157; June 1 drops 17 nights of CAM 208 only.
        with pytest.raises(WarningNotConfirmed, match="283 to 266"):
            world.service.update_survey(
                COORDINATOR, arranged.survey, changes(period=FROM_1_JUNE), warning_confirmed=False
            )


def test_a_change_of_period_that_drops_counted_nights_waits_for_her_confirmation(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        later = changes(period=Period(start=dt.date(2026, 6, 1), end=dt.date(2026, 12, 31)))

        with pytest.raises(WarningNotConfirmed, match="157 to 140"):
            world.service.update_survey(
                COORDINATOR, arranged.survey, later, warning_confirmed=False
            )


def test_a_change_of_period_that_drops_only_nights_without_work_gives_no_warning(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        _found_off_on_15_june(world, arranged.grouped)

        world.service.update_survey(
            COORDINATOR, arranged.survey, changes(period=FROM_15_JUNE), warning_confirmed=False
        )
        one_more = changes(period=Period(start=dt.date(2026, 6, 16), end=dt.date(2026, 12, 31)))
        with pytest.raises(WarningNotConfirmed, match="126 to 125"):
            world.service.update_survey(
                COORDINATOR, arranged.survey, one_more, warning_confirmed=False
            )


def test_a_survey_that_counts_no_nights_yet_takes_deployments_without_a_warning(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        empty = new_survey(world, "Dry season 2026")
        added = changes(deployments_to_add=frozenset({arranged.grouped}))

        world.service.update_survey(COORDINATOR, empty, added, warning_confirmed=False)

        assert grouped_by(world, empty) == {str(arranged.grouped)}


def test_an_expert_changes_the_design_of_a_survey_that_counts_nights_without_a_warning(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        design = changes(design=SamplingDesign.OPPORTUNISTIC)

        world.service.update_survey(EXPERT, arranged.survey, design, warning_confirmed=False)

        row = survey_row(world, arranged.survey)
        assert row.sampling_design == SamplingDesign.OPPORTUNISTIC.value


def test_her_change_after_the_expert_s_is_refused_and_changes_nothing(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        design = changes(design=SamplingDesign.TARGETED)
        world.service.update_survey(COORDINATOR, arranged.survey, design, warning_confirmed=False)
        world.service.update_survey(EXPERT, arranged.survey, design, warning_confirmed=False)
        renamed = changes(name="Monitoring 2026 b")

        with pytest.raises(SurveyEditedMeanwhile):
            world.service.update_survey(
                COORDINATOR, arranged.survey, renamed, warning_confirmed=False
            )

        row = survey_row(world, arranged.survey)
        assert (row.name, row.sampling_design) == ("Monitoring 2026", SamplingDesign.TARGETED.value)


def test_her_change_after_the_expert_s_goes_through_once_she_opened_the_survey_by_its_name(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = scene(world).survey
        design = changes(design=SamplingDesign.TARGETED)
        world.service.get_survey(COORDINATOR, survey)
        world.service.update_survey(EXPERT, survey, design, warning_confirmed=False)

        world.service.get_survey_by_name(COORDINATOR, "Monitoring 2026")
        renamed = changes(name="Monitoring 2026 b")
        world.service.update_survey(COORDINATOR, survey, renamed, warning_confirmed=False)

        assert survey_row(world, survey).name == "Monitoring 2026 b"


def test_each_change_supersedes_the_record_that_wrote_the_survey_before(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        first = survey_row(world, arranged.survey).record

        world.service.update_survey(
            COORDINATOR, arranged.survey, changes(name="Renamed"), warning_confirmed=False
        )

        row = survey_row(world, arranged.survey)
        assert row.superseded_record == first
        assert row.record not in {None, first}


def test_a_survey_whose_only_deployment_is_deleted_leaves_without_a_warning(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        _mark_deleted(world, arranged.grouped)

        world.service.delete_survey(COORDINATOR, arranged.survey, warning_confirmed=False)

        assert survey_row(world, arranged.survey).deleted_at is not None
        assert grouped_by(world, arranged.survey) == {str(arranged.grouped)}


def test_a_restore_without_a_conflict_keeps_the_name(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = deleted(world)

        world.service.restore_survey(COORDINATOR, survey, [])

        row = survey_row(world, survey)
        assert (row.name, row.deleted_at) == ("Pilot 2024", None)


def test_a_fix_that_names_another_taken_name_leaves_the_conflict(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = deleted(world)
        new_survey(world, "Pilot 2024")
        new_survey(world, "Pilot 2024 b")

        with pytest.raises(RestoreConflictUnresolved, match="Pilot 2024 b"):
            world.service.restore_survey(COORDINATOR, survey, [name_fix("Pilot 2024 b")])


def test_a_change_of_the_survey_since_the_restore_blocks_its_undo(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = restored(world)
        design = changes(design=SamplingDesign.TARGETED)
        world.service.update_survey(COORDINATOR, survey, design, warning_confirmed=False)

        with pytest.raises(RestoreUndoBlocked):
            world.service.undo_survey_restore(COORDINATOR, survey)


def test_a_deployment_placed_in_the_survey_since_the_restore_blocks_its_undo(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = restored(world)
        world.deployment(world.camera("CAM 209"), frozenset({survey}))

        with pytest.raises(RestoreUndoBlocked):
            world.service.undo_survey_restore(COORDINATOR, survey)


def test_an_undo_runs_once(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = restored(world)
        world.service.undo_survey_restore(COORDINATOR, survey)

        with pytest.raises(LookupError, match="no restore"):
            world.service.undo_survey_restore(COORDINATOR, survey)
        assert survey_row(world, survey).last_restore is None


def test_a_replaced_contributor_stays_removed_when_its_record_for_coordinators_lands_late(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        arranged = scene(author)
        replaced = changes(contributors=(TYPED,))
        author.service.update_survey(
            COORDINATOR, arranged.survey, replaced, warning_confirmed=False
        )
        records = list(author.outbox.waiting.made)
        # The coordinators' folder delivers its files after the shared folder's.
        shared = [r for r in records if not r.type.endswith("ForCoordinators")]
        late = [r for r in records if r.type.endswith("ForCoordinators")]
        with RegisterWorld.open(tmp_path / "reader") as reader:
            _arrive(reader, shared + late)
            names = {
                row.name: row.removed_at is None
                for row in reader.rows(
                    ContributorRow, ContributorRow.survey == str(arranged.survey)
                )
            }
    assert names == {"Dara Quill": False, "Ivo Rand": True}


def test_a_second_replacement_keeps_the_time_of_the_first_removal(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        replaced = changes(contributors=(TYPED,))
        world.service.update_survey(COORDINATOR, arranged.survey, replaced, warning_confirmed=False)
        world.clock.advance(dt.timedelta(days=2))

        world.service.update_survey(COORDINATOR, arranged.survey, replaced, warning_confirmed=False)

        removed = contributors(world, arranged.survey, removed=True)
        times = sorted((row.name, row.removed_at) for row in removed)
    assert times == [
        ("Dara Quill", "2026-10-19T15:00:00.000000+00:00"),
        ("Ivo Rand", "2026-10-21T15:00:00.000000+00:00"),
    ]


def test_a_coordinator_sends_the_contributors_she_reads_back_with_one_more(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        survey = scene(world).survey
        account = ContributorEntry(member=ANNOTATOR, typed_name=None, typed_kind=None, role="lead")
        institution = ContributorEntry(
            member=None,
            typed_name="River Trust",
            typed_kind=ContributorKind.INSTITUTION,
            role="partner",
        )
        first = changes(contributors=(account, institution, TYPED))
        world.service.update_survey(COORDINATOR, survey, first, warning_confirmed=False)
        read = world.service.get_survey(COORDINATOR, survey).contributors
        kept = tuple(
            ContributorEntry(
                member=view.member,
                typed_name=None if view.is_account else view.name,
                typed_kind=None if view.is_account else view.kind,
                role=view.role,
            )
            for view in read
        )
        added = ContributorEntry(member=None, typed_name="Sol Marín", typed_kind=None, role="field")

        world.service.update_survey(
            COORDINATOR, survey, changes(contributors=(*kept, added)), warning_confirmed=False
        )

        after = world.service.get_survey(COORDINATOR, survey).contributors
    # The expected values are written out, because a comparison with what was read would pass
    # when the read itself gives a wrong member, kind or role (UC-35 main-update.1).
    assert [(view.name, view.kind, view.role, view.member) for view in after] == [
        ("Ivo Rand", ContributorKind.PERSON, "field", None),
        ("Member", ContributorKind.PERSON, "lead", ANNOTATOR),
        ("River Trust", ContributorKind.INSTITUTION, "partner", None),
        ("Sol Marín", ContributorKind.PERSON, "field", None),
    ]


def test_a_second_computer_rebuilds_the_same_surveys_from_the_record_file(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        arranged = scene(author)
        whole = changes(
            name="Monitoring 2026 b",
            contributors=(TYPED,),
            deployments_to_add=frozenset({arranged.elsewhere}),
            deployments_to_remove=frozenset({arranged.grouped}),
        )
        author.service.update_survey(COORDINATOR, arranged.survey, whole, warning_confirmed=True)
        author.service.delete_survey(COORDINATOR, arranged.other, warning_confirmed=True)
        restored(author)
        with second_computer(author, tmp_path / "reader") as (reader, read_back):
            assert _digest(tmp_path / "reader") == _digest(tmp_path / "author")
            names = sorted(row.name for row in reader.rows(SurveyRow))
            removed = contributors(reader, arranged.survey, removed=True)
        assert read_back == author.outbox.waiting.made
    assert names == ["Monitoring 2026 b", "Pilot 2024", "Pilot 2024 (restored)", "Wet season 2026"]
    assert [row.name for row in removed] == ["Dara Quill"]


def _arrive(world: RegisterWorld, records: list[Record], after: int = 0) -> None:
    """Land the records a minute apart from minute «after», and let the subscriber catch up."""
    landed = [arrival(r, after + m) for m, r in enumerate(records)]
    world.outbox.waiting.history.land(*landed)
    world.outbox.bus.catch_up()


def _digest(folder: Path) -> str:
    return OwnerFile(own_file_path(folder, Module.FIELD_REGISTER)).digest()


def test_a_survey_s_record_with_one_list_of_its_deployments_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        added = changes(deployments_to_add=frozenset({arranged.elsewhere}))
        world.service.update_survey(COORDINATOR, arranged.survey, added, warning_confirmed=True)
        (record,) = [r for r in world.outbox.waiting.made[-2:] if r.type == "Survey"]
        body = {k: v for k, v in record.body.items() if k != "removed_deployments"}
        before = world.snapshot()

        with pytest.RaisesGroup(
            pytest.RaisesExc(ValueError, match="a wrong change of its deployments")
        ):
            world.outbox.bus.hand_on_waiting([record.model_copy(update={"body": body})])
        assert world.snapshot() == before


def test_a_deployment_s_record_with_one_list_of_its_surveys_is_refused(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        world.deployment(world.camera("CAM 209"), frozenset({arranged.survey}))
        (record,) = [r for r in world.outbox.waiting.made[-4:] if r.type == "Deployment"]
        body = {k: v for k, v in record.body.items() if k != "removed_surveys"}
        before = world.snapshot()

        with pytest.RaisesGroup(
            pytest.RaisesExc(ValueError, match="a wrong change of its surveys")
        ):
            world.outbox.bus.hand_on_waiting([record.model_copy(update={"body": body})])
        assert world.snapshot() == before


def test_a_survey_s_record_that_regroups_handed_twice_changes_nothing(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        regroup = changes(
            deployments_to_add=frozenset({arranged.elsewhere}),
            deployments_to_remove=frozenset({arranged.grouped}),
        )
        world.service.update_survey(COORDINATOR, arranged.survey, regroup, warning_confirmed=True)
        (record,) = [r for r in world.outbox.waiting.made[-2:] if r.type == "Survey"]
        before = world.snapshot()

        world.outbox.bus.hand_on_waiting([record])

        assert world.snapshot() == before
        assert grouped_by(world, arranged.survey) == {str(arranged.elsewhere)}


def test_a_new_deployment_s_record_handed_twice_keeps_one_link_per_survey(tmp_path: Path) -> None:
    with RegisterWorld.open(tmp_path) as world:
        arranged = scene(world)
        both = world.deployment(
            world.camera("CAM 209"), frozenset({arranged.survey, arranged.other})
        )
        (record,) = [r for r in world.outbox.waiting.made[-4:] if r.type == "Deployment"]
        before = world.snapshot()

        world.outbox.bus.hand_on_waiting([record])

        assert world.snapshot() == before
        assert str(both) in grouped_by(world, arranged.survey) & grouped_by(world, arranged.other)


def _visit_elsewhere(
    world: RegisterWorld, deployment: DeploymentId, visit: NewVisit
) -> list[Record]:
    """Record a visit on another computer and give the records it made.

    A retrieval ends the deployment, so the visit writes the deployment's record too.
    """
    made = len(world.outbox.waiting.made)
    world.service.add_visit_by_hand(COORDINATOR, deployment, visit)
    records = list(world.outbox.waiting.made[made:])
    assert "Deployment" in {record.type for record in records}
    return records


def test_a_visit_recorded_before_her_addition_arrived_keeps_the_addition(tmp_path: Path) -> None:
    with (
        RegisterWorld.open(tmp_path / "hers") as hers,
        RegisterWorld.open(tmp_path / "other") as other,
    ):
        arranged = scene(hers)
        first = list(hers.outbox.waiting.made)
        _arrive(hers, first)
        _arrive(other, first)
        added = changes(deployments_to_add=frozenset({arranged.elsewhere}))
        hers.service.update_survey(COORDINATOR, arranged.survey, added, warning_confirmed=True)
        change = list(hers.outbox.waiting.made[len(first) :])
        # The other computer records the retrieval of CAM 208 before her change reaches it.
        retrieval = new_visit(VisitAction.RETRIEVAL, dt.datetime(2026, 10, 1, 15, tzinfo=dt.UTC))
        visit = _visit_elsewhere(other, arranged.elsewhere, retrieval)

        for world in (hers, other):
            _arrive(world, change + visit, after=len(first))

        expected = {str(arranged.grouped), str(arranged.elsewhere)}
        assert grouped_by(hers, arranged.survey) == grouped_by(other, arranged.survey) == expected
        assert str(arranged.elsewhere) in grouped_by(other, arranged.other)


def test_a_visit_recorded_before_her_removal_arrived_keeps_the_removal(tmp_path: Path) -> None:
    with (
        RegisterWorld.open(tmp_path / "hers") as hers,
        RegisterWorld.open(tmp_path / "other") as other,
    ):
        arranged = scene(hers)
        first = list(hers.outbox.waiting.made)
        _arrive(hers, first)
        _arrive(other, first)
        removal = changes(deployments_to_remove=frozenset({arranged.grouped}))
        hers.service.update_survey(COORDINATOR, arranged.survey, removal, warning_confirmed=True)
        change = list(hers.outbox.waiting.made[len(first) :])
        # The other computer records the retrieval of CAM 207 before her change reaches it.
        retrieval = new_visit(VisitAction.RETRIEVAL, dt.datetime(2026, 10, 1, 15, tzinfo=dt.UTC))
        visit = _visit_elsewhere(other, arranged.grouped, retrieval)

        for world in (hers, other):
            _arrive(world, change + visit, after=len(first))

        assert grouped_by(hers, arranged.survey) == grouped_by(other, arranged.survey) == set()
