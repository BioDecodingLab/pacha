"""Unit tests of how the fake backup destination protects a password (C12 of D-1066).

Media's tests compare the protected forms of two passwords, so the fake must give the same form
to the same password and another form to another password, and must never show the password.
"""

from hypothesis import given
from hypothesis import strategies as st

from tests.support.backup_places import FakeBackupDestination

PASSWORDS = st.text(min_size=1, max_size=40)
LONG_PASSWORDS = st.text(min_size=8, max_size=40)


@given(password=PASSWORDS)
def test_the_same_password_gets_the_same_protected_form_each_time(password: str) -> None:
    destination = FakeBackupDestination()

    first = destination.keep_password(password)
    second = destination.keep_password(password)

    assert first == second


@given(first=PASSWORDS, second=PASSWORDS)
def test_only_equal_passwords_share_a_protected_form(first: str, second: str) -> None:
    destination = FakeBackupDestination()

    same_form = destination.keep_password(first) == destination.keep_password(second)

    assert same_form == (first == second)


@given(password=LONG_PASSWORDS)
def test_the_protected_form_never_holds_the_password_in_clear_text(password: str) -> None:
    destination = FakeBackupDestination()

    protected = destination.keep_password(password)

    assert password not in protected.text


def test_the_fake_keeps_every_password_it_protected_in_order_for_a_test_to_read() -> None:
    destination = FakeBackupDestination()

    destination.keep_password("first invented phrase")
    destination.keep_password("second invented phrase")

    assert destination.passwords == ["first invented phrase", "second invented phrase"]
