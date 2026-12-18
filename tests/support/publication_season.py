"""An invented season in the files that an export reads: one survey, two stations, four sequences.

The files hold what the Field register, Media and Annotation would have written, arranged through
``ModuleFiles`` as the tests of the views do, so an export reads real SQLite files through real
DuckDB (D-1050, D-1057). Every name is invented (D-1082). The season holds each case that a read
of the export decides:

- The first sequence has two media, a tapir that every field reached, a count of two, two
  behaviours, a tag, a field that a coordinator restricted, and a third medium in «Papelera».
- The second sequence holds a genus at the rank at which it became Final, and a count that is
  still open.
- The third sequence holds a person, and its medium carries the mark not public.
- The fourth sequence lies at the protected station and holds no Final field and no answer, and
  its medium carries a mark that a coordinator lifted. The other three hold an answer in force.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Final

from pacha.shared_kernel.dtos import Position
from pacha.shared_kernel.enumerations import (
    AnswerState,
    CaptureMethod,
    ContributorKind,
    FeatureType,
    FieldReaders,
    FieldState,
    FileState,
    FinalKind,
    InterfaceLanguage,
    MediaKind,
    SamplingDesign,
    TrackKind,
)
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.values import Interval, MultilingualText
from tests.support.module_files import ModuleFiles

ORGANISATION: Final = uuid.UUID(int=900)
OFFSET: Final = dt.timedelta(hours=-5)
"""The offset of the Ecuadorian mainland, at which the season's cameras write their times."""
START: Final = dt.datetime(2025, 3, 1, 13, 0, tzinfo=dt.UTC)
"""08:00 on 1 March 2025 at the season's offset, the placement of both cameras."""
END: Final = dt.datetime(2025, 3, 31, 13, 0, tzinfo=dt.UTC)
"""08:00 on 31 March 2025 at the season's offset, the retrieval of both cameras."""
EAST_PLACE: Final = Position(latitude=-0.4512, longitude=-78.1406)
EAST_ROUNDED: Final = Position(latitude=-0.5, longitude=-78.1)
WEST_PLACE: Final = Position(latitude=-0.7731, longitude=-78.2967)
WEST_ROUNDED: Final = Position(latitude=-0.8, longitude=-78.3)


def _id(number: int) -> uuid.UUID:
    return uuid.UUID(int=number)


def text(spanish: str, english: str | None) -> MultilingualText:
    """Make a name in Spanish, with its English translation when it has one (D-807)."""
    translations = {} if english is None else {InterfaceLanguage.ENGLISH: english}
    return MultilingualText(spanish, InterfaceLanguage.SPANISH, translations)


def moment(day: int, second: int = 0) -> dt.datetime:
    """Give an instant of March 2025 at 09:00 of the season's offset, a few seconds in."""
    return dt.datetime(2025, 3, day, 14, 0, second, tzinfo=dt.UTC)


@dataclass(frozen=True)
class Season:  # pylint: disable=too-many-instance-attributes  # One per identifier that a test of the season names.
    """The identifiers of what ``arrange_season`` wrote.

    Attributes:
        survey: The survey, of the simple random design.
        east: The deployment at the open station.
        west: The deployment at the protected station.
        tapir: The first sequence.
        genus: The second sequence.
        person: The third sequence.
        silent: The fourth sequence, at the west deployment.
        media: The media of each sequence in the order of their moments. The first sequence's
            medium in «Papelera» is not among them.
        binned: The medium of the first sequence that lies in «Papelera».
        fields: The observation fields by their English names.
        values: The values of the lists by their English names.
    """

    survey: uuid.UUID
    east: uuid.UUID
    west: uuid.UUID
    tapir: uuid.UUID
    genus: uuid.UUID
    person: uuid.UUID
    silent: uuid.UUID
    media: dict[uuid.UUID, tuple[uuid.UUID, ...]]
    binned: uuid.UUID
    fields: dict[str, uuid.UUID]
    values: dict[str, uuid.UUID]


SEASON: Final = Season(
    survey=_id(1),
    east=_id(42),
    west=_id(41),
    tapir=_id(1001),
    genus=_id(1002),
    person=_id(1003),
    silent=_id(1004),
    media={
        _id(1001): (_id(1101), _id(1102)),
        _id(1002): (_id(1104),),
        _id(1003): (_id(1105),),
        _id(1004): (_id(1106),),
    },
    binned=_id(1103),
    fields={
        "Species": _id(2001),
        "Count": _id(2002),
        "Observation type": _id(2003),
        "Behaviour": _id(2004),
        "Coat": _id(2005),
        "Notes": _id(2006),
    },
    values={
        "Mountain tapir": _id(3001),
        "Tapir": _id(3002),
        "Person": _id(3003),
        "Walks": _id(3004),
        "Eats": _id(3005),
        "Wet": _id(3006),
        "Private note": _id(3007),
    },
)
"""The season's identifiers, which every test of the module reads the same."""


def arrange_season(files: ModuleFiles) -> Season:
    """Write the season into the files of the Field register, Media and Annotation.

    Args:
        files: The test's files.

    Returns:
        The identifiers of the season.
    """
    _register(files)
    _media(files)
    _fields(files)
    _answers(files)
    return SEASON


def _register(files: ModuleFiles) -> None:
    """Write the survey, two stations, two cameras and the two deployments."""
    register = Module.FIELD_REGISTER
    organisation = {"organisation": ORGANISATION}
    files.arrange(
        register,
        "survey",
        {
            "id": SEASON.survey,
            "name": "Monitoreo 2025",
            "code": "M25",
            "period": Interval(dt.date(2025, 3, 1), dt.date(2025, 3, 31)),
            "sampling_design": SamplingDesign.SIMPLE_RANDOM,
            **organisation,
        },
    )
    files.arrange(
        register,
        "station",
        {
            "id": _id(11),
            "code": "ST04",
            "location_name": "Quebrada alta",
            "position": EAST_PLACE,
            "generalised_position": EAST_ROUNDED,
            **organisation,
        },
        {
            "id": _id(12),
            "code": "ST09",
            "position": WEST_PLACE,
            "generalised_position": WEST_ROUNDED,
            "protected_since": START,
            "random_code": "X7Q2",
            **organisation,
        },
    )
    files.arrange(
        register,
        "contributor",
        {
            "name": "Dana Whitfield",
            "role": "principalInvestigator",
            "kind": ContributorKind.PERSON,
            "survey": SEASON.survey,
        },
    )
    files.arrange(register, "camera_make", {"id": _id(21), "name": "Acme", **organisation})
    files.arrange(
        register, "camera_model", {"id": _id(22), "name": "Trail 9", "camera_make": _id(21)}
    )
    for camera, identifier in ((_id(31), "CAM 04"), (_id(32), "CAM 09")):
        files.arrange(
            register,
            "camera",
            {
                "id": camera,
                "identifier": identifier,
                "camera_make": _id(21),
                "camera_model": _id(22),
                **organisation,
            },
        )
    # The east deployment keeps what a camera at an open station has, and the west one the other
    # facts that a package carries: a carcass with bait, a wrong clock and a longer view.
    placed: dict[uuid.UUID, dict[str, object]] = {
        SEASON.east: {"camera_heading": 90.0, "detection_distance": 15.0},
        SEASON.west: {
            "feature_type": FeatureType.CARCASS,
            "bait_use": True,
            "timestamp_issues": True,
        },
    }
    for deployment, code, station, camera in (
        (SEASON.east, "ST04_R1", _id(11), _id(31)),
        (SEASON.west, "ST09_R1", _id(12), _id(32)),
    ):
        files.arrange(
            register,
            "deployment",
            {
                "id": deployment,
                "code": code,
                "period": Interval(START, END),
                "utc_offset": OFFSET,
                "camera_delay": dt.timedelta(seconds=2),
                "camera_height": 1.2,
                "camera_tilt": 10.0,
                "station": station,
                "camera": camera,
                **placed[deployment],
            },
        )
        files.arrange(
            register, "survey_deployments", {"survey": SEASON.survey, "deployment": deployment}
        )


# The facts of a few media that differ from a plain still on an open file, so that a read of each
# column shows in a test.
_MEDIA_FACTS: Final[dict[uuid.UUID, dict[str, object]]] = {
    _id(1104): {"kind": MediaKind.CLIP},
    _id(1106): {"file_public": False},
}
_CARD_FACTS: Final[dict[uuid.UUID, dict[str, object]]] = {
    _id(1102): {"carries_gps": True},
    _id(1104): {"time_unrecoverable": True},
    _id(1105): {"capture_method": CaptureMethod.TIME_LAPSE},
}


def _media(files: ModuleFiles) -> None:
    """Write four sequences and their media, one of which lies in «Papelera»."""
    # Each entry: the medium, its sequence, its deployment, its file name, its state and its moment.
    entries = [
        (_id(1101), SEASON.tapir, SEASON.east, "IMG_0001.JPG", FileState.AVAILABLE, moment(3)),
        (_id(1102), SEASON.tapir, SEASON.east, "IMG_0002.JPG", FileState.AVAILABLE, moment(3, 5)),
        (
            SEASON.binned,
            SEASON.tapir,
            SEASON.east,
            "IMG_0003.JPG",
            FileState.IN_THE_RECYCLE_BIN,
            moment(3, 9),
        ),
        (_id(1104), SEASON.genus, SEASON.east, "IMG_0004.JPG", FileState.AVAILABLE, moment(10)),
        (_id(1105), SEASON.person, SEASON.east, "IMG_0005.JPG", FileState.AVAILABLE, moment(12)),
        (_id(1106), SEASON.silent, SEASON.west, "ST09_0001.JPG", FileState.AVAILABLE, moment(5)),
    ]
    for sequence in (SEASON.tapir, SEASON.genus, SEASON.person, SEASON.silent):
        files.arrange(Module.MEDIA, "sequence", {"id": sequence, "captured_at": START})
    for medium, sequence, deployment, name, state, taken in entries:
        files.arrange(
            Module.MEDIA,
            "media",
            {
                "id": medium,
                "kind": MediaKind.STILL,
                "file_state": state,
                "file_public": True,
                **_MEDIA_FACTS.get(medium, {}),
            },
        )
        files.arrange(
            Module.MEDIA,
            "card_medium",
            {
                "id": medium,
                "file_name": name,
                "capture_method": CaptureMethod.ACTIVITY_DETECTION,
                "timestamp": taken,
                "camera_timestamp": taken,
                "deployment": deployment,
                "sequence": sequence,
                "store_path": f"cards/{name}",
                **_CARD_FACTS.get(medium, {}),
            },
        )


def _fields(files: ModuleFiles) -> None:
    """Write the observation fields, and the values of their lists."""
    annotation = Module.ANNOTATION
    fields = SEASON.fields
    # Each entry: the field, its Spanish name, its Camtrap DP column, and who may read it.
    entries = [
        ("Species", "Especie", "scientificName", FieldReaders.EVERY_MEMBER),
        ("Count", "Cuántos", "count", FieldReaders.EVERY_MEMBER),
        ("Observation type", "Tipo de observación", "observationType", FieldReaders.EVERY_MEMBER),
        ("Behaviour", "Qué hace", "behavior", FieldReaders.EVERY_MEMBER),
        ("Coat", "Pelaje", None, FieldReaders.EVERY_MEMBER),
        ("Notes", "Notas", None, FieldReaders.COORDINATORS_ONLY),
    ]
    for english, spanish, column, readers in entries:
        files.arrange(
            annotation,
            "observation_field",
            {
                "id": fields[english],
                # The coat has no English name, which the export writes in its original language.
                "name": text(spanish, None if english == "Coat" else english),
                "camtrap_column": column,
                "has_standard_column": column is not None,
                "readers": readers,
            },
        )
    # Each entry: the value, its Spanish name, its field, its Camtrap DP term and its species name.
    values = [
        ("Mountain tapir", "Tapir de montaña", "Species", None, "Tapirus pinchaque"),
        ("Tapir", "Tapir", "Species", None, "Tapirus"),
        ("Person", "Persona", "Observation type", "human", None),
        ("Walks", "Camina", "Behaviour", None, None),
        ("Eats", "Come", "Behaviour", None, None),
        ("Wet", "Mojado", "Coat", None, None),
        ("Private note", "Nota privada", "Notes", None, None),
    ]
    for english, spanish, field, term, scientific_name in values:
        identifier = SEASON.values[english]
        files.arrange(
            annotation,
            "field_value",
            {
                "id": identifier,
                "name": text(spanish, english),
                "camtrap_term": term,
                "field": fields[field],
            },
        )
        if scientific_name is not None:
            files.arrange(
                annotation,
                "species",
                {
                    "id": identifier,
                    "scientific_name": scientific_name,
                    "rank": "species" if " " in scientific_name else "genus",
                },
            )


def _answers(files: ModuleFiles) -> None:
    """Write the tracks, the fields of the sequences with what each Final field took, and marks."""
    _tracks(files)
    _final_fields(files)
    _marks(files)
    _people_answers(files)


def _tracks(files: ModuleFiles) -> None:
    """Write four tracks, one for each sequence, and the individual that the first one names."""
    annotation = Module.ANNOTATION
    files.arrange(annotation, "individual", {"id": _id(5001), "code": "T-001"})
    # Each entry: the track, its sequence, its kind, and the individual that it names.
    tracks = [
        (_id(4001), SEASON.tapir, TrackKind.ANIMAL, _id(5001)),
        (_id(4002), SEASON.genus, TrackKind.ANIMAL, None),
        (_id(4003), SEASON.person, TrackKind.PERSON, None),
        (_id(4004), SEASON.silent, TrackKind.ANIMAL, None),
    ]
    for number, (track, sequence, kind, individual) in enumerate(tracks, start=1):
        files.arrange(
            annotation,
            "track",
            {
                "id": track,
                "number": number,
                "kind": kind,
                "sequence": sequence,
                "individual": individual,
            },
        )


def _final_fields(files: ModuleFiles) -> None:
    """Write the fields of the sequences, and the values that each Final field took."""
    annotation = Module.ANNOTATION
    fields, values = SEASON.fields, SEASON.values
    value = FinalKind.VALUE
    # Each entry: the field of the sequence, its track, its sequence, its field, its state, how
    # it is Final, its number, and the values that it took.
    entries = [
        (6001, 4001, SEASON.tapir, "Species", FieldState.FINAL, value, None, ["Mountain tapir"]),
        (6002, 4001, SEASON.tapir, "Count", FieldState.FINAL, value, 2.0, []),
        (6003, 4001, SEASON.tapir, "Behaviour", FieldState.FINAL, value, None, ["Walks", "Eats"]),
        (6004, 4001, SEASON.tapir, "Coat", FieldState.FINAL, value, None, ["Wet"]),
        (6005, 4001, SEASON.tapir, "Notes", FieldState.FINAL, value, None, ["Private note"]),
        (6006, 4002, SEASON.genus, "Species", FieldState.FINAL, value, None, ["Tapir"]),
        (6007, 4002, SEASON.genus, "Count", FieldState.OPEN, None, None, []),
        (6008, 4003, SEASON.person, "Observation type", FieldState.FINAL, value, None, ["Person"]),
        (6009, 4004, SEASON.silent, "Species", FieldState.OPEN, None, None, []),
    ]
    for item, track_number, sequence, field, state, final_kind, final_number, took in entries:
        files.arrange(
            annotation,
            "field_of_a_sequence",
            {
                "id": _id(item),
                "track": _id(track_number),
                "sequence": sequence,
                "field": fields[field],
                "state": state,
                "final_kind": final_kind,
                "final_number": final_number,
            },
        )
        for name in took:
            files.arrange(
                annotation,
                "field_of_a_sequence_final_values",
                {
                    "field_of_a_sequence": _id(item),
                    "field_value": values[name],
                },
            )


def _marks(files: ModuleFiles) -> None:
    """Write the marks not public: the person's medium holds one that nobody lifted."""
    # The silent sequence's medium holds a mark that a coordinator lifted.
    files.arrange(
        Module.ANNOTATION,
        "not_public_mark",
        {
            "id": _id(7001),
            "lifted": False,
            "medium": SEASON.media[SEASON.person][0],
        },
        {
            "id": _id(7002),
            "lifted": True,
            "medium": SEASON.media[SEASON.silent][0],
        },
    )


def _people_answers(files: ModuleFiles) -> None:
    """Write an answer in force for each sequence but the silent one, which nobody answered."""
    for number, sequence in ((8001, SEASON.tapir), (8002, SEASON.genus), (8003, SEASON.person)):
        files.arrange(Module.ANNOTATION, "observation", {"id": _id(number), "sequence": sequence})
        files.arrange(
            Module.ANNOTATION, "answer", {"id": _id(number), "state": AnswerState.CURRENT}
        )
