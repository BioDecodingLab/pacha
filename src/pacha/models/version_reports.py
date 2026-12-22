"""The report and the summary of a dataset version, which the screens of UC-08 and UC-38 show.

A report puts the version's own rows beside what the other modules' views say today: the person's
name, the fields' names, the stations' places and the media's state. A version never keeps those,
since each changes after the version is saved (D-1038, D-906). The rules that shape the report are
pure functions of the rows and the views' answers, so a test checks each without a file (C15 of
D-1066).
"""

import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from pacha.models.datasets import GROUPS, VALIDATION_GROUP, Placement
from pacha.models.ports import StationTexts, VersionViews
from pacha.models.version_reads import CarriedRow, DetectorRow, VersionReads, VersionRow
from pacha.models.version_store import VersionStore
from pacha.shared_kernel import dtos
from pacha.shared_kernel.enumerations import (
    DeletionBlocker,
    SplitNoteKind,
    SplitPart,
)
from pacha.shared_kernel.identifiers import (
    FieldValueId,
    ObservationFieldId,
    PersonId,
    StationId,
    SurveyId,
)

HELD_BACK_GROUP: int = 1
"""The group of the held-back stations (D-658)."""

_BLOCKERS: dict[str, DeletionBlocker] = {
    "TrainingRun": DeletionBlocker.TRAINING_RUN_NAMES_VERSION,
    "Evaluation": DeletionBlocker.EVALUATION_RESTS_ON_VERSION,
    "ModelDeclaringIt": DeletionBlocker.MODEL_DECLARES_VERSION,
    "ExtendingVersion": DeletionBlocker.ANOTHER_VERSION_EXTENDS_IT,
}
"""The blocker that each kind of use of a version makes, as the store names the kinds (D-527)."""


def deletion_blockers(uses: Iterable[str]) -> tuple[DeletionBlocker, ...]:
    """Name each kind of work that keeps a version from deletion, once, in a fixed order.

    Args:
        uses: The kinds of use that ``VersionStore.uses_of`` gives, one for each piece of work.

    Returns:
        The blockers, in the order of their enumeration, so that two readers see one list.
    """
    found = {_BLOCKERS[use] for use in uses}
    return tuple(blocker for blocker in DeletionBlocker if blocker in found)


def part_of(group: int | None) -> SplitPart:
    """Tell which part of the split a station's group is, for a station that has a place.

    Group 1 holds the stations that no run sees, group 2 validates, and groups 3 to 5 train. A
    station with no placement, as in a version saved without a fair split, trains (D-658, D-819,
    D-659).

    Args:
        group: The station's group, or None for a station that the version placed in no group.

    Returns:
        Where the station's tracks stand in the split: unseen, validating or training.
    """
    if group == HELD_BACK_GROUP:
        return SplitPart.UNSEEN
    if group == VALIDATION_GROUP:
        return SplitPart.VALIDATION
    return SplitPart.TAUGHT


def split_notes(
    version: VersionRow, carried: Collection[CarriedRow], *, replaces_line: bool
) -> tuple[dtos.SplitNote, ...]:
    """List what a version says of its split and its labels (UC-38 main.2, UC-08 E3, E4).

    The version keeps no record of the checks that a kept split fails, nor of the categories that
    no held-back station records, so those two notes wait until it does (DV15 of the design page).

    Args:
        version: The version's row.
        carried: The fields that the version carries, with the agreement of each.
        replaces_line: Whether its line replaces an earlier line drawn on the same scope.

    Returns:
        The notes: no fair split, no agreement figure, and a fresh draw that does not compare.
    """
    notes: list[dtos.SplitNote] = []
    if not version.has_test_stations:
        notes.append(_note(SplitNoteKind.NO_FAIR_SPLIT))
    if not any(row.agreement is not None for row in carried if row.is_target):
        notes.append(_note(SplitNoteKind.NO_AGREEMENT_FIGURE))
    if version.parent is None and replaces_line:
        notes.append(_note(SplitNoteKind.FRESH_DRAW_NOT_COMPARABLE))
    return tuple(notes)


def _note(kind: SplitNoteKind) -> dtos.SplitNote:
    """Build a note that names no category and no station."""
    return dtos.SplitNote(kind=kind, category=None, station=None, test_share=None)


def _value_of(count: dtos.CategoryCount) -> FieldValueId:
    """Turn the text of a category's value back into its identifier."""
    return FieldValueId(uuid.UUID(count.category.value))


def matches(
    version: VersionRow,
    carried: Iterable[CarriedRow],
    survey: SurveyId | None,
    period: dtos.Period | None,
    target_field: ObservationFieldId | None,
) -> bool:
    """Tell whether a version belongs to the survey, period and target field that a list names.

    A version matches a period when its scope period overlaps it, so a version with no scope
    period matches no period. An argument left empty matches every version (UC-38 main.1).

    Args:
        version: The version's row.
        carried: The fields that the version carries, with the agreement of each.
        survey: The survey, or None for any.
        period: The period, or None for any.
        target_field: A field that the version must learn, or None for any.

    Returns:
        Whether the version matches all three.
    """
    scope = version.scope_period
    return (
        (survey is None or survey in version.surveys)
        and (
            period is None
            or (scope is not None and scope.start <= period.end and scope.end >= period.start)
        )
        and (
            target_field is None
            or any(row.is_target and row.field == target_field for row in carried)
        )
    )


def examples_change(
    parent: Iterable[dtos.CategoryCount], version: Iterable[dtos.CategoryCount]
) -> tuple[tuple[FieldValueId, ...], tuple[FieldValueId, ...], tuple[dtos.ExamplesChange, ...]]:
    """Compare the examples per category of a parent with those of its extension (UC-38 main.2).

    Args:
        parent: The counts of the parent.
        version: The counts of the extension.

    Returns:
        The categories that the extension adds, the categories that it drops and the examples of
        each category in the parent and in the extension, by category.
    """
    before = {_value_of(count): count.examples or 0 for count in parent}
    after = {_value_of(count): count.examples or 0 for count in version}
    return (
        tuple(sorted(set(after) - set(before), key=str)),
        tuple(sorted(set(before) - set(after), key=str)),
        tuple(
            dtos.ExamplesChange(
                category=value, in_parent=before.get(value, 0), in_version=after.get(value, 0)
            )
            for value in sorted(set(before) | set(after), key=str)
        ),
    )


@dataclass(frozen=True, slots=True)
class _Naming:
    """The names that one reader sees for the stations and the fields of one version."""

    places: Mapping[StationId, StationTexts]
    fields: Mapping[ObservationFieldId, str]


class VersionReports:
    """Builds the report and the summary of a dataset version from its rows and the views."""

    def __init__(self, reads: VersionReads, store: VersionStore, views: VersionViews) -> None:
        """Keep the reads of the module's file and the views of the other modules.

        Args:
            reads: The reads of the version rows.
            store: The reads of a version's placements and uses.
            views: What the other modules' views say of the version's people, fields, stations
                and media.
        """
        self._reads = reads
        self._store = store
        self._views = views

    def matching(
        self,
        survey: SurveyId | None,
        period: dtos.Period | None,
        target_field: ObservationFieldId | None,
    ) -> list[VersionRow]:
        """List the versions that match a survey, period and target field, the newest first.

        Args:
            survey: The survey, or None for any.
            period: The period, or None for any.
            target_field: The target field, or None for any.

        Returns:
            The versions, by the time they were saved.
        """
        return [
            found
            for found in self._reads.all()
            if matches(found, self._reads.carried(found.id), survey, period, target_field)
        ]

    def report(self, version: VersionRow, reader: PersonId) -> dtos.DatasetVersionReport:
        """Build the full report of a version (UC-38 main.2).

        Args:
            version: The version's row.
            reader: The person who reads, whose role decides how much of a locality she sees.

        Returns:
            The report, built from the file's rows and the views' texts.
        """
        carried = self._reads.carried(version.id)
        placements = self._store.kept_split(version.id).placements
        names = self._naming(version, reader)
        author = self._views.author_of(version.generated_by, version.saved_at)
        held = self._views.held_media(self._reads.held(version.id))
        uses = self._store.uses_of(version.id)
        blockers = deletion_blockers(uses)
        replaces = self._reads.replaced_line(version.line)
        categories = self._views.category_counts(version.observations, _targets(carried))
        return dtos.DatasetVersionReport(
            version=version.id,
            name=version.name,
            hash=version.hash,
            line=self._reads.line_name(version.line),
            parent=None if version.parent is None else self._reads.name_of(version.parent),
            replaces_line=replaces,
            generated_on=version.saved_at.date(),
            generated_by=author.display_name,
            generated_by_role=author.role,
            request=None
            if version.retraining_request is None
            else self._reads.request(version.retraining_request),
            scope=dtos.DatasetScope(
                surveys=version.surveys,
                deployments=version.scope_deployments,
                period=version.scope_period,
            ),
            target_fields=_named(names.fields, carried, is_target=True),
            other_fields=_named(names.fields, carried, is_target=False),
            evidence_level=version.evidence_level,
            detector=_detector_used(self._reads.detectors(version.id)),
            media_showing_people=held.showing_people if version.people_media_included else None,
            categories=categories,
            stations=_station_parts(version, placements, names.places),
            runs=self._reads.runs(version.id),
            evaluations=tuple(
                dtos.EvaluationOfVersion(evaluation=found, model=model)
                for found, model in self._reads.evaluations(version.id)
            ),
            deletable=not blockers,
            deletion_blockers=blockers,
            labels_changed=version.labels_changed_today,
            media_moved=held.moved,
            restricted_fields=tuple(
                sorted(
                    names.fields[field]
                    for field in self._views.restricted_among(version.fields, version.saved_at)
                )
            ),
            blanked_values=version.blanked_values,
            split_notes=split_notes(version, carried, replaces_line=replaces is not None),
            changes_from_parent=self._changes_from(version, placements, categories, names, carried),
            no_longer_in_use=self._reads.no_longer_in_use(version),
            absent_media=held.absent,
        )

    def summary(self, version: VersionRow, reader: PersonId) -> dtos.DatasetVersionSummary:
        """Build the summary of a version, which the screen of UC-08 shows (UC-08 main.5).

        Args:
            version: The version's row.
            reader: The person who reads.

        Returns:
            The summary. A saved version keeps no list of the checks that its draw passed and no
            count of its draws, so its split shows the placements, the groups and the order only.
        """
        carried = self._reads.carried(version.id)
        placements = self._store.kept_split(version.id).placements
        names = self._naming(version, reader)
        return dtos.DatasetVersionSummary(
            version=version.id,
            line=self._reads.line_name(version.line),
            number=version.number,
            hash=version.hash,
            parent_version=version.parent,
            author=version.generated_by,
            target_fields=frozenset(_targets(carried)),
            categories=self._views.category_counts(version.observations, _targets(carried)),
            split=_split_of(version, placements, names.places),
            agreement=tuple(
                dtos.FieldAlpha(field=row.field, alpha=row.agreement)
                for row in carried
                if row.agreement is not None
            ),
            media_excluded=tuple(
                dtos.ExcludedMedium(media=medium, reason=reason)
                for medium, reason in self._reads.excluded(version.id)
            ),
            frames_per_second=version.frames_per_second,
            crops_per_track=version.crops_per_track,
            detectors=tuple(
                dtos.DetectorUse(
                    detector=found.detector,
                    threshold=found.threshold,
                    sequences_drawn=found.sequences_drawn,
                )
                for found in self._reads.detectors(version.id)
            ),
            evidence_level=version.evidence_level,
            no_test_at_new_place=not version.has_test_stations,
        )

    def _naming(self, version: VersionRow, reader: PersonId) -> _Naming:
        """Ask the views for the stations' places and the fields' names that the reader sees."""
        return _Naming(
            places=self._views.places_of(version.stations, reader),
            fields=self._views.field_names(version.fields),
        )

    def _changes_from(
        self,
        version: VersionRow,
        placements: Collection[Placement],
        categories: Collection[dtos.CategoryCount],
        names: _Naming,
        carried: Collection[CarriedRow],
    ) -> dtos.ParentChanges | None:
        """Compare a version with the version that it extends, or give None for a fresh draw."""
        if version.parent is None:
            return None
        parent = self._reads.parent_of(version.parent)
        if parent is None:
            return None
        parent_held = {
            found.station
            for found in self._store.kept_split(parent.id).placements
            if found.group == HELD_BACK_GROUP
        }
        added, removed, examples = examples_change(
            self._views.category_counts(parent.observations, _targets(carried)), categories
        )
        return dtos.ParentChanges(
            categories_added=added,
            categories_removed=removed,
            examples=examples,
            kept_stations=tuple(
                sorted(
                    names.places[found.station].name
                    for found in placements
                    if found.group == HELD_BACK_GROUP and found.station in parent_held
                )
            ),
            new_stations=tuple(
                dtos.NewStationDraw(
                    station=names.places[found.station].name,
                    draw=found.draw,
                    share=version.test_share,
                    to_test=found.group == HELD_BACK_GROUP,
                )
                for found in placements
                if found.draw is not None
            ),
            answers_used=len(version.observations),
        )


def _targets(carried: Iterable[CarriedRow]) -> list[ObservationFieldId]:
    """List the fields that the version learns."""
    return [row.field for row in carried if row.is_target]


def _named(
    names: Mapping[ObservationFieldId, str], carried: Iterable[CarriedRow], *, is_target: bool
) -> tuple[str, ...]:
    """Give the names of the fields that the version learns, or of those that ride along."""
    return tuple(sorted(names[row.field] for row in carried if row.is_target is is_target))


def _detector_used(rows: Sequence[DetectorRow]) -> dtos.DetectorUsed:
    """Give the detector that drew the most sequences, or an empty one for a version with none."""
    if not rows:
        return dtos.DetectorUsed(detector="", threshold=0.0)
    return dtos.DetectorUsed(detector=rows[0].name, threshold=rows[0].threshold)


def _station_parts(
    version: VersionRow, placements: Collection[Placement], places: Mapping[StationId, StationTexts]
) -> tuple[dtos.StationPart, ...]:
    """Give each station of the version with its code, locality and part of the split."""
    group_of = {found.station: found.group for found in placements}
    return tuple(
        dtos.StationPart(
            station=places[station].name,
            locality=places[station].locality,
            part=part_of(group_of.get(station)),
        )
        for station in sorted(version.stations, key=lambda found: places[found].name)
    )


def _split_of(
    version: VersionRow, placements: Collection[Placement], places: Mapping[StationId, StationTexts]
) -> dtos.SplitPreview:
    """Give the split that a saved version holds: its groups, places and random order."""
    by_group: dict[int, set[StationId]] = {}
    for found in placements:
        by_group.setdefault(found.group, set()).add(found.station)
    return dtos.SplitPreview(
        held_back_stations=frozenset(by_group.get(HELD_BACK_GROUP, set())),
        groups=tuple(
            dtos.StationGroup(group=group, stations=frozenset(stations))
            for group, stations in sorted(by_group.items())
            if group <= GROUPS
        ),
        station_places=tuple(
            dtos.DatasetStationPlace(
                station=station, locality=places[station].locality, habitat=places[station].habitat
            )
            for station in sorted(version.stations, key=str)
        ),
        checks_passed=frozenset(),
        draws_made=0,
        random_order=tuple(
            found.station for found in sorted(placements, key=lambda found: found.draw_order)
        ),
    )
