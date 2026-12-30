"""How her resolutions of an import's doubts name cameras and give end dates.

A coordinator resolves some doubts of UC-13 E14.1 by naming a camera (E14.2). The confirmation
names the deployments and doubts that the preview showed, but a named camera moves visits
between deployments. The import therefore walks the entries again with her names, and carries
her confirmation over to what that walk builds. Pure functions hold the rules, so the service
only reads and records, and nothing is fixed that she did not choose (D-652).
"""

import dataclasses
from collections.abc import Collection, Mapping, Sequence
from typing import TYPE_CHECKING, Final

from pacha.field_register.entries import EntryVisit
from pacha.field_register.import_doubts import Naming, Place, ShownDeployment, WalkPlaces
from pacha.field_register.import_views import planned_visit_id
from pacha.field_register.imports import doubt_id
from pacha.shared_kernel.dtos import (
    BuiltDeployment,
    DoubtResolution,
    ImportConfirmation,
    ImportDoubt,
)
from pacha.shared_kernel.enumerations import DoubtKind, VisitAction
from pacha.shared_kernel.identifiers import CameraId, DeploymentId, ImportDoubtId, VisitId

if TYPE_CHECKING:
    import datetime as dt

# The doubts that naming a camera resolves (UC-13 E14.1).
_CAMERA_DOUBTS: Final = frozenset(
    {
        DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT,
        DoubtKind.SAME_CAMERA_AT_TWO_PLACES,
        DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL,
        DoubtKind.VISIT_WITHOUT_DEPLOYMENT,
    }
)
# The doubts of a move that brings a camera to its new place from somewhere else (E14.1).
_MOVED_IN: Final = frozenset({DoubtKind.MOVE_TO_NEW_STATION, DoubtKind.VISIT_WITHOUT_DEPLOYMENT})
# The visits that take a camera out of the place where they happen (D-613).
_TAKES_OUT: Final = frozenset({VisitAction.RETRIEVAL, VisitAction.SWAP})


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


def share_swap_doubts(
    shown: Sequence[ShownDeployment], views: Sequence[BuiltDeployment]
) -> tuple[BuiltDeployment, ...]:
    """List on every side of a swap the doubts of all its sides (UC-13 V9.3, E14.1).

    She confirms the deployments without doubts at once, and PACHA refuses one side of a swap
    alone. A side without a doubt of its own therefore shows the doubts of the others, and a
    chain of swaps shares them along its whole length.

    Args:
        shown: The deployments of the walk that the preview offers.
        views: The preview of each, with its own doubts.

    Returns:
        The previews, each with its own doubts first and then those of the other sides.
    """
    sides = {view.built_deployment: {view.built_deployment} for view in views}
    for one in shown:
        if one.follows is not None and one.follows.deployment in sides:
            joined = sides[one.follows.deployment] | sides[one.planned.id]
            sides.update(dict.fromkeys(joined, joined))
    shared = []
    for view in views:
        others = tuple(
            doubt
            for other in views
            if other is not view and other.built_deployment in sides[view.built_deployment]
            for doubt in other.doubts
        )
        shared.append(view.model_copy(update={"doubts": view.doubts + others}))
    return tuple(shared)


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


def naming_of(
    walked: Walked, confirmation: ImportConfirmation, labels: CameraLabels, places: WalkPlaces
) -> Naming:
    """Give the cameras that her resolutions name for the entries of confirmed deployments.

    A camera named for one camera at two places takes what follows the placement or swap that
    left the earlier deployment open, except the visits at the earlier place. Those stay with
    the first camera, whose earlier deployment then runs on without a missing retrieval. The
    named camera's share ends once a retrieval or a swap at the earlier place takes the first
    camera out, because that camera is then free to be placed again. The named camera still
    keeps the visits at the place where it stands, until it is taken out or the first camera
    arrives.

    Once a retrieval or a swap takes the named camera out, wherever its entry is typed, later
    deployments keep the preview's camera. The named camera comes back with a placement or a
    swap away from the earlier place while the first camera stands there, or when she names it
    for a deployment's first visit or its two places (row FRN-13 of
    docs/design/field-register.md).

    A camera named for a swap is the one that the swap brings. A camera named for a visit
    without a deployment takes that visit, and one named for an entry without a label takes the
    other visits of its deployment (UC-13 E14.1).

    Args:
        walked: The deployments that the preview showed.
        confirmation: What she confirmed, already checked by ``refuse_unresolved``.
        labels: The cameras of the walk and of her resolutions.
        places: What places each visit, to tell the visits at the earlier place.

    Returns:
        The names; empty when no resolution names a camera.

    Raises:
        ValueError: A resolution names the camera that the deployment has already, one case of
            two places gets two answers, two resolutions give one visit two cameras, the camera
            named for a missing label gets none of its visits, or a swap would bring the camera
            that it takes out.
    """
    resolutions = {r.doubt: r for r in confirmation.doubt_resolutions}
    ticked = [s for s in walked.shown if s.planned.id in confirmation.confirmed_deployments]
    _refuse_two_answers(walked, ticked, resolutions)
    answered = [
        _Answered(
            one=one,
            doubt=doubt,
            label=_other_label(one, doubt, camera, labels),
        )
        for one in ticked
        for doubt in walked.views[one.planned.id].doubts
        if (camera := resolutions[doubt.doubt].camera) is not None
    ]
    cameras, apart, brought = _claimed(walked, answered, places)
    for entry, label in apart.items():
        if cameras.setdefault(entry, label) != label:
            message = f"the entry {entry} takes two cameras, and a visit has one"
            raise ValueError(message)
    _refuse_unused_labels(answered, cameras)
    if any(cameras.get(entry) == label for entry, label in brought.items()):
        message = "a swap cannot bring the camera that it takes out: name another one"
        raise ValueError(message)
    return Naming(cameras=cameras, brought=brought)


@dataclasses.dataclass(frozen=True, kw_only=True)
class _Answered:
    """A doubt that she answered with a camera, with the label that the walk follows it under."""

    one: ShownDeployment
    doubt: ImportDoubt
    label: str


@dataclasses.dataclass(frozen=True, kw_only=True)
class _OwnAnswers:
    """Her answers that concern one visit or one deployment.

    Attributes:
        visits: The label that she names for each visit without a deployment, by its entry.
        two_places: Each deployment to whose two places she gives a camera, with that camera's
            label.
    """

    visits: Mapping[str, str]
    two_places: Collection[tuple[DeploymentId, str]]


def _other_label(
    one: ShownDeployment, doubt: ImportDoubt, camera: CameraId, labels: CameraLabels
) -> str:
    """Give the label of the camera that she names, which the deployment must not have yet.

    Raises:
        ValueError: The deployment holds that camera already.
    """
    if labels.known.get(one.planned.built.camera_label) == camera:
        message = f"the doubt {doubt.doubt} needs another camera than the one it has"
        raise ValueError(message)
    return labels.named[camera]


def _refuse_unused_labels(answered: Sequence[_Answered], cameras: Mapping[str, str]) -> None:
    """Refuse a camera for a missing label that her other answers leave without a visit.

    Her answer for one visit wins over her answer for the deployment, so answers for every
    visit would drop the camera of the label without a word (D-652).

    Raises:
        ValueError: The camera named for a missing label holds none of the deployment's visits.
    """
    for given in answered:
        if given.doubt.kind is not DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL:
            continue
        visits = given.one.planned.built.visits
        if all(cameras[visit.entry.identifier] != given.label for visit in visits):
            message = (
                f"your answers give every visit of {given.one.planned.id} another camera than "
                "the one you named for its missing label: name that one for a visit too"
            )
            raise ValueError(message)


def _claimed(
    walked: Walked, answered: Sequence[_Answered], places: WalkPlaces
) -> tuple[dict[str, str], dict[str, str], dict[str, str]]:
    """Give the entries and the swaps that each named camera takes.

    Returns:
        The camera of each entry that a visit or a whole deployment gives, that of each entry
        that a case of two places gives, and the camera that each swap brings.
    """
    # Her answer for one visit wins over an answer that covers its whole deployment or case.
    own = _OwnAnswers(
        visits={
            _visit_of(a.one, a.doubt).entry.identifier: a.label
            for a in answered
            if a.doubt.kind is DoubtKind.VISIT_WITHOUT_DEPLOYMENT
        },
        two_places={
            (a.one.planned.id, a.label)
            for a in answered
            if a.doubt.kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES
        },
    )
    cameras: dict[str, str] = {}
    apart: dict[str, str] = {}
    brought: dict[str, str] = {}
    splits: list[_Answered] = []
    for given in answered:
        match given.doubt.kind:
            case DoubtKind.SWAP_WITHOUT_CAMERA_BROUGHT:
                brought[_visit_of(given.one, given.doubt).entry.identifier] = given.label
            case DoubtKind.VISIT_WITHOUT_DEPLOYMENT:
                cameras[_visit_of(given.one, given.doubt).entry.identifier] = given.label
            case DoubtKind.ENTRY_WITHOUT_CAMERA_LABEL:
                for visit in given.one.planned.built.visits:
                    cameras.setdefault(visit.entry.identifier, given.label)
            case _:
                # Cases come in the walk's order, so a later one takes over what follows it.
                entries, swaps = _after_the_split(walked, given, places, own)
                apart.update({e: given.label for e in entries if e not in own.visits})
                brought.update(dict.fromkeys(swaps, given.label))
                splits.append(given)
    # Applied after every case, so that a later one cannot take a camera's visits from the
    # place where it still stands (UC-13 E14.1).
    for given in splits:
        kept = _kept_where_it_stands(
            _from_the_split(walked, given.one), places, given.label, apart | cameras, brought
        )
        apart.update(dict.fromkeys(kept, given.label))
    return cameras, apart, brought


def _refuse_two_answers(
    walked: Walked,
    ticked: Sequence[ShownDeployment],
    resolutions: Mapping[ImportDoubtId, DoubtResolution],
) -> None:
    """Refuse two answers to one case of a camera at two places.

    The case covers every visit at the earlier place until the camera's next placement, or the
    next swap that brings it, even when moves spread those visits over several deployments.
    """
    answers: dict[tuple[str, int], set[tuple[CameraId | None, dt.datetime | None]]] = {}
    for one in ticked:
        for doubt in walked.views[one.planned.id].doubts:
            if doubt.kind is DoubtKind.SAME_CAMERA_AT_TWO_PLACES:
                given = resolutions[doubt.doubt]
                case = (one.planned.built.camera_label, one.stretch)
                answers.setdefault(case, set()).add((given.camera, given.end_date))
    for (label, _), given_answers in answers.items():
        if len(given_answers) > 1:
            message = (
                f"the visits of {label} at two places take one answer: give the same camera or "
                "the same end date to each"
            )
            raise ValueError(message)


def _visit_of(one: ShownDeployment, doubt: ImportDoubt) -> EntryVisit:
    """Give the visit that a doubt marks."""
    return next(
        visit
        for visit in one.planned.built.visits
        if planned_visit_id(visit.entry.identifier) == doubt.visit
    )


def _after_the_split(
    walked: Walked, case: _Answered, places: WalkPlaces, own: _OwnAnswers
) -> tuple[list[str], list[str]]:
    """Give the visits, and the swaps that bring the camera, that its second camera takes.

    They are those of the deployments from the split's stretch on, except at the earlier place.
    The share ends with the stretch in which a retrieval or a swap at the earlier place takes
    the first camera out. A retrieval or a swap for which she names a camera of its own takes
    out that camera instead, so it does not end the share. Once a retrieval or a swap takes the
    second camera out, wherever its entry is typed, the share skips each later deployment until
    one brings that camera back (row FRN-13). ``_kept_where_it_stands`` adds the visits that
    the second camera keeps after its share.

    Args:
        walked: The deployments that the preview showed.
        case: Her answer that gives the second camera to one case of two places.
        places: What places each visit.
        own: Her answers about one visit or one deployment.
    """
    earlier = places.of(_visit_of(case.one, case.doubt).entry)
    later = _from_the_split(walked, case.one)
    taken_out = [
        one.stretch
        for one in later
        for visit in one.planned.built.visits
        if visit.entry.action in _TAKES_OUT
        and visit.entry.identifier not in own.visits
        and places.of(visit.entry) == earlier
    ]
    if taken_out:
        later = [one for one in later if one.stretch <= min(taken_out)]
    entries: list[str] = []
    out = False
    for one in later:
        # A camera that was taken out stands nowhere, so PACHA gives it no later visit that
        # nothing brought it to (D-652).
        if out and not _brings_back(one, case.label, earlier, own):
            continue
        out = False
        for visit in one.planned.built.visits:
            entry = visit.entry.identifier
            away = places.of(visit.entry) != earlier
            if away:
                entries.append(entry)
            # Her answer for the visit says whose it is; else it is the second camera's when
            # it lies away from the earlier place.
            taker = own.visits.get(entry, case.label if away else None)
            if taker == case.label and visit.entry.action in _TAKES_OUT:
                out = True
    swaps = [one.follows.entry for one in later if one.follows and one.place != earlier]
    return entries, swaps


def _brings_back(one: ShownDeployment, label: str, earlier: Place, own: _OwnAnswers) -> bool:
    """Tell whether a deployment brings back the second camera after it was taken out.

    A placement or a swap away from the earlier place does, and so does her naming that camera
    for the deployment's first visit or for its two places (row FRN-13).
    """
    return (
        (one.opens_afresh and one.place != earlier)
        or (one.planned.id, label) in own.two_places
        or any(own.visits.get(v.entry.identifier) == label for v in one.planned.built.visits[:1])
    )


def _from_the_split(walked: Walked, split: ShownDeployment) -> list[ShownDeployment]:
    """Give the deployments of the split's camera from its stretch on, in the walk's order."""
    return [
        one
        for one in walked.shown
        if one.planned.built.camera_label == split.planned.built.camera_label
        and one.stretch >= split.stretch
    ]


def _kept_where_it_stands(
    later: Sequence[ShownDeployment],
    places: WalkPlaces,
    label: str,
    given_to: Mapping[str, str],
    brought: Mapping[str, str],
) -> list[str]:
    """Give the visits at the place where a second camera stands, its share ended or not.

    The camera stands where its last deployment is, until a retrieval or a swap there takes it
    out. A retrieval or a swap that her answers give to it takes it out too, wherever its entry
    is typed. A placement, a swap or a move there from elsewhere brings the first camera to
    that place, and the later visits there are the first camera's. A visit that the preview
    marks as away from its deployment stays where the preview shows it, unless her answers give
    it to the second camera.

    Args:
        later: The deployments of the split's camera from the split's stretch on.
        places: What places each visit.
        label: The label of the second camera.
        given_to: The label that her answers give each entry.
        brought: The label that her answers give the camera of each swap.
    """
    stands: Place | None = None
    kept: list[str] = []
    for one in later:
        claims = given_to if one.follows is None else brought
        if claims.get(one.entry_ids[0]) == label:
            stands = one.place
        elif one.place == stands and _brings_a_camera(one):
            stands = None
        away = {d.entry for d in one.doubts if d.kind is DoubtKind.VISIT_WITHOUT_DEPLOYMENT}
        for visit in one.planned.built.visits:
            entry = visit.entry.identifier
            if given_to.get(entry) != label:
                if places.of(visit.entry) != stands or entry in away:
                    continue
                kept.append(entry)
            if visit.entry.action in _TAKES_OUT:
                stands = None
    return kept


def _brings_a_camera(one: ShownDeployment) -> bool:
    """Tell whether a deployment starts with a camera's arrival, not with a move within reach."""
    first = one.entry_ids[0]
    return one.opens_afresh or any(d.entry == first and d.kind in _MOVED_IN for d in one.doubts)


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
    for one in walked.shown:
        if one.planned.id not in confirmation.confirmed_deployments:
            continue
        for doubt in walked.views[one.planned.id].doubts:
            end = resolutions[doubt.doubt].end_date
            if doubt.kind is not DoubtKind.SAME_CAMERA_AT_TWO_PLACES or end is None:
                continue
            target = _earlier_retrieval(walked, one, confirmation.confirmed_deployments)
            given = resolutions[target]
            if given.end_date is None:
                resolutions[target] = given.model_copy(update={"end_date": end})
    return confirmation.model_copy(update={"doubt_resolutions": tuple(resolutions.values())})


def _earlier_retrieval(
    walked: Walked, split: ShownDeployment, confirmed: Collection[DeploymentId]
) -> ImportDoubtId:
    """Give the missing-retrieval doubt of the deployment that the split's stretch left open.

    That deployment is the one of the previous stretch that misses its retrieval. The register's
    deployment holds no visit of the import, so the preview shows its doubt on the placement
    that leaves it open, which may be an earlier deployment than the split's, after a move.
    """
    same = [
        one
        for one in walked.shown
        if one.planned.built.camera_label == split.planned.built.camera_label
    ]
    left = next(
        (s for s in same if s.stretch == split.stretch - 1 and s.planned.missing_retrieval), None
    )
    if left is None:
        for one in same:
            if one.planned.id not in confirmed:
                continue
            for doubt in walked.views[one.planned.id].doubts:
                recorded = doubt.built_deployment != one.planned.id
                if recorded and doubt.kind is DoubtKind.MISSING_RETRIEVAL:
                    return doubt.doubt
    elif left.planned.id in confirmed:
        return doubt_id(DoubtKind.MISSING_RETRIEVAL, left.planned.id)
    message = (
        f"the end date for {split.planned.id} ends the earlier deployment of its camera: "
        "confirm that deployment too"
    )
    raise ValueError(message)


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
            "Name another camera if this one is wrong, or else record the deployment by hand."
        )
        raise ValueError(message)
    return found.model_copy(update={"doubt": doubt.doubt})


def _case(one: ShownDeployment, doubt: ImportDoubt) -> tuple[DoubtKind, VisitId, bool]:
    """Name a doubt by its case and the visit it marks, or the first one of its deployment.

    One deployment may show its own missing retrieval beside that of a recorded deployment,
    so the name also tells whether the doubt concerns the deployment that shows it.
    """
    own = doubt.built_deployment == one.planned.id
    return doubt.kind, doubt.visit or planned_visit_id(one.entry_ids[0]), own
