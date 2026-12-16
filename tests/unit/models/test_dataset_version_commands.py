"""The commands that generate, begin, abandon and delete a dataset version, one test for each rule.

Each test arranges a world with fakes for the other modules, acts through the service and reads
the module's own file, as the subscriber wrote it from the records (UC-08 main.4, V1, V3, V4).
"""

import dataclasses
import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from pacha.models.datasets import (
    DatasetDraft,
    DatasetSettings,
    LineId,
    MediumAt,
    Placement,
    UnitKey,
    draft_of,
    draw_split,
)
from pacha.models.errors import (
    DatasetVersionInUse,
    DatasetVersionNotYours,
    EvidenceLevelModelsOnly,
    LineNameTaken,
)
from pacha.models.version_records import VersionPlan, new_version_body
from pacha.shared_kernel.dtos import DatasetRequest
from pacha.shared_kernel.enumerations import (
    CategoryAction,
    EvidenceLevel,
    FieldState,
    MediaExclusionReason,
    PeopleMediaChoice,
)
from pacha.shared_kernel.errors import InvalidInputError
from pacha.shared_kernel.identifiers import (
    DatasetVersionId,
    ObservationFieldId,
    ObservationId,
    RetrainingRequestId,
)
from pacha.shared_kernel.records import Verdict
from pacha.shared_kernel.values import Fingerprint
from tests.support.datasets import cap, generate, medium_id, request, scope, station, station_id
from tests.support.models import COLLEAGUE, COORDINATOR, PRACTITIONER, ModelsWorld


@pytest.fixture
def world(tmp_path: Path) -> Iterator[ModelsWorld]:
    """A world whose cloud store accepts each act at once, with a fair scope of twelve stations."""
    with ModelsWorld.open(tmp_path, accepting=True) as opened:
        opened.sources.content = scope()
        yield opened


def _one(world: ModelsWorld, query: str, *parameters: object) -> tuple[object, ...]:
    (row,) = world.rows(query, *parameters)
    return row


def test_a_version_drawn_afresh_starts_a_line_and_counts_from_v1(world: ModelsWorld) -> None:
    version = generate(world, line_name="highland-2026")

    name, number, parent = _one(
        world, "SELECT name, number, parent FROM dataset_version WHERE id = ?", str(version)
    )
    assert (name, number, parent) == ("highland-2026-v1", 1, None)
    assert _one(world, "SELECT name FROM line_of_versions") == ("highland-2026",)
    assert [r.type for r in world.outbox.waiting.made] == ["LineOfVersions", "DatasetVersion"]


def test_the_version_holds_back_whole_stations_and_every_station_has_one_place(
    world: ModelsWorld,
) -> None:
    generate(world)

    placed = world.rows('SELECT station, "group" FROM station_placement')
    held = _one(world, 'SELECT COUNT(*) FROM station_placement WHERE "group" = 1')
    media = _one(world, "SELECT COUNT(*) FROM held_medium")

    assert len(placed) == len({p[0] for p in placed}) == 12
    assert held == (3,)  # About a fifth of 120 tracks, in whole stations of ten.
    assert media == (24,)  # Every medium of the scope, each with the station it stood at.


def test_a_second_line_on_the_same_scope_draws_from_an_order_of_its_own(world: ModelsWorld) -> None:
    first = generate(world, line_name="highland-2026")
    second = generate(world, line_name="summit-2026")

    seeds = {str(v): s for v, s in world.rows("SELECT id, seed FROM dataset_version")}
    numbers = world.rows("SELECT name, number_on_scope FROM line_of_versions ORDER BY name")

    assert seeds[str(first)] != seeds[str(second)]
    assert numbers == [("highland-2026", 1), ("summit-2026", 2)]


def test_a_version_that_extends_another_joins_its_line_and_keeps_its_test_stations(
    world: ModelsWorld,
) -> None:
    parent = generate(world)
    held = world.rows('SELECT station FROM station_placement WHERE "group" = 1')
    world.sources.dataset_settings = dataclasses.replace(
        DatasetSettings(), frames_per_second=2.0, test_share=0.25
    )

    child = generate(world, line_name=None, parent_version=parent)

    name, number, fps, share = _one(
        world,
        "SELECT name, number, frames_per_second, test_share FROM dataset_version WHERE id = ?",
        str(child),
    )
    assert (name, number, fps, share) == ("highland-2026-v2", 2, 1.0, 0.2)
    assert _one(world, "SELECT COUNT(*) FROM line_of_versions") == (1,)
    kept = world.rows(
        'SELECT station FROM station_placement WHERE "group" = 1 AND dataset_version = ?',
        str(child),
    )
    assert set(kept) == set(held)


def test_a_new_station_that_shares_a_unit_follows_its_unit_mate_and_the_record_says_so(
    world: ModelsWorld,
) -> None:
    stations = (station(1, unit=UnitKey("stream")), *scope().stations[1:])
    parent = generate(world, content=dataclasses.replace(scope(), stations=stations))
    grown = dataclasses.replace(scope(), stations=(*stations, station(13, unit=UnitKey("stream"))))

    child = generate(world, line_name=None, parent_version=parent, content=grown)
    grandchild = generate(world, line_name=None, parent_version=child, content=grown)

    placement = (
        'SELECT p."group", f."group", f.station FROM station_placement AS p'
        " JOIN station_placement AS f ON f.id = p.follows"
        " WHERE p.dataset_version = ? AND p.station = ?"
    )
    followers = (
        "SELECT COUNT(*) FROM station_placement WHERE dataset_version = ? AND follows IS NOT NULL"
    )
    for version in (child, grandchild):  # The grandchild keeps what its parent recorded.
        own_group, mate_group, mate = _one(world, placement, str(version), str(station_id(13)))
        assert own_group == mate_group
        assert mate == str(station_id(1))
        assert _one(world, followers, str(version)) == (1,)
    assert _one(world, followers, str(parent)) == (0,)


def test_the_version_holds_only_the_answers_that_meet_the_evidence_level(
    world: ModelsWorld,
) -> None:
    open_answer = dataclasses.replace(
        station(1).facts[0], state=FieldState.OPEN, answer=ObservationId(uuid.UUID(int=77))
    )
    stations = [dataclasses.replace(station(1), facts=(open_answer,)), *scope().stations[1:]]
    content = dataclasses.replace(scope(), stations=tuple(stations))

    final_only = generate(world, content=content, line_name="first")
    every_answer = generate(
        world, content=content, line_name="second", evidence_level=EvidenceLevel.EVERY_HUMAN_ANSWER
    )

    held = "SELECT observations FROM dataset_version WHERE id = ?"
    assert str(open_answer.answer) not in str(_one(world, held, str(final_only))[0])
    assert str(open_answer.answer) in str(_one(world, held, str(every_answer))[0])


def test_a_line_name_that_exists_is_refused_and_nothing_is_recorded(world: ModelsWorld) -> None:
    generate(world, line_name="highland-2026")
    before = world.snapshot()

    with pytest.raises(LineNameTaken):
        world.service.generate_dataset_version(PRACTITIONER, request(), "highland-2026")

    assert world.snapshot() == before


def test_the_evidence_level_models_only_is_refused(world: ModelsWorld) -> None:
    asked = request(evidence_level=EvidenceLevel.MODELS_ONLY)

    with pytest.raises(EvidenceLevelModelsOnly):
        world.service.generate_dataset_version(PRACTITIONER, asked, "highland-2026")

    assert world.rows("SELECT 1 FROM dataset_version") == []


def test_a_version_drawn_afresh_needs_the_name_of_its_line(world: ModelsWorld) -> None:
    with pytest.raises(InvalidInputError, match="name of its new line"):
        world.service.generate_dataset_version(PRACTITIONER, request(), None)


def test_a_scope_without_a_fair_split_is_saved_with_no_held_back_station(
    world: ModelsWorld,
) -> None:
    generate(world, content=scope(2))

    assert world.rows("SELECT 1 FROM station_placement") == []
    assert _one(world, "SELECT has_test_stations FROM dataset_version") == (0,)


def test_the_cap_and_the_media_left_out_are_kept_with_their_reasons(world: ModelsWorld) -> None:
    left = medium_id(1, 0)

    generate(world, decisions=frozenset({cap(40)}), left_out_media=frozenset({left}))

    assert _one(world, "SELECT training_crop_cap FROM dataset_version") == (40,)
    assert world.rows("SELECT medium, reason FROM excluded_medium") == [
        (str(left), "near-identical copy")
    ]
    assert world.rows("SELECT 1 FROM held_medium WHERE medium = ?", str(left)) == []


@dataclasses.dataclass(frozen=True)
class _Manifested:
    """The three things that a version's manifest reads: the request, the draw and the plan."""

    asked: DatasetRequest
    draft: DatasetDraft
    plan: VersionPlan

    @property
    def hash(self) -> Fingerprint:
        """The hash that the version's record carries."""
        return new_version_body(self.asked, self.draft, self.plan).hash


def _manifested() -> _Manifested:
    """Build a version with a cap, a medium left out and a draw of twelve stations."""
    asked = request(decisions=frozenset({cap(40)}), left_out_media=frozenset({medium_id(1, 0)}))
    content = scope()
    return _Manifested(
        asked=asked,
        draft=draft_of(asked, content, draw_split(content.stations, DatasetSettings(), 7)),
        plan=VersionPlan(
            id=DatasetVersionId(uuid.UUID(int=500)),
            line=LineId(uuid.UUID(int=501)),
            line_name="highland-2026",
            number=1,
            saved_at=dt.datetime(2026, 11, 1, tzinfo=dt.UTC),
            settings=DatasetSettings(),
            generated_by=PRACTITIONER,
        ),
    )


_Change = Callable[[_Manifested], _Manifested]


def _in_request(change: Callable[[DatasetRequest], DatasetRequest]) -> _Change:
    return lambda found: dataclasses.replace(found, asked=change(found.asked))


def _in_draft(change: Callable[[DatasetDraft], DatasetDraft]) -> _Change:
    return lambda found: dataclasses.replace(found, draft=change(found.draft))


def _in_settings(change: Callable[[DatasetSettings], DatasetSettings]) -> _Change:
    return lambda found: dataclasses.replace(
        found, plan=dataclasses.replace(found.plan, settings=change(found.plan.settings))
    )


def _first_placement(change: Callable[[Placement], Placement]) -> _Change:
    def changed(draft: DatasetDraft) -> DatasetDraft:
        first, *others = draft.placements
        return dataclasses.replace(draft, placements=(change(first), *others))

    return _in_draft(changed)


def _first_medium(change: Callable[[MediumAt], MediumAt]) -> _Change:
    def changed(draft: DatasetDraft) -> DatasetDraft:
        first, *others = draft.held_media
        return dataclasses.replace(draft, held_media=(change(first), *others))

    return _in_draft(changed)


_OTHER_FIELD = ObservationFieldId(uuid.UUID(int=45))

# One change for each part of the manifest. A part that drops out of the manifest leaves its case
# with an equal hash, and the test fails (Q8 of generate_dataset_version, D-629).
_CHANGES_TO_THE_MANIFEST = [
    pytest.param(
        _in_draft(
            lambda d: dataclasses.replace(d, answers=d.answers | {ObservationId(uuid.UUID(int=1))})
        ),
        id="an answer",
    ),
    pytest.param(
        _first_placement(lambda p: dataclasses.replace(p, group=p.group % 5 + 1)),
        id="the group of a station",
    ),
    pytest.param(
        _first_placement(lambda p: dataclasses.replace(p, draw_order=p.draw_order + 1)),
        id="the place of a station in the order",
    ),
    pytest.param(
        _first_placement(lambda p: dataclasses.replace(p, station=station_id(99))),
        id="the station of a placement",
    ),
    pytest.param(
        _first_placement(lambda p: dataclasses.replace(p, draw=0.5)), id="the draw of a station"
    ),
    pytest.param(
        _first_placement(lambda p: dataclasses.replace(p, follows=station_id(99))),
        id="the station that a station follows",
    ),
    pytest.param(
        _first_medium(lambda m: dataclasses.replace(m, medium=medium_id(99, 0))),
        id="a held medium",
    ),
    pytest.param(
        _first_medium(lambda m: dataclasses.replace(m, station=station_id(99))),
        id="the station of a held medium",
    ),
    pytest.param(
        _first_medium(lambda m: dataclasses.replace(m, survey=None)),
        id="the survey of a held medium",
    ),
    pytest.param(
        _in_draft(lambda d: dataclasses.replace(d, exclusions={})), id="a medium left out"
    ),
    pytest.param(
        _in_draft(
            lambda d: dataclasses.replace(
                d, exclusions={medium_id(99, 0): reason for reason in d.exclusions.values()}
            )
        ),
        id="which medium is left out",
    ),
    pytest.param(
        _in_draft(
            lambda d: dataclasses.replace(
                d, exclusions=dict.fromkeys(d.exclusions, MediaExclusionReason.SHOWS_PEOPLE)
            )
        ),
        id="the reason for a medium left out",
    ),
    pytest.param(
        _in_request(
            lambda r: r.model_copy(update={"target_fields": r.target_fields | {_OTHER_FIELD}})
        ),
        id="a target field",
    ),
    pytest.param(
        _in_draft(
            lambda d: dataclasses.replace(d, carried_fields=d.carried_fields | {_OTHER_FIELD})
        ),
        id="a carried field",
    ),
    pytest.param(
        _in_request(lambda r: r.model_copy(update={"decisions": frozenset()})), id="a decision"
    ),
    pytest.param(
        _in_request(
            lambda r: r.model_copy(
                update={
                    "decisions": frozenset(
                        d.model_copy(update={"action": CategoryAction.DROP}) for d in r.decisions
                    )
                }
            )
        ),
        id="the action of a decision",
    ),
    pytest.param(
        _in_request(lambda r: r.model_copy(update={"decisions": frozenset({cap(50)})})),
        id="the cap of a decision",
    ),
    pytest.param(
        _in_request(lambda r: r.model_copy(update={"decisions": frozenset({cap(40, species=2)})})),
        id="the category of a decision",
    ),
    pytest.param(
        _in_request(
            lambda r: r.model_copy(update={"evidence_level": EvidenceLevel.EVERY_HUMAN_ANSWER})
        ),
        id="the evidence level",
    ),
    pytest.param(
        _in_request(lambda r: r.model_copy(update={"people_media": PeopleMediaChoice.LEAVE_OUT})),
        id="the choice on media that show people",
    ),
    pytest.param(_in_draft(lambda d: dataclasses.replace(d, seed=d.seed + 1)), id="the seed"),
    pytest.param(
        _in_settings(lambda s: dataclasses.replace(s, frames_per_second=2.0)),
        id="the frames per second",
    ),
    pytest.param(
        _in_settings(lambda s: dataclasses.replace(s, crops_per_track=41)),
        id="the crops per track",
    ),
    pytest.param(
        _in_settings(lambda s: dataclasses.replace(s, test_share=0.3)), id="the share of the test"
    ),
    pytest.param(
        _in_settings(lambda s: dataclasses.replace(s, minimum_held_back_stations=4)),
        id="the minimum of held-back stations",
    ),
    pytest.param(
        _in_request(
            lambda r: r.model_copy(update={"parent_version": DatasetVersionId(uuid.UUID(int=77))})
        ),
        id="the parent version",
    ),
]


@pytest.mark.parametrize("change", _CHANGES_TO_THE_MANIFEST)
def test_a_change_to_any_part_of_the_manifest_changes_the_hash(change: _Change) -> None:
    before = _manifested()

    assert change(before).hash != before.hash


def test_the_hash_does_not_change_with_the_name_or_the_number_of_the_line() -> None:
    before = _manifested()
    renamed = dataclasses.replace(
        before, plan=dataclasses.replace(before.plan, line_name="summit-2026", number=3)
    )

    # A renumbering on arrival keeps the hash that runs and evaluations record (D-629, D-906).
    assert renamed.hash == before.hash


def test_a_refused_version_leaves_no_row_of_it_or_of_its_parts(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path) as world:
        world.sources.content = scope()
        world.service.generate_dataset_version(PRACTITIONER, request(), "highland-2026")
        world.arrive(Verdict.NOT_COUNTED)

        for query in (
            "SELECT 1 FROM dataset_version",
            "SELECT 1 FROM line_of_versions",
            "SELECT 1 FROM station_placement",
            "SELECT 1 FROM held_medium",
        ):
            assert world.rows(query) == []


def test_a_second_handing_of_the_same_records_changes_nothing(world: ModelsWorld) -> None:
    generate(world)
    before = world.snapshot()

    world.outbox.bus.catch_up()
    world.arrive()

    assert world.snapshot() == before


def test_a_begun_version_writes_a_record_that_an_abandon_removes(world: ModelsWorld) -> None:
    parent = generate(world)

    world.service.begin_dataset_version(PRACTITIONER, parent, RetrainingRequestId(uuid.uuid4()))
    author, began_parent = _one(world, "SELECT author, parent_version FROM begun_version")
    assert (author, began_parent) == (str(PRACTITIONER), str(parent))
    assert world.outbox.waiting.made[-1].type == "BegunVersion"


def test_an_abandon_removes_the_begun_version_of_its_person_parent_and_request(
    world: ModelsWorld,
) -> None:
    parent = generate(world)
    asked = RetrainingRequestId(uuid.uuid4())
    world.service.begin_dataset_version(PRACTITIONER, parent, asked)
    world.service.begin_dataset_version(COLLEAGUE, parent, asked)

    world.service.abandon_dataset_version(PRACTITIONER, parent, asked)

    shown = world.rows(
        "SELECT author FROM begun_version WHERE id NOT IN (SELECT begun FROM begun_removal)"
    )
    assert shown == [(str(COLLEAGUE),)]
    assert world.outbox.waiting.made[-1].type == "BegunVersionRemoval"


def test_an_abandon_with_no_begun_version_writes_nothing(world: ModelsWorld) -> None:
    before = world.snapshot()

    world.service.abandon_dataset_version(PRACTITIONER, None, None)

    assert world.snapshot() == before


def test_the_later_of_two_begun_versions_is_the_one_that_an_abandon_removes(
    world: ModelsWorld,
) -> None:
    parent = generate(world)
    world.service.begin_dataset_version(PRACTITIONER, parent, None)
    world.service.begin_dataset_version(PRACTITIONER, parent, None)
    first, second = (r[0] for r in world.rows("SELECT id FROM begun_version ORDER BY began_at"))

    world.service.abandon_dataset_version(PRACTITIONER, parent, None)

    assert world.rows("SELECT begun FROM begun_removal") == [(second,)]
    assert first != second


def test_the_author_deletes_a_version_that_nothing_uses(world: ModelsWorld) -> None:
    version = generate(world)

    world.service.delete_dataset_version(PRACTITIONER, version)

    assert world.rows("SELECT version FROM version_removal WHERE counted") == [(str(version),)]
    assert [r.type for r in world.outbox.waiting.made][-1] == "DatasetVersionRemoval"


def test_a_coordinator_deletes_the_version_of_someone_else(world: ModelsWorld) -> None:
    version = generate(world)

    world.service.delete_dataset_version(COORDINATOR, version)

    assert world.rows("SELECT 1 FROM version_removal WHERE counted") == [(1,)]


def test_a_person_who_is_neither_the_author_nor_a_coordinator_is_refused(
    world: ModelsWorld,
) -> None:
    version = generate(world)
    before = world.snapshot()

    with pytest.raises(DatasetVersionNotYours):
        world.service.delete_dataset_version(COLLEAGUE, version)

    assert world.snapshot() == before


@pytest.mark.parametrize(
    "use",
    [
        ("training_run", {"state": "Configured"}),
        ("training_run", {"state": "Finished"}),
        ("evaluation", {"state": "Running"}),
    ],
)
def test_a_version_that_a_run_or_an_evaluation_names_is_never_deleted(
    world: ModelsWorld, use: tuple[str, dict[str, str]]
) -> None:
    version = generate(world)
    table, columns = use
    world.write(table, id=str(uuid.uuid4()), dataset_version=str(version), **columns)
    before = world.snapshot()

    with pytest.raises(DatasetVersionInUse, match="in use"):
        world.service.delete_dataset_version(PRACTITIONER, version)

    assert world.snapshot() == before


def test_a_version_that_a_model_declares_or_another_version_extends_is_never_deleted(
    world: ModelsWorld,
) -> None:
    parent = generate(world)
    child = generate(world, line_name=None, parent_version=parent)
    model = world.detector()
    with world.own.transaction() as connection:
        connection.execute(
            "UPDATE model SET declared_version = ? WHERE id = ?", (str(child), str(model))
        )

    with pytest.raises(DatasetVersionInUse, match="ExtendingVersion"):
        world.service.delete_dataset_version(PRACTITIONER, parent)
    with pytest.raises(DatasetVersionInUse, match="ModelDeclaringIt"):
        world.service.delete_dataset_version(PRACTITIONER, child)


def test_a_removal_that_still_waits_removes_nothing_until_it_arrives(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=False) as world:
        world.sources.content = scope()
        version = generate(world)
        world.arrive()

        world.service.delete_dataset_version(PRACTITIONER, version)
        assert world.rows("SELECT counted FROM version_removal") == [(0,)]
        world.arrive()

        assert world.rows("SELECT counted FROM version_removal") == [(1,)]
        with pytest.raises(Exception, match="no dataset version"):
            world.service.delete_dataset_version(PRACTITIONER, version)


def test_a_removal_that_the_arrival_check_refuses_leaves_the_version(tmp_path: Path) -> None:
    with ModelsWorld.open(tmp_path, accepting=False) as world:
        world.sources.content = scope()
        version = generate(world)
        world.arrive()
        world.service.delete_dataset_version(PRACTITIONER, version)

        world.arrive(Verdict.NOT_COUNTED)

        assert world.rows("SELECT 1 FROM version_removal") == []
        world.service.delete_dataset_version(PRACTITIONER, DatasetVersionId(version))
