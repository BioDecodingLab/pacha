"""A swap or a relocation typed by hand starts a deployment in the surveys of the one it ends.

The deployment that the visit starts carries on the station's recording, so each survey keeps
counting its nights (D-613, D-609; the planner's rule under D-1114). A deleted survey takes no new
deployment (D-228). The tests run add_visit_by_hand on the real SQLite file, and a second computer
reads the records back from a signed record file.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Final

import pytest

from pacha.field_register.tables import DeploymentRow, SurveyDeploymentsRow
from pacha.shared_kernel.dtos import NewStation, NewVisit
from pacha.shared_kernel.enumerations import DeploymentWarning, VisitAction
from pacha.shared_kernel.identifiers import DeploymentId, SurveyId
from tests.support.bus import arrival
from tests.support.field_register import (
    COORDINATOR,
    NEAR,
    RegisterWorld,
    new_deployment,
    new_visit,
    second_computer,
    through_a_record_file,
)

type VisitOf = Callable[[RegisterWorld], NewVisit]
"""Builds the visit for the computer that types it, since a swap's camera is registered there."""

VISITED: Final = dt.datetime(2026, 6, 16, 15, 0, tzinfo=dt.UTC)
LOWER_RIDGE: Final = NewStation(code="ST23", location_name="Lower ridge", coordinates=NEAR)


def _swap(world: RegisterWorld) -> NewVisit:
    """Give a swap that brings «CAM 216», registered for it on this computer."""
    return new_visit(VisitAction.SWAP, VISITED, camera_brought=world.camera("CAM 216"))


def _relocation(_world: RegisterWorld) -> NewVisit:
    """Give a relocation of the camera to a new station «ST23»."""
    return new_visit(VisitAction.RELOCATION, VISITED, new_station=LOWER_RIDGE)


VISITS: Final = pytest.mark.parametrize(
    "visit_of", [_swap, _relocation], ids=["swap", "relocation"]
)


def _surveys_of(world: RegisterWorld, deployment: DeploymentId) -> set[SurveyId]:
    """Read the surveys that the link table of association A2 gives a deployment."""
    rows = world.rows(SurveyDeploymentsRow, SurveyDeploymentsRow.deployment == str(deployment))
    return {SurveyId(uuid.UUID(row.survey)) for row in rows}


def _two_surveys(world: RegisterWorld) -> frozenset[SurveyId]:
    return frozenset({world.survey("Monitoring 2026"), world.survey("Dry season 2026")})


def _started_by(world: RegisterWorld, ended: DeploymentId, visit_of: VisitOf) -> DeploymentId:
    """Type the visit by hand on the ended deployment and give the deployment it starts."""
    visit = visit_of(world)
    before = {row.id for row in world.rows(DeploymentRow)}
    world.service.add_visit_by_hand(COORDINATOR, ended, visit)
    (started,) = [row.id for row in world.rows(DeploymentRow) if row.id not in before]
    return DeploymentId(uuid.UUID(started))


@VISITS
def test_the_visit_starts_a_deployment_in_both_surveys_of_the_one_it_ends(
    tmp_path: Path, visit_of: VisitOf
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        surveys = _two_surveys(world)
        ended = world.deployment(world.camera(), surveys)

        started = _started_by(world, ended, visit_of)

        assert _surveys_of(world, started) == surveys
        assert _surveys_of(world, ended) == surveys


@VISITS
def test_a_deployment_in_no_survey_starts_one_in_no_survey(
    tmp_path: Path, visit_of: VisitOf
) -> None:
    with RegisterWorld.open(tmp_path) as world:
        # A deployment in no survey has every night outside a survey, so UC-13 E5 warns first.
        request = new_deployment(world.camera(), frozenset()).model_copy(
            update={
                "acknowledged_warnings": frozenset({DeploymentWarning.DATES_OUTSIDE_SURVEY_PERIODS})
            }
        )
        ended = world.place(request)

        started = _started_by(world, ended, visit_of)

        assert _surveys_of(world, started) == set()


@VISITS
def test_a_second_computer_rebuilds_the_new_deployment_s_surveys_from_the_record_file(
    tmp_path: Path, visit_of: VisitOf
) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        surveys = _two_surveys(author)
        started = _started_by(author, author.deployment(author.camera(), surveys), visit_of)

        with second_computer(author, tmp_path / "reader") as (reader, _):
            assert _surveys_of(reader, started) == surveys


def test_a_survey_whose_record_has_not_arrived_keeps_its_link_across_a_swap(
    tmp_path: Path,
) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        surveys = _two_surveys(author)
        ended = author.deployment(author.camera(), surveys)
        made = through_a_record_file(list(author.outbox.waiting.made))
    with RegisterWorld.open(tmp_path / "reader") as reader:
        # The surveys' own records travel in another computer's file, which has not arrived, so
        # the reader holds the links from the deployment's record alone (D-609).
        early = [record for record in made if not record.type.startswith("Survey")]
        reader.outbox.waiting.history.land(*[arrival(r, m) for m, r in enumerate(early)])
        reader.outbox.bus.catch_up()

        started = _started_by(reader, ended, _swap)

        assert _surveys_of(reader, started) == surveys


@VISITS
def test_a_deleted_survey_takes_no_new_deployment_and_keeps_the_ended_one(
    tmp_path: Path, visit_of: VisitOf
) -> None:
    with RegisterWorld.open(tmp_path / "author") as author:
        monitoring = author.survey("Monitoring 2026")
        dry_season = author.survey("Dry season 2026")
        ended = author.deployment(author.camera(), frozenset({monitoring, dry_season}))
        author.service.delete_survey(COORDINATOR, dry_season, warning_confirmed=True)

        started = _started_by(author, ended, visit_of)

        # A deleted survey takes no new work, and its restore brings back only the deployments
        # it held at its deletion (D-228, D-608, UC-35 E2).
        assert _surveys_of(author, started) == {monitoring}
        assert _surveys_of(author, ended) == {monitoring, dry_season}
        with second_computer(author, tmp_path / "reader") as (reader, _):
            assert _surveys_of(reader, started) == {monitoring}
