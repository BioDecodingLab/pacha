"""The fakes and helpers that the shell's tests share keep the promises their tests rely on."""

import datetime as dt
import uuid
from pathlib import Path

from pacha.shared_kernel.dtos import SearchMatch
from pacha.shared_kernel.enumerations import MatchKind, NoticeKind, Role, TaskKind
from pacha.shared_kernel.identifiers import SequenceId
from tests.support.clock import START
from tests.support.desktop_shell import FakeSearch, person_named, shell_in


def _match(name: str) -> SearchMatch:
    return SearchMatch(kind=MatchKind.SEQUENCE, name=name, item=SequenceId(uuid.uuid4()))


def test_the_fake_search_gives_an_item_only_to_a_role_that_may_see_it() -> None:
    found = _match("EST03_R1-0412")
    search = FakeSearch([(found, frozenset({Role.ANNOTATOR}))])

    assert search.names_containing("0412", {Role.ANNOTATOR, Role.EXPERT}) == [found]
    assert search.names_containing("0412", {Role.COORDINATOR}) == []
    assert search.names_containing("0999", {Role.ANNOTATOR}) == []
    assert [roles for _, roles in search.asked] == [
        frozenset({Role.ANNOTATOR, Role.EXPERT}),
        frozenset({Role.COORDINATOR}),
        frozenset({Role.ANNOTATOR}),
    ]


def test_a_person_has_one_identifier_whatever_the_test() -> None:
    assert person_named("Lorena Castillo") == person_named("Lorena Castillo")
    assert person_named("Lorena Castillo") != person_named("Valeria Montes")


def test_a_listed_notice_keeps_its_identifier_for_the_same_person_and_text(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        person = person_named("Lorena Castillo")
        first = shell.add_notice(person, NoticeKind.COMPLETED, "an invented text", 1)
        other = shell.add_notice(person, NoticeKind.COMPLETED, "another invented text", 2)

        assert first != other
        assert [notice.notice for notice in shell.service.list_notices(person, None)] == [
            other,
            first,
        ]


def test_the_shell_setup_moves_the_clock_and_the_working_counter_together(tmp_path: Path) -> None:
    with shell_in(tmp_path) as shell:
        progress = shell.work.start(TaskKind.IMPORT, shell.member, 10)

        shell.advance_to(START + dt.timedelta(minutes=10))
        progress.advance(5)

        assert shell.clock.now() == START + dt.timedelta(minutes=10)
        assert progress.progress.elapsed == dt.timedelta(minutes=10)
