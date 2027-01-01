"""Unit tests of the queries that consult sequences, the review queue, a batch and its messages.

Each test arranges the invented world of ``ConsultScene`` (three batches, eight sequences, three
queued fields), asks one query through the service layer and reads the result (UC-52, UC-51 V4).
"""

import datetime as dt
import uuid
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest

from pacha.annotation.consulting import MediumDescription
from pacha.annotation.errors import ConversationNotReadable
from pacha.shared_kernel.dtos import (
    DeploymentView,
    DoubtedField,
    InferenceRequest,
    InferenceScope,
    MediumRecord,
    PartitionFilters,
    ReviewQueue,
    SequenceList,
)
from pacha.shared_kernel.enumerations import (
    FieldProgress,
    FieldReaders,
    FieldState,
    FieldStateFilter,
    FileState,
    InferenceRunState,
    NoProposalsReason,
    PartitionKind,
    ReviewHolding,
    ReviewReason,
    Role,
    SequenceOrder,
    SequenceWhere,
    SpeciesBasis,
    StopReason,
    TrackKind,
)
from pacha.shared_kernel.errors import UnknownIdentifierError
from pacha.shared_kernel.identifiers import (
    BatchId,
    BoundingBoxId,
    FieldOfASequenceId,
    InferenceRunId,
    MediaId,
    ObservationFieldId,
    PersonId,
    SequenceId,
    TrackId,
)
from pacha.shared_kernel.views import CoveringRun
from tests.support.annotation import SEEDED_ARRIVAL
from tests.support.annotation_models import USUAL_RUN
from tests.support.consult_scene import (
    CAMERA,
    DEPLOYMENT,
    NO_FILTERS,
    STATION,
    ConsultScene,
    code_of,
)


@pytest.fixture
def scene(tmp_path: Path) -> Iterator[ConsultScene]:
    with ConsultScene.open(tmp_path) as opened:
        yield opened


def _listing(
    scene: ConsultScene, order: SequenceOrder = SequenceOrder.CAMERA_ORDER, **changes: object
) -> SequenceList:
    filters = NO_FILTERS.model_copy(update=changes)
    return scene.world.service.get_sequence_listing(scene.coordinator, scene.scope, filters, order)


def test_the_listing_counts_what_the_filters_leave_and_what_an_open_batch_holds(
    scene: ConsultScene,
) -> None:
    free = _listing(scene, where=SequenceWhere.IN_NO_BATCH)
    held = _listing(scene, where=SequenceWhere.IN_OPEN_ANNOTATION_BATCH)

    assert (free.match_count, free.in_open_batch) == (2, 0)
    assert (held.match_count, held.in_open_batch) == (6, 6)
    assert {line.open_batch for line in held.lines} == {
        scene.assign.answered.batch,
        scene.assign.fresh.batch,
    }


def test_the_listing_by_who_answered_lists_the_sequences_that_person_answered(
    scene: ConsultScene,
) -> None:
    by_wanda = _listing(scene, answered_by=scene.assign.wanda)
    by_nobody = _listing(scene, answered_by=scene.assign.zoe)

    assert [line.sequence for line in by_wanda.lines] == list(scene.sequences[:2])
    assert by_nobody.match_count == 0


def test_an_empty_listing_names_the_filter_that_leaves_out_the_most(scene: ConsultScene) -> None:
    nothing = _listing(
        scene, where=SequenceWhere.WITH_MEDIUM_UNVERIFIED, answered_by=scene.assign.iker
    )

    assert nothing.lines == ()
    assert nothing.nothing_matches is not None
    assert nothing.nothing_matches.filter_leaving_out_most == "where"
    assert nothing.nothing_matches.matches_without_it == 3  # Iker answered three.


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("species", "deer"),
        ("observation_type", TrackKind.ANIMAL),
        ("species_basis", SpeciesBasis.FINAL),
        ("field_state", FieldStateFilter.ALREADY_FINAL),
    ],
)
def test_the_listing_refuses_a_filter_that_it_does_not_judge(
    scene: ConsultScene, name: str, value: object
) -> None:
    inner = NO_FILTERS.partition_filters.model_copy(update={name: value})

    with pytest.raises(NotImplementedError, match=name):
        _listing(scene, partition_filters=inner)


def test_the_listing_refuses_a_batch_that_does_not_exist(scene: ConsultScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        _listing(scene, batch=BatchId(uuid.uuid4()))


def test_the_listing_marks_the_untested_model_and_shows_the_best_proposal(
    scene: ConsultScene,
) -> None:
    scene.world.consult.untested = True

    listing = _listing(scene)

    assert listing.current_model_untested
    assert listing.lines[0].best_proposal is not None
    assert listing.lines[0].best_proposal.confidence == pytest.approx(0.18)
    assert all(line.best_proposal is None for line in listing.lines[1:])


def test_a_listing_and_a_view_leave_out_another_persons_recompute(scene: ConsultScene) -> None:
    for (run,) in scene.world.rows("SELECT inference_run FROM proposal"):
        scene.world.models.runs[InferenceRunId(uuid.UUID(str(run)))] = replace(
            USUAL_RUN, usual_settings=False, started_by=PersonId(uuid.uuid4())
        )

    view = scene.world.service.get_sequence_view(scene.coordinator, scene.sequences[0])
    listing = _listing(scene)

    assert view.proposals == ()
    assert view.no_proposals_reason is NoProposalsReason.IMPORTED_BEFORE_AUTOMATIC_RUN
    assert listing.lines[0].best_proposal is None


def test_a_listing_and_a_view_keep_the_coordinators_own_recompute(scene: ConsultScene) -> None:
    for (run,) in scene.world.rows("SELECT inference_run FROM proposal"):
        scene.world.models.runs[InferenceRunId(uuid.UUID(str(run)))] = replace(
            USUAL_RUN, usual_settings=False, started_by=scene.coordinator
        )

    view = scene.world.service.get_sequence_view(scene.coordinator, scene.sequences[0])
    listing = _listing(scene)

    assert view.proposals
    assert listing.lines[0].best_proposal is not None


def _queue(
    scene: ConsultScene,
    reason: ReviewReason | None = None,
    field: ObservationFieldId | None = None,
) -> ReviewQueue:
    return scene.world.service.get_review_queue(scene.coordinator, scene.scope, reason, field)


def test_the_review_queue_narrows_by_reason_and_by_field_and_names_the_narrowing(
    scene: ConsultScene,
) -> None:
    flagged = _queue(scene, ReviewReason.FLAG)
    other_field = _queue(scene, field=scene.assign.review.fields[0])
    nothing = _queue(scene, ReviewReason.RANDOM_CHECK)

    assert [line.reason for line in flagged.lines] == [ReviewReason.FLAG]
    assert len(other_field.lines) == 2  # The review batch's two fields.
    assert nothing.lines == ()
    assert nothing.nothing_matches is not None
    assert (
        nothing.nothing_matches.filter_leaving_out_most,
        nothing.nothing_matches.matches_without_it,
    ) == ("reason", 3)


def test_the_review_queue_says_how_long_a_field_waited_and_where_it_waits(
    scene: ConsultScene,
) -> None:
    scene.world.clock.advance(dt.timedelta(hours=2))
    scene.world.own.connection.execute(
        "UPDATE field_of_a_sequence SET needs_another_expert = 1 WHERE id = ?",
        (scene.assign.row_of(scene.sequences[1]),),
    )

    lines = _queue(scene).lines

    assert {line.holding for line in lines} == {
        ReviewHolding.HELD_BY_OPEN_REVIEW_BATCH,
        ReviewHolding.NEEDS_ANOTHER_EXPERT,
    }
    assert all(line.waiting_for >= dt.timedelta(hours=2) for line in lines)
    assert {
        line.review_batch
        for line in lines
        if line.holding is ReviewHolding.HELD_BY_OPEN_REVIEW_BATCH
    } == {scene.assign.review.batch}
    assert {
        line.review_batch for line in lines if line.holding is ReviewHolding.NEEDS_ANOTHER_EXPERT
    } == {None}


def test_a_review_queue_that_names_a_field_that_does_not_exist_is_refused(
    scene: ConsultScene,
) -> None:
    with pytest.raises(UnknownIdentifierError):
        _queue(scene, field=ObservationFieldId(uuid.uuid4()))


def test_the_progress_of_a_review_batch_counts_its_doubtful_fields_as_answered(
    scene: ConsultScene,
) -> None:
    progress = scene.world.service.get_batch_progress(scene.coordinator, scene.assign.review.batch)

    assert progress.field_progress == (FieldProgress.ANSWERED,)
    assert progress.share_complete == 0.0
    assert progress.holders == frozenset()


def test_the_progress_of_a_batch_that_does_not_exist_is_refused(scene: ConsultScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.get_batch_progress(scene.coordinator, BatchId(uuid.uuid4()))


def _row(scene: ConsultScene) -> FieldOfASequenceId:
    return FieldOfASequenceId(uuid.UUID(scene.assign.row_of(scene.sequences[0])))


def test_an_erased_message_shows_its_author_and_no_text_and_a_refused_one_is_left_out(
    scene: ConsultScene,
) -> None:
    scene.world.own.connection.execute(
        "UPDATE message SET erased = 1 WHERE id = ?", (str(scene.messages[0]),)
    )
    scene.world.own.connection.execute(
        "UPDATE message SET counted = 0 WHERE id = ?", (str(scene.messages[1]),)
    )

    messages = scene.world.service.list_conversation_messages(scene.coordinator, _row(scene))

    assert [(m.erased, m.text) for m in messages] == [(True, None)]


def test_a_coordinator_who_is_also_an_expert_reads_no_message_of_an_open_field_until_she_shows_it(
    scene: ConsultScene,
) -> None:
    scene.assign.world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT)
    scene.world.own.connection.execute("UPDATE field_of_a_sequence SET state = 'Open'")

    with pytest.raises(ConversationNotReadable):
        scene.world.service.list_conversation_messages(scene.coordinator, _row(scene))

    scene.world.own.connection.execute(
        "UPDATE field_of_a_sequence SET shown_by = ?", (f'["{scene.coordinator}"]',)
    )
    shown = scene.world.service.list_conversation_messages(scene.coordinator, _row(scene))

    assert [m.text for m in shown] == ["a", "b"]


def test_the_messages_of_a_field_that_does_not_exist_are_refused(scene: ConsultScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.list_conversation_messages(
            scene.coordinator, FieldOfASequenceId(uuid.uuid4())
        )


def test_what_to_start_recommends_the_batch_with_the_highest_priority(
    scene: ConsultScene,
) -> None:
    scene.world.own.connection.execute(
        "UPDATE annotation_batch SET priority = 5 WHERE id = ?", (str(scene.assign.answered.batch),)
    )
    scene.world.own.connection.execute(
        "UPDATE annotation_batch SET priority = 2 WHERE id = ?", (str(scene.assign.fresh.batch),)
    )

    start = scene.world.service.get_what_to_start(scene.assign.zoe)

    assert (start.batches_on_offer, start.recommended) == (2, scene.assign.fresh.batch)


def test_what_to_start_offers_nothing_to_a_person_who_may_take_no_batch(
    scene: ConsultScene,
) -> None:
    nobody = scene.assign.scene.person("nobody", Role.EXPERT)
    scene.assign.world.people.give(nobody, Role.COORDINATOR)

    start = scene.world.service.get_what_to_start(nobody)

    assert (start.batches_on_offer, start.recommended) == (0, None)


def test_the_answered_sequences_of_a_request_leave_out_those_that_nobody_answered(
    scene: ConsultScene,
) -> None:
    asked = InferenceScope(
        cards=frozenset(),
        deployments=frozenset(),
        survey=None,
        batches=frozenset({scene.assign.fresh.batch}),
    )
    scene.world.consult.requested[asked] = frozenset(scene.assign.fresh.sequences)
    request = InferenceRequest(scope=asked, named_model=None)

    found = scene.world.service.list_answered_sequences(scene.assign.zoe, request)

    assert found == []


def test_a_view_of_a_sequence_that_does_not_exist_is_refused(scene: ConsultScene) -> None:
    with pytest.raises(UnknownIdentifierError):
        scene.world.service.get_sequence_view(scene.coordinator, SequenceId(uuid.uuid4()))


def test_a_view_says_the_media_are_unavailable_while_this_computer_lacks_a_file(
    scene: ConsultScene,
) -> None:
    first = scene.sequences[0]
    scene.world.media.here.discard(first)
    absent = scene.world.service.get_sequence_view(scene.coordinator, first)
    scene.world.media.here.add(first)
    present = scene.world.service.get_sequence_view(scene.coordinator, first)

    assert (absent.media_unavailable, present.media_unavailable) == (True, False)


def test_the_counts_of_a_filtered_listing_count_only_the_sequences_that_match(
    scene: ConsultScene,
) -> None:
    everything = _listing(scene)
    free = _listing(scene, where=SequenceWhere.IN_NO_BATCH)

    assert everything.with_proposals == 1
    assert (free.match_count, free.with_proposals, free.in_open_batch) == (2, 0, 0)
    assert free.with_doubtful_fields == 2  # The review batch's two doubtful fields.


def test_the_listing_refuses_a_person_who_answered_that_does_not_exist(
    scene: ConsultScene,
) -> None:
    with pytest.raises(UnknownIdentifierError):
        _listing(scene, answered_by=PersonId(uuid.uuid4()))


def test_a_view_marks_the_field_that_only_some_members_read_and_the_untested_model(
    scene: ConsultScene,
) -> None:
    first = scene.sequences[0]
    plain = scene.world.service.get_sequence_view(scene.coordinator, first)
    field = plain.fields[0].field
    scene.world.own.connection.execute(
        "UPDATE observation_field SET readers = ? WHERE id = ?",
        (FieldReaders.COORDINATORS_ONLY.value, str(field)),
    )
    scene.world.consult.untested = True

    marked = scene.world.service.get_sequence_view(scene.coordinator, first)

    assert (plain.fields[0].restricted, plain.current_model_untested) == (False, False)
    assert (marked.fields[0].restricted, marked.current_model_untested) == (True, True)


def test_a_coordinator_who_is_also_an_expert_reads_the_messages_of_a_final_field(
    scene: ConsultScene,
) -> None:
    scene.assign.world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT)

    shown = scene.world.service.list_conversation_messages(scene.coordinator, _row(scene))

    assert [m.text for m in shown] == ["a", "b"]


def test_the_state_of_another_field_of_the_sequence_does_not_hide_the_messages_of_a_final_one(
    scene: ConsultScene,
) -> None:
    scene.assign.world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT)
    scene.world.own.connection.execute(
        "INSERT INTO field_of_a_sequence (id, state, lead, answers_still_needed,"
        " needs_another_expert, final_under_waiver, names_sensitive_species, disputed_blank,"
        " refused, arrived_at, sequence, shown_by, field)"
        " VALUES (?, 'Open', 0.0, 1, 0, 0, 0, 0, 0, ?, ?, '[]', ?)",
        (
            str(uuid.uuid4()),
            SEEDED_ARRIVAL,
            str(scene.sequences[0]),
            str(scene.assign.review.fields[0]),
        ),
    )

    shown = scene.world.service.list_conversation_messages(scene.coordinator, _row(scene))

    assert [m.text for m in shown] == ["a", "b"]


def test_a_field_that_entered_the_queue_after_the_clock_reads_has_waited_no_time(
    scene: ConsultScene,
) -> None:
    later = scene.world.clock.now() + dt.timedelta(days=1)
    scene.world.own.connection.execute(
        "UPDATE review_queue_entry SET entered_queue_at = ?", (later.isoformat(),)
    )

    lines = _queue(scene).lines

    assert {line.waiting_for for line in lines} == {dt.timedelta(0)}


def test_what_to_start_counts_a_review_batch_on_offer_to_an_expert_and_recommends_none(
    scene: ConsultScene,
) -> None:
    expert = scene.assign.scene.person("expert", Role.EXPERT)

    start = scene.world.service.get_what_to_start(expert)

    assert (start.batches_on_offer, start.recommended) == (1, None)


def test_the_answered_sequences_come_in_the_order_of_their_identifiers(tmp_path: Path) -> None:
    # A set holds no order, so six scenes with fresh identifiers make an unsorted result show.
    asked = InferenceScope(
        cards=frozenset(), deployments=frozenset(), survey=None, batches=frozenset()
    )
    for attempt in range(6):
        with ConsultScene.open(tmp_path / str(attempt)) as scene:
            answered = frozenset(scene.assign.answered.sequences)
            scene.world.consult.requested[asked] = answered | frozenset(
                scene.assign.fresh.sequences
            )

            found = scene.world.service.list_answered_sequences(
                scene.assign.zoe, InferenceRequest(scope=asked, named_model=None)
            )

            assert found == sorted(answered, key=str)


def test_the_answered_sequences_of_a_person_who_does_not_exist_are_refused(
    scene: ConsultScene,
) -> None:
    asked = InferenceScope(
        cards=frozenset(), deployments=frozenset(), survey=None, batches=frozenset()
    )

    with pytest.raises(UnknownIdentifierError):
        scene.world.service.list_answered_sequences(
            PersonId(uuid.uuid4()), InferenceRequest(scope=asked, named_model=None)
        )


def test_the_filters_that_a_partition_cannot_carry_depend_on_its_kind(scene: ConsultScene) -> None:
    filters = NO_FILTERS.model_copy(update={"where": SequenceWhere.WITH_DOUBTFUL_FIELDS})
    service = scene.world.service

    for_review = service.list_uncarried_filters(
        scene.coordinator, scene.scope, filters, PartitionKind.REVIEW_BATCHES
    )
    for_annotation = service.list_uncarried_filters(
        scene.coordinator, scene.scope, filters, PartitionKind.ANNOTATION_BATCHES
    )

    assert (for_review, for_annotation) == ([], ["where"])


def test_a_sequence_that_a_closed_batch_held_is_in_no_open_batch(scene: ConsultScene) -> None:
    fresh = scene.assign.fresh.batch
    scene.world.own.connection.execute(
        "UPDATE batch SET state = 'Complete' WHERE id = ?", (str(fresh),)
    )

    everything = _listing(scene)
    free = _listing(scene, where=SequenceWhere.IN_NO_BATCH)
    held = _listing(scene, where=SequenceWhere.IN_OPEN_ANNOTATION_BATCH)
    named = _listing(scene, batch=fresh)

    assert everything.in_open_batch == len(scene.assign.answered.sequences)
    assert free.match_count == len(scene.sequences) - len(scene.assign.answered.sequences)
    assert {line.open_batch for line in free.lines} == {None}
    assert held.match_count == len(scene.assign.answered.sequences)
    assert {line.sequence for line in named.lines} == set(
        scene.assign.fresh.sequences
    )  # Still named.


def _second_animal(scene: ConsultScene, state: FieldState) -> FieldOfASequenceId:
    first = scene.sequences[0]
    field = scene.assign.answered.fields[0]
    return scene.add_animal(first, field, state, "the other animal")


def test_the_conversation_of_a_row_holds_the_messages_of_that_animal_only(
    scene: ConsultScene,
) -> None:
    second = _second_animal(scene, FieldState.OPEN)

    of_first = scene.world.service.list_conversation_messages(scene.coordinator, _row(scene))
    of_second = scene.world.service.list_conversation_messages(scene.coordinator, second)

    assert [m.text for m in of_first] == ["a", "b"]
    assert [m.text for m in of_second] == ["the other animal"]


def test_a_coordinator_who_is_also_an_expert_reads_each_animals_conversation_by_its_own_row(
    scene: ConsultScene,
) -> None:
    scene.assign.world.people.give(scene.coordinator, Role.COORDINATOR, Role.EXPERT)
    second = _second_animal(scene, FieldState.OPEN)
    service = scene.world.service

    final = service.list_conversation_messages(scene.coordinator, _row(scene))
    with pytest.raises(ConversationNotReadable):
        service.list_conversation_messages(scene.coordinator, second)
    scene.world.own.connection.execute(
        "UPDATE field_of_a_sequence SET shown_by = ? WHERE id = ?",
        (f'["{scene.coordinator}"]', str(_row(scene))),
    )
    with pytest.raises(ConversationNotReadable):
        # Showing the Final row opens nothing on the Open one.
        service.list_conversation_messages(scene.coordinator, second)
    scene.world.own.connection.execute(
        "UPDATE field_of_a_sequence SET shown_by = ? WHERE id = ?",
        (f'["{scene.coordinator}"]', str(second)),
    )
    shown = service.list_conversation_messages(scene.coordinator, second)

    assert [m.text for m in final] == ["a", "b"]  # Its row is Final while the other is Open.
    assert [m.text for m in shown] == ["the other animal"]


def test_a_view_shows_the_boxes_and_tracks_of_each_medium_and_the_reason_of_an_erased_file(
    scene: ConsultScene,
) -> None:
    first = scene.sequences[0]
    kept, erased = MediaId(uuid.uuid4()), MediaId(uuid.uuid4())
    description = scene.world.consult.descriptions[first]
    scene.world.consult.descriptions[first] = replace(
        description,
        media=(
            MediumDescription(kept, FileState.AVAILABLE, is_night=False),
            MediumDescription(erased, FileState.ERASED, is_night=None, erase_reason="card damaged"),
        ),
    )
    animals = (TrackId(uuid.UUID(int=1)), TrackId(uuid.UUID(int=2)))
    # Fixed identifiers fix the order of the boxes: two of the first animal, then one of the second.
    boxes = ((1, animals[0]), (2, animals[0]), (3, animals[1]))
    connection = scene.world.own.connection
    for number, animal in enumerate(animals, start=1):
        connection.execute(
            "INSERT INTO track (id, number, kind, origin, sequence, individual)"
            " VALUES (?, ?, 'animal', 'detected', ?, NULL)",
            (str(animal), number, str(first)),
        )
    for number, animal in boxes:
        connection.execute(
            "INSERT INTO bounding_box (id, box, kind, score, instant, medium, observation, track)"
            " VALUES (?, '[0.1,0.1,0.2,0.2]', 'detected', NULL, NULL, ?, ?, ?)",
            (str(uuid.UUID(int=number)), str(kept), str(uuid.uuid4()), str(animal)),
        )

    view = scene.world.service.get_sequence_view(scene.coordinator, first)

    assert view.media == (
        MediumRecord(
            media=kept,
            file_state=FileState.AVAILABLE,
            boxes=tuple(BoundingBoxId(uuid.UUID(int=number)) for number in (1, 2, 3)),
            tracks=animals,
            erase_reason=None,
        ),
        MediumRecord(
            media=erased,
            file_state=FileState.ERASED,
            boxes=(),
            tracks=(),
            erase_reason="card damaged",
        ),
    )


def test_a_view_shows_a_sequence_whose_station_has_no_height_or_coordinates(
    scene: ConsultScene,
) -> None:
    first = scene.sequences[0]
    placed = scene.world.consult.place_of(DEPLOYMENT)
    scene.world.consult.places[DEPLOYMENT] = DeploymentView(
        deployment=DEPLOYMENT,
        station=placed.station,
        camera=placed.camera,
        locality_name=placed.locality_name,
        habitat_name=placed.habitat_name,
        height=None,
        coordinates=None,
    )

    view = scene.world.service.get_sequence_view(scene.coordinator, first)

    assert (view.deployment.height, view.deployment.coordinates) == (None, None)
    assert view.deployment.locality_name == placed.locality_name
    assert (len(view.media), len(view.fields)) == (1, 1)
    assert view.history  # The rest of the view stays whole.


def test_the_listing_gives_its_lines_in_the_order_that_the_coordinator_asked(
    scene: ConsultScene,
) -> None:
    camera = list(scene.sequences)

    def lines(order: SequenceOrder) -> list[SequenceId]:
        return [line.sequence for line in _listing(scene, order).lines]

    assert lines(SequenceOrder.CAMERA_ORDER) == camera
    assert lines(SequenceOrder.MOST_RECENT_FIRST) == camera[::-1]
    # Only the first sequence has a confidence, the lowest of the scene; the rest keep the order
    # of the camera.
    assert lines(SequenceOrder.MODEL_CONFIDENCE_LOWEST_FIRST) == camera


def test_a_line_of_the_listing_carries_the_facts_of_its_sequence(scene: ConsultScene) -> None:
    first, doubtful, reviewed = scene.sequences[0], scene.sequences[1], scene.sequences[-1]
    descriptions = scene.world.consult.descriptions

    lines = {line.sequence: line for line in _listing(scene).lines}

    line = lines[first]
    assert (line.code, line.station, line.camera) == (code_of(1), STATION, CAMERA)
    assert line.captured_at == descriptions[first].captured_at
    assert line.media == tuple(medium.medium for medium in descriptions[first].media)
    assert [(each.field, each.state) for each in line.field_states] == [
        (scene.assign.answered.fields[0], FieldState.FINAL)
    ]
    assert line.open_batch == scene.assign.answered.batch
    assert lines[doubtful].doubtful_fields == {scene.assign.answered.fields[0]}
    assert lines[reviewed].doubtful_fields == {scene.assign.review.fields[0]}
    assert lines[reviewed].open_batch is None


def test_a_field_with_two_rows_that_differ_is_open_in_the_listing(scene: ConsultScene) -> None:
    first = scene.sequences[0]
    field = scene.assign.answered.fields[0]
    scene.add_animal(first, field, FieldState.UNANNOTATED, "the other animal")

    line = _listing(scene).lines[0]

    assert [(each.field, each.state) for each in line.field_states] == [(field, FieldState.OPEN)]


def test_the_filter_for_individuals_lists_the_sequences_where_a_track_names_one(
    scene: ConsultScene,
) -> None:
    named = scene.sequences[2]
    scene.world.own.connection.execute(
        "INSERT INTO track (id, number, kind, origin, sequence, individual)"
        " VALUES (?, 1, 'animal', 'drawn', ?, ?)",
        (str(uuid.uuid4()), str(named), str(uuid.uuid4())),
    )
    inner = NO_FILTERS.partition_filters

    identified = _listing(
        scene, partition_filters=inner.model_copy(update={"individually_identified": True})
    )
    anonymous = _listing(
        scene, partition_filters=inner.model_copy(update={"individually_identified": False})
    )

    assert [line.sequence for line in identified.lines] == [named]
    assert named not in {line.sequence for line in anonymous.lines}
    assert anonymous.match_count == len(scene.sequences) - 1


def test_a_review_queue_with_a_reason_and_a_field_names_the_narrowing_with_its_count(
    scene: ConsultScene,
) -> None:
    nothing = _queue(scene, ReviewReason.RANDOM_CHECK, scene.assign.review.fields[0])

    assert nothing.lines == ()
    assert nothing.nothing_matches is not None
    assert (
        nothing.nothing_matches.filter_leaving_out_most,
        nothing.nothing_matches.matches_without_it,
    ) == ("reason", 2)  # The review batch's two doubtful fields wait on that field.


def test_a_view_of_a_doubtful_sequence_gives_the_reason_of_each_doubt(scene: ConsultScene) -> None:
    flagged = scene.sequences[-2]  # The first sequence of the review batch, queued as a flag.
    field = scene.assign.review.fields[0]

    view = scene.world.service.get_sequence_view(scene.coordinator, flagged)

    reasons = {each.field: each.reasons for each in view.fields}
    assert reasons[field] == (ReviewReason.FLAG,)
    assert view.doubtful_fields == (DoubtedField(field=field, reason=ReviewReason.FLAG),)


def test_a_view_lists_the_fields_of_a_sequence_in_the_order_of_their_identifiers(
    scene: ConsultScene,
) -> None:
    first = scene.sequences[0]
    for _ in range(6):
        scene.add_animal(first, ObservationFieldId(uuid.uuid4()), FieldState.OPEN, "message")

    view = scene.world.service.get_sequence_view(scene.coordinator, first)

    listed = [each.field for each in view.fields]
    assert listed == sorted(listed, key=str)
    assert len(listed) == 7


def _run_of_the_model_in_use(state: InferenceRunState, stop: StopReason | None) -> CoveringRun:
    return CoveringRun(state=state, stop_reason=stop, ran_model_in_use=True, covered=False)


@pytest.mark.parametrize(
    ("runs", "follows_imports", "reason"),
    [
        (
            [_run_of_the_model_in_use(InferenceRunState.FAILED, StopReason.CANCELLED)],
            True,
            NoProposalsReason.RUN_CANCELLED,
        ),
        ([], False, NoProposalsReason.WAITING_FOR_NEW_CURRENT_MODEL),
    ],
    ids=["a cancelled run", "no run follows an import"],
)
def test_a_view_says_why_a_sequence_has_no_proposal(
    scene: ConsultScene,
    runs: list[CoveringRun],
    *,
    follows_imports: bool,
    reason: NoProposalsReason,
) -> None:
    second = scene.sequences[1]
    scene.world.consult.runs[second] = runs
    scene.world.consult.follows_imports = follows_imports

    view = scene.world.service.get_sequence_view(scene.coordinator, second)

    assert view.no_proposals_reason is reason


def test_a_view_gives_no_reason_to_a_sequence_that_carries_a_proposal(
    scene: ConsultScene,
) -> None:
    first = scene.sequences[0]
    scene.world.consult.runs[first] = [_run_of_the_model_in_use(InferenceRunState.RUNNING, None)]

    view = scene.world.service.get_sequence_view(scene.coordinator, first)

    assert view.proposals
    assert view.no_proposals_reason is None


def test_the_filter_by_difficulty_counts_the_doubt_of_the_model(scene: ConsultScene) -> None:
    def difficulty(share: float) -> PartitionFilters:
        return NO_FILTERS.partition_filters.model_copy(update={"difficulty": share})

    easy = _listing(scene, partition_filters=difficulty(1 / 6))
    medium = _listing(scene, partition_filters=difficulty(1 / 2))

    # Every medium is a day one, and only the first sequence has a model's doubt, of 0.18.
    assert [line.sequence for line in medium.lines] == [scene.sequences[0]]
    assert easy.match_count == len(scene.sequences) - 1
