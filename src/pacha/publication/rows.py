"""The rows that an export reads from the other modules' files, as frozen values.

Each class holds the facts of one thing that a Camtrap DP package writes, in the types of PACHA and
not in the columns of SQLite. A task that writes a table of the package reads these classes and
opens no file (D-1050, D-1057). A level of evidence turns its facts into ``FieldValues``, and the
one rule of ``pacha.publication.observations`` turns those into ``ObservationRow`` (D-1046).
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from enum import StrEnum
from typing import NewType

from pacha.shared_kernel.dtos import Box, Position
from pacha.shared_kernel.enumerations import (
    CaptureMethod,
    ClassificationMethod,
    FileState,
    FinalKind,
    MediaKind,
    SamplingDesign,
    TrackKind,
)
from pacha.shared_kernel.identifiers import (
    DeploymentId,
    FieldValueId,
    MediaId,
    ObservationFieldId,
    SequenceId,
    StationId,
    SurveyId,
    TrackId,
)
from pacha.shared_kernel.values import Interval

CamtrapObservationId = NewType("CamtrapObservationId", uuid.UUID)
"""The identifier of an observation in a package, derived from the facts that it holds."""


class ObservationColumn(StrEnum):
    """The columns of Camtrap DP's observations table that PACHA's fields fill (D-083, D-084).

    Each value is the name that ``FieldFacts.column`` holds for the field that fills the column.
    """

    SCIENTIFIC_NAME = "scientificName"
    COUNT = "count"
    OBSERVATION_TYPE = "observationType"
    LIFE_STAGE = "lifeStage"
    SEX = "sex"
    BEHAVIOR = "behavior"


class ObservationType(StrEnum):
    """The values of Camtrap DP's column observationType.

    Camtrap DP values (D-083, D-084). «unknown» is an observation that cannot be classified, such
    as an animal that the experts agreed nobody can name (D-249), and «unclassified» one that
    nobody classified.
    """

    ANIMAL = "animal"
    HUMAN = "human"
    VEHICLE = "vehicle"
    BLANK = "blank"
    UNKNOWN = "unknown"
    UNCLASSIFIED = "unclassified"


@dataclass(frozen=True, slots=True)
class StationRow:
    """The station of a deployment, with both of its places.

    Attributes:
        id: The station.
        code: The station's code, such as «ST04».
        location_name: The name of the place, or None while it has none.
        position: The exact place, which only an internal package may carry (D-951).
        generalised_position: The place rounded to about 11 km, which every package carries
            (D-952).
        protected: Whether a sensitive species was named at the station, which keeps it protected
            from then on (D-949).
        random_code: The code that replaces the station's own in a package for publication.
    """

    id: StationId
    code: str
    location_name: str | None
    position: Position | None
    generalised_position: Position | None
    protected: bool
    random_code: str | None


@dataclass(frozen=True, slots=True)
class CameraRow:  # pylint: disable=too-many-instance-attributes  # One per column that the deployments table takes from the camera.
    """The camera of a deployment, with how it was set up.

    Attributes:
        identifier: The camera's identifier in the organisation, such as «CAM 205».
        make: The camera's make, or None while the organisation named none.
        model: The camera's model, or None while the organisation named none.
        delay: The pause between two triggers, or None when unknown.
        height: The height above the ground in metres, or None when unknown.
        tilt: The tilt in degrees, or None when unknown.
        heading: The compass heading in degrees, or None when unknown.
        detection_distance: The distance at which the camera detects, in metres, or None.
    """

    identifier: str
    make: str | None
    model: str | None
    delay: dt.timedelta | None
    height: float | None
    tilt: float | None
    heading: float | None
    detection_distance: float | None


@dataclass(frozen=True, slots=True)
class DeploymentRow:  # pylint: disable=too-many-instance-attributes  # One per column of Camtrap DP's deployments table that PACHA fills.
    """One deployment as one package holds it.

    Attributes:
        id: The deployment.
        code: The deployment's code, such as «ST04_R1».
        period: The deployment's dates in UTC, cut at the edges of the export's period (D-764).
            The end is None while the camera still runs and no period cuts it.
        partial: Whether the period cut the dates, which the package marks «parcial» in
            deploymentComments (D-764).
        also_in: The sampling designs of the other packages that hold the deployment, which its
            deploymentComments name (UC-11 main.1, D-766).
        utc_offset: The offset from UTC at which the package writes the deployment's times.
        camera: The camera and how it stood.
        station: The station and its places.
        timestamp_issues: Whether the camera's clock was wrong at some time of the deployment.
        bait_use: Whether bait was supplied, which only a supplied carcass sets (D-650, D-655).
        feature_type: The kind of feature that the camera watched, or None.
    """

    id: DeploymentId
    code: str
    period: Interval[dt.datetime]
    partial: bool
    also_in: frozenset[SamplingDesign]
    utc_offset: dt.timedelta
    camera: CameraRow
    station: StationRow
    timestamp_issues: bool
    bait_use: bool
    feature_type: str | None


@dataclass(frozen=True, slots=True)
class MediumRow:  # pylint: disable=too-many-instance-attributes  # One per fact that a table of the package or a rule for what leaves needs.
    """One photo or clip of a package, with the facts that decide whether its file leaves.

    Attributes:
        id: The medium.
        deployment: The deployment that holds it.
        sequence: The sequence that it belongs to, which is the event of its observations.
        file_name: The file's name, which is the reference that a package carries.
        capture_method: What triggered the capture.
        timestamp: The moment of the capture in UTC, with the clock's error corrected.
        kind: A still or a clip.
        file_state: The state of the medium's file. A file in «Papelera» or marked «borrado» never
            reaches a row (D-956, D-968).
        file_public: Whether Media allows the file to be shown, Camtrap DP's filePublic.
        marked_not_public: Whether an answer or a proposal that holds a person or a vehicle set
            the medium's mark not public and nobody lifted it (D-760, D-966).
        store_path: The path of the copy in the local store.
        time_unrecoverable: Whether the medium's time cannot be recovered (D-981).
        carries_gps: Whether the file holds GPS metadata, which a package strips.
        answered: Whether a person answered the medium's sequence, which a package for
            publication needs before the file leaves. It stays false until a read says otherwise,
            so a medium that nobody checked keeps its file out.
        package_path: Where the file sits inside the package once the package copies it, or None
            while the row only names the file as a reference.
    """

    id: MediaId
    deployment: DeploymentId
    sequence: SequenceId
    file_name: str
    capture_method: CaptureMethod
    timestamp: dt.datetime
    kind: MediaKind
    file_state: FileState
    file_public: bool
    marked_not_public: bool
    store_path: str
    time_unrecoverable: bool
    carries_gps: bool
    answered: bool = False
    package_path: str | None = None


@dataclass(frozen=True, slots=True)
class SequenceRow:
    """One sequence of the package, the event of its observations.

    Attributes:
        id: The sequence.
        deployment: The deployment that its media belong to.
        start: The moment of its first medium in the package.
        end: The moment of its last medium in the package.
        media: Its media in the package, in the order of their moments.
    """

    id: SequenceId
    deployment: DeploymentId
    start: dt.datetime
    end: dt.datetime
    media: tuple[MediaId, ...]


@dataclass(frozen=True, slots=True)
class TrackRow:
    """One animal that the detector or an annotator followed through a sequence.

    Attributes:
        id: The track.
        sequence: The sequence that it lies in.
        number: Its place among the tracks of its sequence, from 1.
        kind: Whether it follows an animal, a person or a vehicle. No rule reads it at the level
            «Final fields», where the observation-type field gives the type. Task P1-LEVELS may
            read it for the level «models only», whose observations take a model's category.
        individual: The code of the individual that the track names, or None.
    """

    id: TrackId
    sequence: SequenceId
    number: int
    kind: TrackKind
    individual: str | None


@dataclass(frozen=True, slots=True)
class FieldFacts:
    """The facts of an observation field that decide where its values go in a package.

    Attributes:
        id: The field.
        name: The field's name in English, or in its original language when it has no
            translation (D-807).
        column: The Camtrap DP column that the field fills, or None for a field with none.
        standard: Whether Camtrap DP has a column for the field. A field with none goes as an
            observation tag (UC-11 main.2).
    """

    id: ObservationFieldId
    name: str
    column: str | None
    standard: bool


@dataclass(frozen=True, slots=True)
class ValueFacts:
    """A value of an observation field's list.

    Attributes:
        id: The value.
        name: The value's name in English, or in its original language when it has no translation
            (D-807).
        term: The word that Camtrap DP writes for the value, or None for a value with none.
        scientific_name: The scientific name of a value of the species field, at the rank of the
            value, such as a genus. None for every other value.
    """

    id: FieldValueId
    name: str
    term: str | None
    scientific_name: str | None


@dataclass(frozen=True, slots=True)
class FieldValues:
    """What one field of a sequence gives an observation at the export's evidence level.

    A level of evidence makes these from its own source. «Final fields» makes them from the values
    that each Final field took, which Annotation keeps (D-1046). Another level makes the same
    class from the values it picks (``pacha.publication.levels``), and the rule of observations
    stays one.

    Attributes:
        sequence: The sequence that the field belongs to.
        track: The track that the field belongs to, or None for a field of the whole sequence.
        field: The field's facts.
        kind: Whether the field gives its values, a number, or an answer without value:
            not visible or unknown.
        number: The number that a number field gave, or None.
        values: The values that a list field gave, in no fixed order; the rule of observations
            orders them.
        method: Whether people or a model gave the values, which the observation names as its
            classification method (D-204).
    """

    sequence: SequenceId
    track: TrackId | None
    field: FieldFacts
    kind: FinalKind
    number: float | None
    values: tuple[ValueFacts, ...]
    method: ClassificationMethod = ClassificationMethod.HUMAN


@dataclass(frozen=True, slots=True)
class ObservationTag:
    """A value of a field that Camtrap DP has no column for, which the package writes as a tag.

    Attributes:
        name: The field's name.
        value: The value's name, or a number's text.
        field: The field that the tag comes from, which names the package's observation tags
            (A229).
    """

    name: str
    value: str
    field: ObservationFieldId


@dataclass(frozen=True, slots=True)
class SpanRow:
    """One stretch of a behaviour that the vote put in force on an animal (D-689).

    Attributes:
        track: The animal's track.
        value: The behaviour.
        start: When the behaviour starts.
        end: When it ends.
    """

    track: TrackId
    value: FieldValueId
    start: dt.datetime
    end: dt.datetime


@dataclass(frozen=True, slots=True)
class ObservationRow:  # pylint: disable=too-many-instance-attributes  # One per column of Camtrap DP's observations table that PACHA fills.
    """One observation of a package: one animal of a sequence, or the sequence when no track.

    In ``PackageSources`` each row is one of the level «event», with the sequence as its event, so
    it holds no medium. A ``BoxRow`` holds a copy of a row with the medium and the box that the
    level «media» adds (UC-11 main.2). Each column is None or empty where the level gave no value.
    The classification timestamp and the individual's position stay out until a task fills them.

    Attributes:
        observation_id: The identifier of the observation, the same on every export of the same
            facts.
        deployment: The deployment that the event belongs to.
        sequence: The event.
        event_start: The moment of the event's first medium, or the start of a behaviour span.
        event_end: The moment of the event's last medium, or the end of a behaviour span.
        observation_type: What the observation shows.
        scientific_name: The species at the rank at which it became Final, such as a genus.
        count: The number of animals.
        life_stage: Camtrap DP's term for the life stage, which is empty when unknown (D-353).
        sex: Camtrap DP's term for the sex, which is empty when unknown.
        behavior: One behaviour by its English name; each value is its own observation (D-808).
        individual: The code of the individual, where one is Final.
        classification_method: Whether a person or a model classified the observation.
        classification_probability: The model's confidence, or None for a person.
        tags: The values of the fields with no standard column, in order.
        comments: What a reader needs to know about the observation, or None.
        track: The animal's track, which no table writes; the box of an animal finds its
            observation by it. None for a sequence without a track.
    """

    observation_id: CamtrapObservationId
    deployment: DeploymentId
    sequence: SequenceId
    event_start: dt.datetime
    event_end: dt.datetime
    observation_type: ObservationType
    scientific_name: str | None = None
    count: int | None = None
    life_stage: str | None = None
    sex: str | None = None
    behavior: str | None = None
    individual: str | None = None
    classification_method: ClassificationMethod = ClassificationMethod.HUMAN
    classification_probability: float | None = None
    tags: tuple[ObservationTag, ...] = ()
    comments: str | None = None
    track: TrackId | None = None


@dataclass(frozen=True, slots=True)
class FoundBox:
    """A box that the vote put in force on an animal, as Annotation keeps it (D-687).

    Attributes:
        sequence: The animal's sequence.
        track: The animal's track.
        medium: The photo or clip that the box lies on.
        instant: How far into the clip the box's frame lies, or None for a photo.
        box: The box, relative to the photo or frame.
    """

    sequence: SequenceId
    track: TrackId
    medium: MediaId
    instant: dt.timedelta | None
    box: Box


@dataclass(frozen=True, slots=True)
class BoxRow:
    """One row of the level «media»: where one animal stands on one photo or frame (D-208).

    Attributes:
        observation: The facts that the row repeats from the animal's row of the level «event»,
            with the moment of the photo or frame as both ends and no count, behaviour or tag.
        medium: The photo or clip.
        box: The box, relative to the photo or frame.
    """

    observation: ObservationRow
    medium: MediaId
    box: Box


@dataclass(frozen=True, slots=True)
class LeftOutFacts:
    """What the reads kept out of one package, and that no row of the package shows.

    The preview of an export counts these beside the files that stay out (UC-11 main.2).

    Attributes:
        trashed_media: The media of the package's deployments that lie in «Papelera» or are
            erased, which go into no package (D-956, D-968).
        restricted_fields: The restricted fields that the package's sequences hold, each named
            once, whose values stay out of every package (D-360, D-955). The preview counts the
            union over the packages, so a field that two packages hold counts once.
        sequences_below_level: How many sequences of the package hold at least one readable field
            that gives no value at the export's level, such as a field that is not yet Final
            (UC-11 main.2).
    """

    trashed_media: int = 0
    restricted_fields: frozenset[ObservationFieldId] = frozenset()
    sequences_below_level: int = 0


@dataclass(frozen=True, slots=True)
class PackageSources:
    """Everything that the builder of one package reads, for the surveys of one sampling design.

    Attributes:
        design: The package's sampling design.
        surveys: The surveys of that design that the scope reaches.
        deployments: Each deployment of the package once, in the order of their codes.
        media: The media of those deployments that a package may name, in the order of their
            moments.
        sequences: The sequences of those media, in the order of their moments.
        observations: The observations of the level «event» that the reads made, in the order of
            their sequences. The export keeps the box rows apart, one deployment at a time.
        left_out: What the reads kept out of the package, which the preview counts.
    """

    design: SamplingDesign
    surveys: frozenset[SurveyId]
    deployments: tuple[DeploymentRow, ...]
    media: tuple[MediumRow, ...]
    sequences: tuple[SequenceRow, ...]
    observations: tuple[ObservationRow, ...]
    left_out: LeftOutFacts = LeftOutFacts()

    @property
    def tag_fields(self) -> frozenset[ObservationFieldId]:
        """The fields that the package's observations carry as tags (A229, Q7 of the contract)."""
        return frozenset(tag.field for row in self.observations for tag in row.tags)
