"""The rules that shape the notices, the pending work and the matches that a person sees.

The queries read the shell's own file and the views of the other modules, and change nothing
(UC-51). The views are fakes that a test fills, since the modules that own them are built apart
(C12 of D-1066).
"""

import datetime as dt
import uuid
from pathlib import Path

import pytest

from pacha.desktop_shell import store
from pacha.shared_kernel.dtos import PendingItem, SearchMatch
from pacha.shared_kernel.enumerations import (
    MatchKind,
    NoticeFilter,
    NoticeKind,
    PendingItemKind,
    Role,
)
from pacha.shared_kernel.identifiers import (
    AssignmentId,
    FieldOfASequenceId,
    NoticeId,
    PersonId,
    SequenceId,
)
from tests.support.desktop_shell import ShellSetup, shell_in

_OTHER = PersonId(uuid.UUID("3c8e0a52-61f4-4d9b-8a27-c4b1e9f0d736"))
_FIELD = FieldOfASequenceId(uuid.UUID("b7d41c08-2e95-4a63-9f1d-5a80c3e6b274"))
_ASSIGNMENT = AssignmentId(uuid.UUID("e29a6f13-8c04-47b5-a1d9-30f7b8c2d465"))
_LIMIT = dt.datetime(2026, 11, 20, 12, 0, tzinfo=dt.UTC)
_DAYS_9 = dt.timedelta(days=9)


def _item(
    kind: PendingItemKind,
    count: int,
    subject: str | None = None,
    waited_days: int | None = None,
    time_limit: dt.datetime | None = None,
) -> PendingItem:
    return PendingItem(
        kind=kind,
        count=count,
        waited_days=waited_days,
        time_limit=time_limit,
        subject=subject,
        warning=None,
    )


def _match(name: str) -> SearchMatch:
    return SearchMatch(kind=MatchKind.SEQUENCE, name=name, item=SequenceId(uuid.uuid4()))


def _notices(shell: ShellSetup, *minutes: int) -> list[NoticeId]:
    return [shell.refused_notice(minute) for minute in minutes]


def test_the_notices_come_newest_first(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        oldest, newest, middle = _notices(shell, 1, 9, 5)

        shown = shell.service.list_notices(shell.member, NoticeFilter.ALL)

        assert [notice.notice for notice in shown] == [newest, middle, oldest]


def test_notices_of_the_same_instant_come_in_the_order_of_their_identifiers(
    tmp_path: Path,
) -> None:
    # The identifiers are random, so six notices make it near certain that the order in which
    # the file holds the rows differs from the order of the identifiers, which only the sort gives.
    with shell_in(tmp_path) as shell:
        same_instant = _notices(shell, 4, 4, 4, 4, 4, 4)

        shown = [notice.notice for notice in shell.service.list_notices(shell.member, None)]

        assert shown == sorted(same_instant, reverse=True)


def test_a_notice_shows_its_kind_text_and_instant(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        (identifier,) = _notices(shell, 3)

        (shown,) = shell.service.list_notices(shell.member, NoticeFilter.ALL)

        assert shown.notice == identifier
        assert shown.kind is NoticeKind.RECORD_NOT_COUNTED
        assert shown.text == "the author's key was revoked"
        assert shown.raised_at is not None
        assert not shown.read
        assert (shown.reason, shown.assignment, shown.field) == (None, None, None)


def test_a_notice_shows_the_field_and_the_assignment_that_its_row_keeps(tmp_path: Path) -> None:
    # Each notice names a different mix of the two columns, so a list that swaps them or drops
    # one of them shows a pair that this test does not expect.
    with shell_in(tmp_path) as shell:
        member, kind = shell.member, NoticeKind.FIELD_REOPENED
        shell.add_notice(member, kind, "names a field", 1, field=_FIELD)
        shell.add_notice(member, kind, "names an assignment", 2, assignment=_ASSIGNMENT)
        shell.add_notice(member, kind, "names both", 3, field=_FIELD, assignment=_ASSIGNMENT)
        shell.add_notice(member, kind, "names none", 4)

        shown = shell.service.list_notices(member, NoticeFilter.ALL)

        assert {notice.text: (notice.field, notice.assignment) for notice in shown} == {
            "names a field": (_FIELD, None),
            "names an assignment": (None, _ASSIGNMENT),
            "names both": (_FIELD, _ASSIGNMENT),
            "names none": (None, None),
        }


def test_no_filter_and_the_filter_all_show_read_and_unread_notices(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        first, second = _notices(shell, 1, 2)
        shell.service.mark_notices_read(shell.member, {first})

        every = shell.service.list_notices(shell.member, NoticeFilter.ALL)
        none = shell.service.list_notices(shell.member, None)

        assert [(n.notice, n.read) for n in every] == [(second, False), (first, True)]
        assert every == none


def test_the_filter_unread_leaves_out_a_notice_that_she_marked_read(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        first, second = _notices(shell, 1, 2)
        shell.service.mark_notices_read(shell.member, {first})

        unread = shell.service.list_notices(shell.member, NoticeFilter.UNREAD)

        assert [notice.notice for notice in unread] == [second]


def test_a_person_sees_only_her_own_notices_and_nobody_sees_her_read_mark(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        mine = shell.refused_notice(1)
        theirs = shell.refused_notice(2, _OTHER)
        shell.service.mark_notices_read(shell.member, {mine})

        hers = shell.service.list_notices(shell.member, NoticeFilter.ALL)
        his = store.notices_of(shell.own.connection, _OTHER)

        assert [notice.notice for notice in hers] == [mine]
        assert [(notice.notice, notice.read) for notice in his] == [(theirs, False)]


def test_a_person_without_notices_sees_an_empty_list(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        assert shell.service.list_notices(shell.member, None) == []


def test_the_pending_work_holds_one_entry_for_each_role_in_the_order_of_the_roles(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.COORDINATOR, Role.ANNOTATOR, Role.EXPERT}

        work = shell.service.get_pending_work(shell.member)

        assert [entry.role for entry in work.roles] == [
            Role.ANNOTATOR,
            Role.EXPERT,
            Role.COORDINATOR,
        ]
        assert shell.views.pending_work.asked == [Role.ANNOTATOR, Role.EXPERT, Role.COORDINATOR]


def test_the_next_thing_of_an_annotator_is_the_next_sequence_of_her_batch(
    tmp_path: Path,
) -> None:
    # The answer to her doubt comes first in the view, has a time limit and has waited 5 days,
    # while her batch has neither, so only the rule of the held batch puts the batch first.
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.ANNOTATOR}
        shell.views.pending_work.items = {
            Role.ANNOTATOR: [
                _item(PendingItemKind.ANSWER_TO_DOUBT, 1, "EST03_R1-0412", 5, _LIMIT),
                _item(PendingItemKind.WORK_BY_STAGE, 3),
                _item(PendingItemKind.BATCH_SEQUENCES_LEFT, 57, "EST03_R1-0421"),
            ]
        }

        (annotator,) = shell.service.get_pending_work(shell.member).roles

        assert annotator.next_thing is not None
        assert annotator.next_thing.kind is PendingItemKind.BATCH_SEQUENCES_LEFT
        assert (annotator.next_thing.subject, annotator.next_thing.remaining) == (
            "EST03_R1-0421",
            57,
        )
        assert annotator.next_thing.estimated_time is None
        assert len(annotator.items) == 3


def test_the_next_thing_is_the_batch_she_holds_whatever_the_order_of_the_view(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.EXPERT}
        shell.views.pending_work.items = {
            Role.EXPERT: [
                _item(PendingItemKind.CORRECTION_ASKED, 2, "EST03_R1-0377", 40, _LIMIT),
                _item(PendingItemKind.WORK_BY_STAGE, 3),
                _item(PendingItemKind.REVIEW_BATCH_DOUBTS, 62, "EST25-0930-rev1"),
            ]
        }

        (expert,) = shell.service.get_pending_work(shell.member).roles

        assert expert.next_thing is not None
        assert expert.next_thing.kind is PendingItemKind.REVIEW_BATCH_DOUBTS
        assert (expert.next_thing.subject, expert.next_thing.remaining) == ("EST25-0930-rev1", 62)


def test_the_next_thing_of_a_coordinator_is_the_assignment_that_waited_longest(
    tmp_path: Path,
) -> None:
    # The scenario of UC-51 main: the view lists the late acts and the assignment of 14 days
    # before the assignment of 19 days, which has waited longest.
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.COORDINATOR}
        shell.views.pending_work.items = {
            Role.COORDINATOR: [
                _item(PendingItemKind.LATE_ACTS_GROUP, 4, "EST25-0915-77e0", 3),
                _item(PendingItemKind.IDLE_ASSIGNMENT, 1, "Nora, EST26-0601-b2d4", 14),
                _item(PendingItemKind.IDLE_ASSIGNMENT, 1, "Esteban, EST26-0601-b2d4", 19),
            ]
        }

        (coordinator,) = shell.service.get_pending_work(shell.member).roles

        assert coordinator.next_thing is not None
        assert coordinator.next_thing.subject == "Esteban, EST26-0601-b2d4"


def test_the_nearest_time_limit_comes_before_the_longest_wait(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.SPECIALIST}
        shell.views.pending_work.items = {
            Role.SPECIALIST: [
                _item(PendingItemKind.ESCALATED_SEQUENCE, 1, "EST03_R1-0377", 50),
                _item(PendingItemKind.ACCESS_ENDING, 1, "31 December", 2, _LIMIT + _DAYS_9),
                _item(PendingItemKind.NAMED_REVIEW_BATCH, 1, "EST25-1010-rev2", 1, _LIMIT),
            ]
        }

        (specialist,) = shell.service.get_pending_work(shell.member).roles

        assert specialist.next_thing is not None
        assert specialist.next_thing.subject == "EST25-1010-rev2"


def test_the_longest_wait_decides_between_two_items_with_the_same_time_limit(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.SPECIALIST}
        shell.views.pending_work.items = {
            Role.SPECIALIST: [
                _item(PendingItemKind.NAMED_REVIEW_BATCH, 1, "EST25-1010-rev2", 3, _LIMIT),
                _item(PendingItemKind.ESCALATED_SEQUENCE, 1, "EST03_R1-0377", 7, _LIMIT),
            ]
        }

        (specialist,) = shell.service.get_pending_work(shell.member).roles

        assert specialist.next_thing is not None
        assert specialist.next_thing.subject == "EST03_R1-0377"


def test_an_item_that_names_no_subject_is_never_the_next_thing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.ANNOTATOR}
        shell.views.pending_work.items = {
            Role.ANNOTATOR: [
                _item(PendingItemKind.BATCH_SEQUENCES_LEFT, 57, None, 40, _LIMIT),
                _item(PendingItemKind.ANSWER_TO_DOUBT, 1, "EST03_R1-0412", 1),
            ]
        }

        (annotator,) = shell.service.get_pending_work(shell.member).roles

        assert annotator.next_thing is not None
        assert annotator.next_thing.subject == "EST03_R1-0412"


def test_two_items_of_the_same_rank_keep_the_order_of_the_view(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.COORDINATOR}
        shell.views.pending_work.items = {
            Role.COORDINATOR: [
                _item(PendingItemKind.IDLE_ASSIGNMENT, 1, "first", 14),
                _item(PendingItemKind.IDLE_ASSIGNMENT, 1, "second", 14),
            ]
        }

        (coordinator,) = shell.service.get_pending_work(shell.member).roles

        assert coordinator.next_thing is not None
        assert coordinator.next_thing.subject == "first"


@pytest.mark.parametrize(
    "item",
    [
        _item(PendingItemKind.FIELD_NEEDING_ANOTHER_EXPERT, 3),
        # A count by stage names its stage, which is nothing that the person opens.
        _item(PendingItemKind.WORK_BY_STAGE, 3, "OpenBatches"),
    ],
    ids=["an item that names nothing", "a count by stage"],
)
def test_an_item_that_opens_nothing_is_never_the_next_thing(
    tmp_path: Path, item: PendingItem
) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.COORDINATOR}
        shell.views.pending_work.items = {Role.COORDINATOR: [item]}

        (coordinator,) = shell.service.get_pending_work(shell.member).roles

        assert coordinator.next_thing is None
        assert coordinator.items == (item,)


def test_a_member_who_holds_no_role_has_no_pending_work_of_a_role(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = set()

        work = shell.service.get_pending_work(shell.member)

        assert work.roles == ()
        assert not shell.views.pending_work.asked


def test_the_pending_work_carries_her_unread_notices_only(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        first, second = _notices(shell, 1, 2)
        shell.refused_notice(3, _OTHER)
        shell.service.mark_notices_read(shell.member, {first})

        work = shell.service.get_pending_work(shell.member)

        assert [notice.notice for notice in work.notices] == [second]


def test_the_week_figures_and_the_recent_activity_stay_empty_until_a_view_counts_them(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        work = shell.service.get_pending_work(shell.member)

        assert (work.week_figures, work.recent_activity) == ((), ())


def test_a_search_gives_the_roles_of_the_person_to_the_view_and_returns_its_matches(
    tmp_path: Path,
) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.ANNOTATOR, Role.EXPERT}
        found = _match("EST03_R1-0412")
        shell.views.search.visible = [
            (found, frozenset({Role.ANNOTATOR})),
            (_match("EST03_R1-0777"), frozenset({Role.COORDINATOR})),
        ]

        matches = shell.service.list_matches(shell.member, "0412")

        assert matches == [found]
        assert shell.views.search.asked == [("0412", frozenset({Role.ANNOTATOR, Role.EXPERT}))]


def test_a_search_finds_nothing_that_her_roles_do_not_let_her_see(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        shell.views.people.roles = {Role.ANNOTATOR}
        shell.views.search.visible = [(_match("CAM 22"), frozenset({Role.COORDINATOR}))]

        assert shell.service.list_matches(shell.member, "CAM 22") == []


def test_the_queries_of_the_notices_and_the_pending_work_change_nothing(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        _notices(shell, 1, 2)
        shell.views.pending_work.items = {
            Role.COORDINATOR: [_item(PendingItemKind.REFUSED_ACTS, 2, "an invented subject")]
        }
        before = shell.snapshot()

        shell.service.list_notices(shell.member, NoticeFilter.UNREAD)
        shell.service.get_pending_work(shell.member)
        shell.service.list_matches(shell.member, "0412")

        assert shell.snapshot() == before
