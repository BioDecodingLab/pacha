"""Unit tests of how far each assignment of a person went, as her record shows it (UC-36 Retrieve).

Each test arranges rows in Annotation's file and asks the adapter that the core gives to
Synchronisation and membership. What makes one sequence answered is tested with the screens, whose
rules the adapter shares, and the order of the list with the kernel's view.
"""

from typing import Final

import pytest

from pacha.annotation.sequences_left import sequences_left_of
from pacha.local_api.person_assignments import PersonAssignments
from pacha.shared_kernel.enumerations import AssignmentState, FieldState, Role
from pacha.shared_kernel.files import Module
from pacha.shared_kernel.identifiers import PersonId
from pacha.shared_kernel.values import Interval
from pacha.shared_kernel.views import PeopleView
from tests.support.module_files import ModuleFiles
from tests.support.waiting_work import Held, WaitingWork, days_ago

_CODE: Final = "EST26-0518-3c9e"
_WORKED: Final = AssignmentState.BEING_WORKED


@pytest.fixture(name="work")
def _work(module_files: ModuleFiles) -> WaitingWork:
    return WaitingWork(module_files)


def _progress(work: WaitingWork, person: PersonId) -> list[tuple[int | None, int | None]]:
    """Give the sequences left and the count of sequences of each assignment, newest first."""
    people = PeopleView(work.files.owner_file(Module.SYNCHRONISATION), work.clock)
    listed = PersonAssignments(work.files.owner_file(Module.ANNOTATION), people).held_by(person)
    return [(each.sequences_left, each.sequence_count) for each in listed]


def test_an_annotation_batch_counts_the_covered_sequences_that_wait_for_her(
    work: WaitingWork,
) -> None:
    # Of the four sequences that she took, she answered one, another is Final, a third was
    # withdrawn from annotation, and one waits. The batch took a fifth sequence later, which her
    # take does not cover.
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    species = work.observation_field()
    waiting, answered, final, withdrawn, added = (work.sequence() for _ in range(5))
    work.answer(annotator, answered, work.row_of(answered, species))
    work.row_of(final, species, FieldState.FINAL)
    covered = frozenset({waiting, answered, final, withdrawn})
    work.annotation_batch(
        _CODE,
        annotator,
        [waiting, answered, final, added],
        [species],
        Held(state=_WORKED, covered=covered),
    )

    assert _progress(work, annotator) == [(1, 4)]


def test_a_review_batch_counts_each_covered_sequence_with_a_doubt_left_once(
    work: WaitingWork,
) -> None:
    # Two doubts of one sequence and one of another wait for her. She answered the doubt of a
    # third, and the doubt of a fourth lies outside what she took.
    expert = work.person("Irene Lara", Role.EXPERT)
    double, single, answered, added = (work.sequence() for _ in range(4))
    rows = [
        work.row_of(sequence, work.observation_field())
        for sequence in (double, double, single, answered, added)
    ]
    for row in rows:
        work.queue(row)
    work.answer(expert, answered, rows[3])
    covered = frozenset({double, single, answered})
    work.review_batch(_CODE, expert, rows, Held(state=_WORKED, covered=covered))

    assert _progress(work, expert) == [(2, 3)]


def test_each_review_batch_counts_only_the_doubts_that_it_holds(work: WaitingWork) -> None:
    # A field may become doubtful after a first batch took the others of its sequence, so two
    # batches hold doubts of one sequence. She answered the doubt of the first batch alone.
    expert = work.person("Irene Lara", Role.EXPERT)
    sequence = work.sequence()
    answered, waiting = (work.row_of(sequence, work.observation_field()) for _ in range(2))
    for row in (answered, waiting):
        work.queue(row)
    work.answer(expert, sequence, answered)
    covered = frozenset({sequence})
    work.review_batch(_CODE, expert, [answered], Held(2, state=_WORKED, covered=covered))
    work.review_batch("EST26-0520-77a1", expert, [waiting], Held(1, covered=covered))

    assert _progress(work, expert) == [(1, 1), (0, 1)]


@pytest.mark.parametrize(
    ("beside", "left"),
    [(None, 1), (Role.EXPERT, 0), (Role.SPECIALIST, 1), (Role.COORDINATOR, 1)],
    ids=["nobody else", "an expert", "a specialist", "a coordinator"],
)
def test_a_doubt_whose_answers_she_showed_is_left_for_her_until_another_expert_is_active(
    work: WaitingWork, beside: Role | None, left: int
) -> None:
    expert = work.person("Irene Lara", Role.COORDINATOR, Role.EXPERT)
    if beside is not None:
        work.person("Olga Nieto", beside)
    sequence = work.sequence()
    row = work.row_of(sequence, work.observation_field())
    work.queue(row)
    work.show(expert, sequence, row)
    held = Held(state=_WORKED, covered=frozenset({sequence}))
    work.review_batch(_CODE, expert, [row], held)

    assert _progress(work, expert) == [(left, 1)]


@pytest.mark.parametrize(
    "held",
    [Held(state=AssignmentState.COMPLETE), Held(arrived=False)],
    ids=["it ended", "its record has not arrived"],
)
def test_an_assignment_that_she_does_not_work_has_no_count_of_what_is_left(
    work: WaitingWork, held: Held
) -> None:
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    work.annotation_batch(_CODE, annotator, [work.sequence()], [work.observation_field()], held)

    assert _progress(work, annotator) == [(None, 1)]


def test_an_escalation_is_listed_without_a_count(work: WaitingWork) -> None:
    # Another expert's batch held the doubt until that expert passed it to her by name.
    expert = work.person("Irene Lara", Role.EXPERT)
    other = work.person("Olga Nieto", Role.EXPERT)
    doubt = work.row_of(work.sequence(), work.observation_field())
    work.queue(doubt)
    held_before = {
        "review_batch": work.review_batch(_CODE, other, []),
        "field_of_a_sequence": doubt,
        "period": Interval(days_ago(9), days_ago(2)),
        "held": False,
    }
    work.files.arrange(Module.ANNOTATION, "held_field", held_before)
    work.escalate(expert, [doubt], Held(2))

    assert _progress(work, expert) == [(None, None)]


def test_each_assignment_carries_its_own_count(work: WaitingWork) -> None:
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    other = work.person("Sara Gil", Role.ANNOTATOR)
    species = work.observation_field()
    first, second, third = (work.sequence() for _ in range(3))
    two, one = frozenset({first, second}), frozenset({third})
    work.annotation_batch(_CODE, annotator, [first, second], [species], Held(2, covered=two))
    work.annotation_batch("EST26-0520-77a1", annotator, [third], [species], Held(1, covered=one))
    hers = Held(covered=frozenset({first}))
    work.annotation_batch("EST26-0522-0d4f", other, [first], [species], hers)

    assert _progress(work, annotator) == [(1, 1), (2, 2)]


def test_the_count_names_no_assignment_of_another_person(work: WaitingWork) -> None:
    annotator = work.person("Lorena Castillo", Role.ANNOTATOR)
    other = work.person("Sara Gil", Role.ANNOTATOR)
    species, sequence = work.observation_field(), work.sequence()
    held = Held(covered=frozenset({sequence}))
    work.annotation_batch(_CODE, other, [sequence], [species], held)

    with work.files.owner_file(Module.ANNOTATION).reading() as connection:
        left = {
            person: list(sequences_left_of(connection, person, is_only_expert=False).values())
            for person in (annotator, other)
        }

    assert left == {annotator: [], other: [1]}


def test_a_batch_worked_under_two_kinds_is_counted_by_the_kind_of_its_assignment(
    work: WaitingWork,
) -> None:
    # An expert who also annotates holds one batch of each kind over the same sequence.
    both = work.person("Irene Lara", Role.EXPERT, Role.ANNOTATOR)
    sequence, other = work.sequence(), work.sequence()
    asked = work.observation_field()
    row = work.row_of(sequence, asked)
    work.queue(row)
    covered = frozenset({sequence, other})
    work.annotation_batch(_CODE, both, [sequence, other], [asked], Held(2, covered=covered))
    work.review_batch("EST25-0930-rev1", both, [row], Held(1, covered=frozenset({sequence})))

    assert _progress(work, both) == [(1, 1), (2, 2)]
