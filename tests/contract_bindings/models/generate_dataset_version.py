"""The contract binding of generate_dataset_version: a practitioner saves a line's first version.

The scope holds twelve equal stations, so the split is fair and the draw holds back three of them.
The plain call draws afresh, with a period, a cap, a left-out medium and a decision, so each guard
of the fresh draw holds. A second arrangement extends a version after the organisation changed its
settings, so the guards of an extension hold and the version must take its parent's settings.
"""

import dataclasses
import json
import uuid
from collections.abc import Callable
from typing import Final

from pacha.models.datasets import GROUPS, DatasetSettings, scope_key, seed_of
from pacha.shared_kernel.dtos import CategoryDecision, CategoryRef, DatasetRequest
from pacha.shared_kernel.enumerations import CategoryAction, EvidenceLevel, PeopleMediaChoice
from pacha.shared_kernel.identifiers import DatasetVersionId, RetrainingRequestId
from tests.contract_bindings.models.table import Arguments, Binding, Reading, opener
from tests.support.datasets import (
    DETECTOR,
    LEFT_OUT,
    MONITORING,
    cap,
    category,
    medium_id,
    request,
    scope,
)
from tests.support.models import ORGANISATION, PRACTITIONER, SPECIES, ModelsWorld

_LINE = "highland-2026"
_CAP = 40
_HASH_LENGTH = 64
_SEQUENCES_DRAWN = 4120
_DECISION = CategoryDecision(
    category=CategoryRef(field=SPECIES, value=str(category(2))),
    action=CategoryAction.DROP,
    training_crop_cap=None,
)


def _plain(world: ModelsWorld) -> Arguments:
    world.sources.content = scope(categories=(1, 2))
    asked = request(
        scope=request().scope.model_copy(update={"period": MONITORING}),
        decisions=frozenset({cap(_CAP), _DECISION}),
        left_out_media=frozenset({medium_id(1, 0)}),
    )
    return {"member": PRACTITIONER, "request": asked, "line_name": _LINE}


def _extension(world: ModelsWorld) -> Arguments:
    world.sources.content = scope(categories=(1, 2))
    world.service.generate_dataset_version(PRACTITIONER, request(), _LINE)
    (parent,) = world.rows("SELECT id FROM dataset_version")
    # The organisation changes its settings after the parent, which the child must not take.
    world.sources.dataset_settings = DatasetSettings(
        frames_per_second=2.0, crops_per_track=20, test_share=0.25
    )
    asked = request(
        parent_version=DatasetVersionId(uuid.UUID(str(parent[0]))),
        retraining_request=RetrainingRequestId(uuid.uuid4()),
    )
    return {"member": PRACTITIONER, "request": asked, "line_name": None}


def _taken(world: ModelsWorld) -> Arguments:
    arguments = _plain(world)
    world.service.generate_dataset_version(PRACTITIONER, request(), _LINE)
    return arguments


def _models_only(world: ModelsWorld) -> Arguments:
    arguments = _plain(world)
    return {**arguments, "request": request(evidence_level=EvidenceLevel.MODELS_ONLY)}


def _asked(args: Arguments) -> DatasetRequest:
    asked = args["request"]
    assert isinstance(asked, DatasetRequest)  # Every arrangement of this binding passes one.
    return asked


def _version(world: ModelsWorld) -> dict[str, object]:
    """Read the newest version's row by column name."""
    columns = [str(r[1]) for r in world.rows("PRAGMA table_info(dataset_version)")]
    row = world.rows("SELECT * FROM dataset_version ORDER BY saved_at DESC, number DESC LIMIT 1")[0]
    return dict(zip(columns, row, strict=True))


_COUNTS: Final = {
    "lines": "SELECT COUNT(*) FROM line_of_versions",
    "versions": "SELECT COUNT(*) FROM dataset_version",
    "detectors": "SELECT COUNT(*) FROM detector_use",
}
_PARTS: Final = {
    "placements": (
        'SELECT station, "group", draw_order FROM station_placement WHERE dataset_version = ?'
    ),
    "fields": "SELECT field, is_target FROM carried_field WHERE dataset_version = ?",
    "media": "SELECT medium, station_when_saved FROM held_medium WHERE dataset_version = ?",
    "left out": "SELECT medium, reason FROM excluded_medium WHERE dataset_version = ?",
    "decisions": "SELECT category, action FROM category_decision WHERE dataset_version = ?",
    "threshold": "SELECT detection_threshold FROM detector_use WHERE dataset_version = ?",
    "sequences": "SELECT sequences_drawn FROM detector_use WHERE dataset_version = ?",
    "detector": "SELECT detector FROM detector_use WHERE dataset_version = ?",
}


def _count(world: ModelsWorld, what: str) -> int:
    return int(str(world.rows(_COUNTS[what])[0][0]))


def _rows_of(world: ModelsWorld, part: str) -> set[tuple[object, ...]]:
    """Read the rows of one part of the newest version."""
    return set(world.rows(_PARTS[part], _version(world)["id"]))


def _settings(world: ModelsWorld, args: Arguments) -> DatasetSettings:
    """Give the settings that the version must take: its parent's, else the organisation's."""
    parent = _asked(args).parent_version
    settings = world.sources.dataset_settings
    if parent is None:
        return settings
    found = world.rows(
        "SELECT frames_per_second, crops_per_track, test_share FROM dataset_version WHERE id = ?",
        str(parent),
    )[0]
    return dataclasses.replace(
        settings,
        frames_per_second=float(str(found[0])),
        crops_per_track=int(str(found[1])),
        test_share=float(str(found[2])),
    )


def _is(column: str, expected: Callable[[ModelsWorld, Arguments], object]) -> Reading:
    """Read that a column of the newest version holds what the contract says."""
    return lambda world, args: _version(world)[column] == expected(world, args)


def _seed(world: ModelsWorld, args: Arguments) -> bool:
    parent = _asked(args).parent_version
    if parent is not None:
        found = world.rows("SELECT seed FROM dataset_version WHERE id = ?", str(parent))
        return _version(world)["seed"] == found[0][0]
    settings = world.sources.dataset_settings
    return _version(world)["seed"] == seed_of(scope_key(_asked(args)), settings, 1)


def _period(world: ModelsWorld, args: Arguments) -> bool:
    stored = _version(world)["scope_period"]
    period = _asked(args).scope.period
    assert period is not None  # The plain request gives the period.
    return isinstance(stored, str) and json.loads(stored) == {
        "start": str(period.start),
        "end": str(period.end),
    }


def _placements(world: ModelsWorld, _args: Arguments) -> bool:
    rows = _rows_of(world, "placements")
    stations = {str(c.station) for c in world.sources.content.stations}
    return {r[0] for r in rows} == stations and all(
        1 <= int(str(r[1])) <= GROUPS and int(str(r[2])) >= 1 for r in rows
    )


def _carried(world: ModelsWorld, args: Arguments) -> bool:
    targets = {str(f) for f in _asked(args).target_fields}
    rides = {str(f) for f in world.sources.content.carried_fields} - targets
    expected = {(f, 1) for f in targets} | {(f, 0) for f in rides}
    return _rows_of(world, "fields") == expected


def _held(world: ModelsWorld, args: Arguments) -> bool:
    left = {str(m) for m in _asked(args).left_out_media}
    expected = {
        (str(medium), str(content.station))
        for content in world.sources.content.stations
        for medium in content.media
        if str(medium) not in left
    }
    return _rows_of(world, "media") == expected


def _left_out(world: ModelsWorld, args: Arguments) -> bool:
    left = {str(m) for m in _asked(args).left_out_media}
    return _rows_of(world, "left out") == {(medium, LEFT_OUT.value) for medium in left}


def _decisions(world: ModelsWorld, args: Arguments) -> bool:
    expected = {(d.category.value, d.action.value) for d in _asked(args).decisions}
    return _rows_of(world, "decisions") == expected


def _detector(part: str, expected: object) -> Reading:
    return lambda world, _args: _rows_of(world, part) == {(expected,)}


def _answers(world: ModelsWorld, _args: Arguments) -> bool:
    stored: list[str] = json.loads(str(_version(world)["observations"]))
    # The plain request asks for Final fields only, and every fact that the scope arranges is one.
    answers = (fact.answer for c in world.sources.content.stations for fact in c.facts)
    return stored == sorted(str(answer) for answer in answers)


def _own(name: str) -> Callable[[ModelsWorld, Arguments], object]:
    return lambda world, args: getattr(_settings(world, args), name)


def _time_ok(world: ModelsWorld, _args: Arguments) -> bool:
    return str(_version(world)["saved_at"]) <= world.clock.now().isoformat()


open_world = opener(
    Binding(
        plain=_plain,
        arranged={
            "X1": _taken,
            "X2": _models_only,
            **dict.fromkeys(("Q11", "Q12", "Q13", "Q19", "Q20"), _extension),
        },
        meets={
            "P1": lambda world, args: world.holds_role(args["member"], "MLPractitioner"),
            "P2": lambda _world, _args: True,  # The fake scope names nothing that does not exist.
            # The contract states the rule twice: as P3 and as the exception X2, which must fire
            # where P3 fails (s12.4, p. 226). The call that arranges X2 therefore breaks P3 on
            # purpose, and this reading cannot hold there, so it reads the one fact that stays
            # true: the request names a level.
            "P3": lambda _world, args: _asked(args).evidence_level is not None,
            "P4": lambda _world, args: (
                _asked(args).parent_version is not None or args["line_name"] is not None
            ),
        },
        holds={
            "Q1": lambda world, _args: _count(world, "lines") == 1,
            "Q2": lambda world, args: (
                world.rows("SELECT name FROM line_of_versions") == [(args["line_name"],)]
            ),
            "Q3": lambda world, _args: (
                world.rows("SELECT organisation FROM line_of_versions") == [(str(ORGANISATION),)]
            ),
            "Q4": lambda world, _args: _count(world, "versions") >= 1,
            "Q5": lambda world, _args: bool(
                world.rows(
                    "SELECT 1 FROM dataset_version JOIN line_of_versions"
                    " ON line = line_of_versions.id"
                )
            ),
            "Q6": lambda world, _args: _version(world)["number"] == _count(world, "versions"),
            "Q7": _time_ok,
            "Q8": lambda world, _args: len(str(_version(world)["hash"])) == _HASH_LENGTH,
            "Q9": _seed,
            "Q10": _is("evidence_level", lambda _w, a: _asked(a).evidence_level.value),
            "Q11": _is("frames_per_second", _own("frames_per_second")),
            "Q12": _is("crops_per_track", _own("crops_per_track")),
            "Q13": _is("test_share", _own("test_share")),
            "Q14": _is(
                "minimum_held_back_stations",
                lambda w, _a: w.sources.dataset_settings.minimum_held_back_stations,
            ),
            "Q15": _is(
                "people_media_included",
                lambda _w, a: int(_asked(a).people_media is PeopleMediaChoice.INCLUDE),
            ),
            "Q16": _period,
            "Q17": _is("training_crop_cap", lambda _w, _a: _CAP),
            "Q18": _is("generated_by", lambda _w, a: str(a["member"])),
            "Q19": _is("parent", lambda _w, a: str(_asked(a).parent_version)),
            "Q20": _is("retraining_request", lambda _w, a: str(_asked(a).retraining_request)),
            "Q21": _answers,
            "Q22": _carried,
            "Q23": _placements,
            "Q24": _held,
            "Q25": _left_out,
            "Q26": _decisions,
            "Q27": lambda world, _args: _count(world, "detectors") == 1,
            "Q28": _detector("threshold", 0.2),
            "Q29": _detector("sequences", _SEQUENCES_DRAWN),
            "Q30": lambda world, _args: _count(world, "detectors") == 1,
            "Q31": _detector("detector", str(DETECTOR)),
        },
        accepting=True,
    )
)
