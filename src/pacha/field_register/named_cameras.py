"""How her resolutions of an import's doubts name cameras and give end dates.

A coordinator resolves some doubts of UC-13 E14.1 by naming a camera (E14.2). The confirmation
names the deployments and doubts that the preview showed, but a named camera moves visits
between deployments. The import therefore walks the entries again with her names, and carries
her confirmation over to what that walk builds. Pure functions hold the rules, so the service
only reads and records, and nothing is fixed that she did not choose (D-652).
"""

import dataclasses
from collections.abc import Collection, Mapping, Sequence
from typing import Final

from pacha.field_register.import_doubts import Naming, ShownDeployment
from pacha.field_register.import_views import planned_visit_id
from pacha.field_register.imports import doubt_id
from pacha.shared_kernel.dtos import (
    BuiltDeployment,
    DoubtResolution,
    ImportConfirmation,
    ImportDoubt,
)
from pacha.shared_kernel.enumerations import DoubtKind
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, ImportDoubtId, VisitId

# The doubts that naming a camera resolves (UC-13 E14.1).
_CAMERA_DOUBTS: Final = frozenset(
    {
        DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT,
        DoubtKind.SAME_CAMERA_AT_TWO_PLACES,
        DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL,
        DoubtKind.VISIT_WITHOUT_DEPLOYMENT,
    }
)
# The doubts that mark a visit away from the place of its deployment.
_AWAY_DOUBTS: Final = frozenset(
    {DoubtKind.SAME_CAMERA_AT_TWO_PLACES, DoubtKind.VISIT_WITHOUT_DEPLOYMENT}
)


@dataclasses.dataclass(frozen=True, kw_only=True)
class CameraLabels:
    """The cameras of an import, as labels and as the register's cameras.

    Attributes:
        named: The label under which the walk follows each camera that a resolution names.
        known: The register's camera of each label of the walk that names one.
    """

    named: Mapping[CameraId, str]
    known: Mapping[str, CameraId]


@dataclasses.dataclass(frozen=True, kw_only=True)
class Walked:
    """The deployments that one walk offers, with the preview of each.

    Attributes:
        shown: The deployments, in the walk's order.
        views: The preview of each, with its doubts, by its identifier.
    """

    shown: Sequence[ShownDeployment]
    views: Mapping[DeploymentId, BuiltDeployment]


def refuse_unresolved(views: Sequence[BuiltDeployment], confirmation: ImportConfirmation) -> None:
    """Refuse a confirmation that leaves a doubt without a resolution PACHA can record (P3).

    PACHA never fixes a visit silently, so each doubt of a confirmed deployment needs her
    resolution (UC-13 E14, D-652). The resolution must also give what its case needs: a camera
    for an entry without one, a camera or an end date for one camera at two places, and a
    camera or the fix for a visit without a deployment.

    Raises:
        ValueError: A doubt has no resolution, or its resolution does not fit its case.
    """
    resolutions = {r.doubt: r for r in confirmation.doubt_resolutions}
    for view in views:
        for doubt in view.doubts:
            named = f"the doubt {doubt.doubt} ({doubt.kind.value}) of {view.built_deployment}"
            resolution = resolutions.get(doubt.doubt)
            if resolution is None:
                message = f"{named} has no resolution, and PACHA fixes no visit silently"
                raise ValueError(message)
            if refusal := _misfit(doubt.kind, resolution):
                message = f"{named} {refusal}"
                raise ValueError(message)


def _misfit(kind: DoubtKind, resolution: DoubtResolution) -> str | None:
    """Say why a resolution does not fit a doubt's case; None when it fits."""
    camera, date = resolution.camera, resolution.end_date
    if camera is not None and kind not in _CAMERA_DOUBTS:
        return "takes no camera"
    if kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES and (camera is None) == (date is None):
        return "needs a camera or an end date, one of the two"
    if camera is not None:
        return None
    if kind is DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL:
        return "needs the camera that she names"
    # A deployment without its placement has no start in a resolution, and a visit without a
    # deployment joins the open one only by the fix (UC-13 E14.1, row FRC-3).
    fix_only = {DoubtKind.PLACEMENT_NOT_IN_REGISTER, DoubtKind.VISIT_WITHOUT_DEPLOYMENT}
    if kind in fix_only and not resolution.accepted_fix:
        return "can be recorded only with its proposed fix"
    return None


def refuse_split_swaps(
    shown: Sequence[ShownDeployment], confirmed: Collection[DeploymentId]
) -> None:
    """Refuse a confirmation of only one side of a swap that brings a camera.

    A swap is one visit that ends a deployment and starts another, as add_visit_by_hand records
    it (D-613). The walk opens nothing for a swap that the register holds, so a side left out
    would never be offered again.

    Raises:
        ValueError: She confirmed one of the two deployments without the other.
    """
    for one in shown:
        if one.follows is None:
            continue
        old, new = one.follows.deployment, one.planned.id
        if (old in confirmed) != (new in confirmed):
            message = (
                f"a swap ends the deployment {old} and starts {new}, so PACHA records nothing: "
                "confirm both or neither"
            )
            raise ValueError(message)


def naming_of(walked: Walked, confirmation: ImportConfirmation, labels: CameraLabels) -> Naming:
    """Give the cameras that her resolutions name for the entries of confirmed deployments.

    A camera named for one camera at two places takes the visits at the later place, which
    are the later placement and the visits there. The visits at the earlier place then stay
    with the first camera, whose earlier deployment runs on without a missing retrieval. A
    camera named for a swap is the one that the swap brings. A camera named for a visit without
    a deployment takes that visit, and one named for an entry without a label takes all the
    visits of its deployment (UC-13 E14.1).

    Args:
        walked: The deployments that the preview showed.
        confirmation: What she confirmed, already checked by ``refuse_unresolved``.
        labels: The cameras of the walk and of her resolutions.

    Returns:
        The names; empty when no resolution names a camera.

    Raises:
        ValueError: A resolution names the camera that the deployment has already, or two
            resolutions give one visit two cameras.
    """
    resolutions = {r.doubt: r for r in confirmation.doubt_resolutions}
    cameras: dict[str, str] = {}
    brought: dict[str, str] = {}
    for one in walked.shown:
        if one.planned.id not in confirmation.confirmed_deployments:
            continue
        view = walked.views[one.planned.id]
        _refuse_two_answers(view, resolutions)
        for doubt in view.doubts:
            camera = resolutions[doubt.doubt].camera
            if camera is None:
                continue
            own = labels.known.get(one.planned.built.camera_label)
            if own == camera:
                message = f"the doubt {doubt.doubt} needs another camera than the one it has"
                raise ValueError(message)
            label = labels.named[camera]
            if doubt.kind is DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT:
                brought[_entry_of(one, doubt)] = label
                continue
            for entry in _entries_moved(one, view, doubt):
                if cameras.setdefault(entry, label) != label:
                    message = f"the entry {entry} takes two cameras, and a visit has one"
                    raise ValueError(message)
    return Naming(cameras=cameras, brought=brought)


def _refuse_two_answers(
    view: BuiltDeployment, resolutions: Mapping[ImportDoubtId, DoubtResolution]
) -> None:
    """Refuse two answers to the visits of one camera at two places, which are one case."""
    answers = {
        (resolutions[d.doubt].camera, resolutions[d.doubt].end_date)
        for d in view.doubts
        if d.kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES
    }
    if len(answers) > 1:
        message = (
            f"the visits of {view.built_deployment} at two places take one answer: give the "
            "same camera or the same end date to each"
        )
        raise ValueError(message)


def _entry_of(one: ShownDeployment, doubt: ImportDoubt) -> str:
    """Give the entry whose visit a doubt marks."""
    return next(
        visit.entry.identifier
        for visit in one.planned.built.visits
        if planned_visit_id(visit.entry.identifier) == doubt.visit
    )


def _entries_moved(one: ShownDeployment, view: BuiltDeployment, doubt: ImportDoubt) -> list[str]:
    """Give the entries that a camera named for this doubt takes."""
    if doubt.kind is DoubtKind.VISIT_WITHOUT_DEPLOYMENT:
        return [_entry_of(one, doubt)]
    entries = [visit.entry.identifier for visit in one.planned.built.visits]
    if doubt.kind is DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL:
        return entries
    away = {d.visit for d in view.doubts if d.kind in _AWAY_DOUBTS}
    return [entry for entry in entries if planned_visit_id(entry) not in away]


def date_the_earlier(walked: Walked, confirmation: ImportConfirmation) -> ImportConfirmation:
    """Give the earlier deployment of one camera at two places the end date she gave (Q64).

    Keeping one camera, her date for that doubt ends the earlier deployment, whose missing
    retrieval the later placement showed. A date that she gave for that missing retrieval
    itself wins, since it names the deployment.

    Args:
        walked: The deployments that the preview showed.
        confirmation: Her confirmation, already checked by ``refuse_unresolved``.

    Returns:
        The confirmation with the date on the missing retrieval of each such deployment.

    Raises:
        ValueError: The earlier deployment is none that she confirmed, so her date would end
            nothing.
    """
    resolutions = {r.doubt: r for r in confirmation.doubt_resolutions}
    for position, one in enumerate(walked.shown):
        if one.planned.id not in confirmation.confirmed_deployments:
            continue
        for doubt in walked.views[one.planned.id].doubts:
            end = resolutions[doubt.doubt].end_date
            if doubt.kind is not DoubtKind.SAME_CAMERA_AT_TWO_PLACES or end is None:
                continue
            target = _earlier_retrieval(walked, position, confirmation)
            given = resolutions[target]
            if given.end_date is None:
                resolutions[target] = given.model_copy(update={"end_date": end})
    return confirmation.model_copy(update={"doubt_resolutions": tuple(resolutions.values())})


def _earlier_retrieval(
    walked: Walked, position: int, confirmation: ImportConfirmation
) -> ImportDoubtId:
    """Give the missing-retrieval doubt that the deployment at this position shows as earlier."""
    one = walked.shown[position]
    # The preview shows the recorded deployment's doubt on the placement that leaves it open.
    for doubt in walked.views[one.planned.id].doubts:
        if doubt.kind is DoubtKind.MISSING_RETRIEVAL and doubt.built_deployment != one.planned.id:
            return doubt.doubt
    label = one.planned.built.camera_label
    earlier = [
        other
        for other in walked.shown[:position]
        if other.planned.built.camera_label == label and other.planned.missing_retrieval
    ]
    if not earlier or earlier[-1].planned.id not in confirmation.confirmed_deployments:
        message = (
            f"the end date for {one.planned.id} ends the earlier deployment of its camera: "
            "confirm that deployment too"
        )
        raise ValueError(message)
    return doubt_id(DoubtKind.MISSING_RETRIEVAL, earlier[-1].planned.id)


def carry_over(
    confirmation: ImportConfirmation, before: Walked, after: Walked
) -> ImportConfirmation:
    """Carry her confirmation to the deployments that the walk builds with her cameras.

    A deployment of the second walk is confirmed when the deployments that held its visits in
    the preview are confirmed. Her resolution of a doubt follows the same case and visit, so a
    visit that she moves to a camera standing elsewhere keeps her answer. A doubt that the
    second walk adds is one she has not seen, so PACHA refuses it rather than fix it silently
    (D-652).

    Args:
        confirmation: Her confirmation of the preview.
        before: The deployments that the preview showed.
        after: The deployments that the walk builds with her cameras.

    Returns:
        The confirmation in the identifiers of the second walk.

    Raises:
        ValueError: A deployment mixes visits of deployments that she confirmed and did not,
            or it carries a doubt that the preview did not show.
    """
    owner = {
        visit.entry.identifier: one.planned.id
        for one in before.shown
        for visit in one.planned.built.visits
    }
    ticked = confirmation.confirmed_deployments
    by_id = {r.doubt: r for r in confirmation.doubt_resolutions}
    by_case = {
        _case(one, doubt): by_id[doubt.doubt]
        for one in before.shown
        if one.planned.id in ticked
        for doubt in before.views[one.planned.id].doubts
    }
    confirmed: set[DeploymentId] = set()
    resolutions: list[DoubtResolution] = []
    for one in after.shown:
        owners = {owner[entry] for entry in one.entry_ids}
        if not owners & ticked:
            continue
        if owners - ticked:
            message = (
                f"the cameras you named join visits of deployments that are not confirmed, "
                f"such as {min(owners - ticked)}: confirm them too"
            )
            raise ValueError(message)
        confirmed.add(one.planned.id)
        resolutions.extend(
            _carried(doubt, by_id, by_case.get(_case(one, doubt)))
            for doubt in after.views[one.planned.id].doubts
        )
    return confirmation.model_copy(
        update={
            "confirmed_deployments": frozenset(confirmed),
            "doubt_resolutions": tuple(resolutions),
        }
    )


def _carried(
    doubt: ImportDoubt,
    by_id: Mapping[ImportDoubtId, DoubtResolution],
    same_case: DoubtResolution | None,
) -> DoubtResolution:
    """Give her resolution of a doubt of the second walk, under that doubt's identifier."""
    found = by_id.get(doubt.doubt) or same_case
    if found is None:
        message = (
            f"the cameras you named raise a doubt that the preview did not show: {doubt.reason} "
            "Name another camera, or record the deployment by hand."
        )
        raise ValueError(message)
    return found.model_copy(update={"doubt": doubt.doubt})


def _case(one: ShownDeployment, doubt: ImportDoubt) -> tuple[DoubtKind, VisitId]:
    """Name a doubt by its case and the visit it marks, or the first one of its deployment."""
    return doubt.kind, doubt.visit or planned_visit_id(one.entry_ids[0])
