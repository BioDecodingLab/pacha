"""The operations that can have written one record, as the record itself shows them (UC-10 E23).

A record names its type and its author, never the operation that wrote it (D-580). One operation
that writes a type may admit a role that another refuses: an annotator may send a photo to repair,
and only a coordinator may mark it lost, yet both acts write a «CardMedium». The arrival check of
acts therefore asks the role matrix about the operations that this module leaves (``act_check``).

A type is mixed when the operations that write it, its writers in ``WRITERS``, admit different
roles. Each mixed type has one entry in one of two tables:

- ``LINES`` holds the function, called its line, that reads a record of the type and gives the
  writers that can have written it.
- ``WITHOUT_LINE`` says in words why the type needs no line.

A new mixed type is one entry more (C13 of D-1066), and a unit test fails until it has one. The
lines are an arbiter's decision of 23 December 2026, which can be reopened (D-1114).

One line needs more than the record itself. Only a coordinator changes who may read an observation
field, and the field's earlier versions tell whether a new one does. ``FieldVersions`` keeps what
they left, and ``writers_of`` takes its answer.

A line narrows the writers and judges nothing else. A forged value that no writer gives leaves the
writers of the nearest act, and the module that reads the record has to leave out a body that it
cannot read. Synchronisation imports no other module (C14 of D-1066), so the lines name the keys
of the bodies by the text that the records carry.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pydantic import JsonValue

from pacha.shared_kernel.enumerations import FieldReaders, FileState
from pacha.shared_kernel.file_standing import GONE, REPAIRS, NamedAct
from pacha.shared_kernel.identifiers import RecordId
from pacha.shared_kernel.records import Record
from pacha.synchronisation.card_changes import CARD_MEDIUM
from pacha.synchronisation.restricted_fields import ANSWER, OBSERVATION_FIELD
from pacha.synchronisation.writers import WRITERS

type Writers = tuple[str, ...]
"""Operations of the catalog that can have written one record."""


@dataclass(frozen=True, slots=True)
class Evidence:
    """What one record shows of the act that wrote it.

    Attributes:
        record: The record.
        changes_readers: Whether the record is a version of an observation field that changes who
            may read the field, which only the earlier versions tell (``FieldVersions``).
    """

    record: Record
    changes_readers: bool

    @property
    def body(self) -> Mapping[str, JsonValue]:
        """The record's body."""
        return self.record.body

    @property
    def replaces_a_record(self) -> bool:
        """Whether the record supersedes an earlier one."""
        return self.record.superseded_record is not None

    def holds(self, key: str) -> bool:
        """Tell whether the body gives a key a value.

        Args:
            key: The key, as the module that writes the type names it.

        Returns:
            False when the body lacks the key or holds null there.
        """
        return self.body.get(key) is not None

    def names_another_person(self, key: str) -> bool:
        """Tell whether the body names, under a key, anyone but the record's author.

        Args:
            key: The key that holds a person's identifier.

        Returns:
            True for any value but the author's identifier as PACHA writes it, and False when the
            body lacks the key, since such a body names nobody.
        """
        return key in self.body and self.body[key] != str(self.record.author)


type Line = Callable[[Evidence], Writers]
"""Gives the writers that can have written one record of a mixed type. A line never raises."""


def _every(kind: str) -> Writers:
    return WRITERS[kind]


def _all_but(kind: str, *others: str) -> Writers:
    return tuple(operation for operation in WRITERS[kind] if operation not in others)


# The operations that send a medium to repair name themselves in the record, under these keys.
_REPAIRS: Final = tuple(sorted(act.value for act in REPAIRS))
_REPAIR_KEYS: Final = frozenset({"act", "media", "since"})
# The states that a repair's record gives: the file fails to open, or a coordinator took it out of
# use before and the repair only names it (UC-16 E10.2, UC-48 E8.3).
_REPAIRED: Final = frozenset({FileState.UNREADABLE.value, *(state.value for state in GONE)})


def _card_medium(shown: Evidence) -> Writers:
    body = shown.body
    if body.keys() >= _REPAIR_KEYS and body.get("file_state") in _REPAIRED:
        # A coordinator's decision on the sequence of a gone file names itself alike, and so does
        # her restore, which may give a damaged file its state «unreadable» back.
        return tuple(act.value for act in NamedAct if act.value == body["act"])
    return _all_but(CARD_MEDIUM, *_REPAIRS)


_WITHDRAWS_A_SEQUENCE: Final = "remove_sequence_from_batch"


def _sequence(shown: Evidence) -> Writers:
    # An annotator only takes a sequence out of her batch, which marks it withdrawn. A coordinator
    # who loses its last photo marks it so too, so the mark leaves every writer.
    if shown.body.get("withdrawn") == 1:
        return _every("Sequence")
    return _all_but("Sequence", _WITHDRAWS_A_SEQUENCE)


def _sequence_removal(_shown: Evidence) -> Writers:
    # The type takes the writers of «Sequence» (``written_types``), and an annotator who takes a
    # sequence out of her batch writes a «Sequence» alone.
    return _all_but("SequenceRemoval", _WITHDRAWS_A_SEQUENCE)


def _batch_assignment(shown: Evidence) -> Writers:
    # A person takes a batch for herself and changes her own assignment. Only a coordinator gives
    # a batch to someone else (UC-07).
    if shown.body.get("holder") == str(shown.record.author):
        return _every("BatchAssignment")
    return ("assign_batch", "reassign_assignment")


def _media_shortfall(shown: Evidence) -> Writers:
    # A computer reports only the media that its own person waits for, so a report about someone
    # else counts from nobody (UC-07 E8.1, D-190). Whoever may hold a batch may report, and a
    # specialist holds a review batch (UC-07 V3).
    if shown.body.get("person") == str(shown.record.author):
        return _every("MediaShortfall")
    return ()


def _individual(shown: Evidence) -> Writers:
    # An answer on the individual field only proposes a new individual. A proposed individual has
    # no code, since the code is what confirms it (UC-49).
    proposes = not (shown.replaces_a_record or shown.holds("code") or shown.holds("deleted_at"))
    if proposes:
        return _every("Individual")
    return _all_but("Individual", "record_individual_answer", "record_sequence_answers")


def _held_field(shown: Evidence) -> Writers:
    # A coordinator starts a holding, and an escalation ends it with a later version (UC-19).
    if shown.replaces_a_record:
        return ("escalate_fields",)
    return ("accept_partition", "change_batch")


def _contributor(_shown: Evidence) -> Writers:
    # An expert's change of a survey reaches its design alone (D-606), so she writes no
    # contributor. A coordinator's change of one passes too, because her role creates surveys.
    return ("create_survey",)


def _survey(shown: Evidence) -> Writers:
    # A change of a survey supersedes the record that it changes, so a record without one creates
    # a survey.
    if shown.replaces_a_record:
        return _survey_or_its_deployments("Survey", shown)
    return _all_but("Survey", "update_survey")


def _survey_for_coordinators(shown: Evidence) -> Writers:
    # The Field register never gives this type a superseded record, so its absence tells nothing.
    return _survey_or_its_deployments("SurveyForCoordinators", shown)


def _survey_or_its_deployments(kind: str, shown: Evidence) -> Writers:
    # An expert changes a survey's design alone (D-606). She neither deletes a survey nor adds or
    # removes its deployments.
    moves_deployments = shown.body.get("added_deployments") or shown.body.get("removed_deployments")
    if shown.holds("deleted_at") or moves_deployments:
        return _all_but(kind, "update_survey")
    return _every(kind)


def _message(shown: Evidence) -> Writers:
    # Nobody writes in another person's name. An annotator writes only the doubt that her own
    # flagged answer holds (UC-45).
    if shown.names_another_person("author"):
        return ()
    if shown.holds("flagged_answer"):
        return ("record_sequence_answers",)
    return ("write_message", "doubt_field", "escalate_fields")


def _not_public_mark(shown: Evidence) -> Writers:
    lifts = "lift_not_public_mark"
    return (lifts,) if shown.holds("lifted_by") else _all_but("NotPublicMark", lifts)


def _threat_category_proposal(shown: Evidence) -> Writers:
    # The rejection is the only later version of a proposal.
    if shown.replaces_a_record:
        return ("reject_threat_category_proposal",)
    return ("add_field_values",)


def _inference_run(shown: Evidence) -> Writers:
    recompute = "recompute_proposals"
    # An annotator's recompute runs with her own settings and shows to her alone. The model of the
    # body reads a missing key as the usual settings, which everyone sees.
    if shown.body.get("uses_usual_settings") is not False:
        return _all_but("InferenceRun", recompute)
    # A coordinator or an ML practitioner who retries a recompute signs its records from then on.
    # When a regrouping starts the recompute again, she also signs the first record of the new run.
    # Each still names the annotator who started it. An annotator signs no run of a colleague.
    if shown.names_another_person("started_by"):
        return _all_but("InferenceRun", recompute)
    # Someone with a second role may cancel or retry her own recompute as a coordinator or an ML
    # practitioner, and that record supersedes the last one of the run (UC-33 V3, E10).
    return _every("InferenceRun") if shown.replaces_a_record else (recompute,)


def _answer(shown: Evidence) -> Writers:
    blanks = "restrict_observation_field"
    if shown.body.get("blanked") is True:
        return (blanks,)
    # Nobody answers in another person's name (D-241).
    if shown.names_another_person("classified_by"):
        return ()
    # An annotator, an expert and a specialist each name an individual in an answer, and the
    # annotator's is a vote (UC-02 V15.2, D-286), so a named individual tells no role apart.
    return _all_but(ANSWER, blanks)


def _removal_record(shown: Evidence) -> Writers:
    # Only the removal of a reference photo names the act that removes it.
    return WRITERS["ReferencePhoto"] if "act" in shown.body else _every("RemovalRecord")


def _observation_field(shown: Evidence) -> Writers:
    # Only a coordinator changes who may read a field (UC-43 V5, V7).
    if shown.changes_readers:
        return ("change_field_readers", "lift_field_restriction", "restrict_observation_field")
    return _every(OBSERVATION_FIELD)


LINES: Final[Mapping[str, Line]] = MappingProxyType(
    {
        ANSWER: _answer,
        "BatchAssignment": _batch_assignment,
        CARD_MEDIUM: _card_medium,
        "Contributor": _contributor,
        "ContributorForCoordinators": _contributor,
        "HeldField": _held_field,
        "Individual": _individual,
        "InferenceRun": _inference_run,
        "MediaShortfall": _media_shortfall,
        "Message": _message,
        "NotPublicMark": _not_public_mark,
        OBSERVATION_FIELD: _observation_field,
        "RemovalRecord": _removal_record,
        "Sequence": _sequence,
        "SequenceRemoval": _sequence_removal,
        "Survey": _survey,
        "SurveyForCoordinators": _survey_for_coordinators,
        "ThreatCategoryProposal": _threat_category_proposal,
    }
)
"""The line of each mixed type whose records show which operations can have written them."""

WITHOUT_LINE: Final[Mapping[str, str]] = MappingProxyType(
    {
        "AcceptanceTarget": (
            "No module applies the type yet. Task MD8 (#224) builds the targets and adds the line."
        ),
        "BoundingBox": (
            "A box belongs to its author's own answer, and each role that writes the type draws"
            " one there."
        ),
        "ComputerKeyRevocation": (
            "The arrival check already reads from the body whether the key is the author's own."
        ),
        "Countersignature": "The chain of trust judges it (D-954).",
        "HandBack": (
            "Annotation judges it by the assignment's holder, or by the time limit that passed."
        ),
        "LicenceRecord": "Only the file that founds the organisation counts a founding's record.",
        "Organisation": "Only the file that founds the organisation counts a founding's record.",
        "Person": (
            "The arrival check already reads from the body whether the record concerns its author."
        ),
        "Proposal": "A proposal follows its inference run, whose record has a line.",
        "RoleGrant": "Only the file that founds the organisation counts a founding's record.",
        "ShownField": "Only a coordinator's operations write it; the other two admit no role.",
    }
)
"""Why each other mixed type needs no line, in words."""


def writers_of(record: Record, *, changes_readers: bool) -> Writers | None:
    """Give the operations that can have written a record.

    Args:
        record: The record, whatever its body holds.
        changes_readers: Whether the record changes who may read an observation field, as
            ``FieldVersions.changes_readers`` tells.

    Returns:
        The writers that the type's line leaves, which may be none. Every writer of the type for a
        type without a line, and for a record with an empty body: a blanking keeps only the
        envelope, and no module reads anything from such a record (D-953). None for a type that no
        operation writes.
    """
    line = LINES.get(record.type)
    if line is None or not record.body:
        return WRITERS.get(record.type)
    return line(Evidence(record, changes_readers))


_FIELD: Final = "field"
_READERS: Final = "readers"


@dataclass(frozen=True, slots=True)
class _Readers:
    """Who may read one field, in the values that a version's body gives, whatever their JSON type.

    The field stands beside its readers, so the readers of one field never equal those of another.
    """

    field: JsonValue
    named: JsonValue


def _named_by(version: Record) -> _Readers:
    return _Readers(version.body.get(_FIELD), version.body[_READERS])


class FieldVersions:
    """Tells which versions of an observation field change who may read it (UC-43 V5, V7).

    A version changes the readers when it names others than the version that it replaces left. The
    object therefore keeps the readers that each judged version left, and learns them in the order
    in which the versions are judged. Three rules hold whatever that order is:

    - A version that did not count leaves no readers, so whatever a version names after it is a
      change. An expert could otherwise build on a version that every computer refused.
    - The readers that a version leaves are those of one field, so a version that replaces one of
      another field is a change. An expert could otherwise open a restricted field by naming a
      version of an open one.
    - A deletion names no readers and leaves those that its field had. An expert could otherwise
      delete a restricted field and bring it back open to every member. A deletion that replaces
      a version of another field leaves no readers, so nothing opens that other field through it.
    """

    def __init__(self) -> None:
        """Start before the first record, with no version of any field."""
        # None stands for the readers that a version which did not count leaves.
        self._left: dict[RecordId, _Readers | None] = {}
        # The deletions that counted before the version that each one replaces was judged, by that
        # version. Each takes its readers once that version has them.
        self._deletions: dict[RecordId, list[Record]] = {}

    def awaited_by(self, version: Record) -> RecordId | None:
        """Name the version that must be judged before another shows whether it changes readers.

        Args:
            version: The ObservationField record, which names readers.

        Returns:
            The version that it replaces, while nothing tells the readers that this one left: it
            has not arrived, it waits itself, or it deleted a field after such a version. None
            for a version that replaces none, or that replaces a known one.
        """
        replaced = version.superseded_record
        return None if replaced is None or replaced in self._left else replaced

    def changes_readers(self, record: Record) -> bool:
        """Tell whether a record changes who may read an observation field.

        Args:
            record: The record, of any type.

        Returns:
            True for a version that names other readers than its field had, and for one that names
            readers and replaces a version of another field. While ``awaited_by`` names a version,
            nothing shows the readers before and the answer is True. False for a deletion and for
            a record of another type.
        """
        if record.type != OBSERVATION_FIELD or _READERS not in record.body:
            return False
        return _named_by(record) != self._readers_before(record)

    def count(self, version: Record) -> list[RecordId]:
        """Keep the readers that a counted version left.

        Args:
            version: The ObservationField record that counts.

        Returns:
            The versions whose readers are known from now on: this one, unless it is a deletion
            that still waits for its own, and each deletion that waited for this one.
        """
        if _READERS in version.body:
            return self._learn(version.identifier, _named_by(version))
        replaced = version.superseded_record
        if replaced is None or replaced in self._left:
            return self._learn(version.identifier, self._readers_kept_by(version))
        self._deletions.setdefault(replaced, []).append(version)
        return []

    def refuse(self, version: Record) -> list[RecordId]:
        """Note that a version did not count, so it left no readers.

        Args:
            version: The refused ObservationField record.

        Returns:
            This version, and each deletion that waited for it.
        """
        return self._learn(version.identifier, None)

    def _readers_before(self, version: Record) -> _Readers | None:
        # A field starts open to every member. A creation replaces no version, and neither does
        # the first change of a field that PACHA gave the organisation (D-580).
        if version.superseded_record is None:
            return _Readers(version.body.get(_FIELD), FieldReaders.EVERY_MEMBER.value)
        return self._left.get(version.superseded_record)

    def _readers_kept_by(self, deletion: Record) -> _Readers | None:
        # A restricted field was open once, and an expert may delete an open field. A deletion of
        # that open field could otherwise replace the first version of the restricted one, keep its
        # readers and hand them to a version that opens the restricted field.
        before = self._readers_before(deletion)
        of_its_field = before is not None and before.field == deletion.body.get(_FIELD)
        return before if of_its_field else None

    def _learn(self, version: RecordId, readers: _Readers | None) -> list[RecordId]:
        # A deletion may wait for another deletion, so each one that learns its readers may free
        # more. The loop holds a long forged chain, which would overrun a recursive call.
        self._left[version] = readers
        known = [version]
        for each in known:
            freed = self._deletions.pop(each, [])
            for deletion in freed:
                self._left[deletion.identifier] = self._readers_kept_by(deletion)
            known.extend(deletion.identifier for deletion in freed)
        return known
